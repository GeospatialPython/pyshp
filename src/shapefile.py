"""
shapefile.py
Provides read and write support for ESRI Shapefiles.
authors: jlawhead<at>geospatialpython.com
maintainers: james<at>jamesparrott.dev and karim.bahgat.norway<at>gmail.com
Compatible with Python versions >=3.10
"""

from __future__ import annotations

__version__ = "3.2.1.dev"

import array
import collections
import functools
import io
import itertools
import logging
import os
import shutil
import sys
import warnings
import zipfile
from collections.abc import (
    Callable,
    Container,
    Iterable,
    Iterator,
    Reversible,
    Sequence,
)
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import date, datetime
from os import PathLike
from pathlib import Path
from struct import Struct, calcsize, error, pack, unpack
from tempfile import NamedTemporaryFile, _TemporaryFileWrapper
from types import TracebackType
from typing import (
    IO,
    Any,
    Final,
    Generic,
    Literal,
    NamedTuple,
    Protocol,
    SupportsIndex,
    TypedDict,
    TypeVar,
    cast,
    overload,
    runtime_checkable,
)
from urllib.error import HTTPError as HTTPError
from urllib.parse import SplitResult, urlsplit, urlunsplit
from urllib.request import Request, urlopen

# Preserve error in namespace in case a user imported it from PyShp
StructError = error

# Create named logger
logger = logging.getLogger(__name__)


# Module settings
VERBOSE = True

IS_WINDOWS = sys.platform == "win32"

# Constants for shape types
NULL = 0
POINT = 1
POLYLINE = 3
POLYGON = 5
MULTIPOINT = 8
POINTZ = 11
POLYLINEZ = 13
POLYGONZ = 15
MULTIPOINTZ = 18
POINTM = 21
POLYLINEM = 23
POLYGONM = 25
MULTIPOINTM = 28
MULTIPATCH = 31

SHAPETYPE_LOOKUP = {
    NULL: "NULL",
    POINT: "POINT",
    POLYLINE: "POLYLINE",
    POLYGON: "POLYGON",
    MULTIPOINT: "MULTIPOINT",
    POINTZ: "POINTZ",
    POLYLINEZ: "POLYLINEZ",
    POLYGONZ: "POLYGONZ",
    MULTIPOINTZ: "MULTIPOINTZ",
    POINTM: "POINTM",
    POLYLINEM: "POLYLINEM",
    POLYGONM: "POLYGONM",
    MULTIPOINTM: "MULTIPOINTM",
    MULTIPATCH: "MULTIPATCH",
}

SHAPETYPENUM_LOOKUP = {name: code for code, name in SHAPETYPE_LOOKUP.items()}

TRIANGLE_STRIP = 0
TRIANGLE_FAN = 1
OUTER_RING = 2
INNER_RING = 3
FIRST_RING = 4
RING = 5

PARTTYPE_LOOKUP = {
    0: "TRIANGLE_STRIP",
    1: "TRIANGLE_FAN",
    2: "OUTER_RING",
    3: "INNER_RING",
    4: "FIRST_RING",
    5: "RING",
}

## Custom type variables

Point2D = tuple[float, float]
Point3D = tuple[float, float, float]
PointMT = tuple[float, float, float | None]
PointZT = tuple[float, float, float, float | None]

Coord = Point2D | Point3D
Coords = list[Coord]

PointT = Point2D | PointMT | PointZT
PointTVar = TypeVar("PointTVar", bound=PointT)
PointsT = Sequence[PointT]


class BBox(NamedTuple):
    xmin: float
    ymin: float
    xmax: float
    ymax: float


class RingSamplingError(Exception):
    """An exception for geometric errors occurring when organising polygons."""


class GeoJSON_Error(Exception):
    """An exception to handle GeoJSON specific problems."""


class ShapefileException(Exception):
    """An exception to handle shapefile specific problems."""


class CorruptShpShapeRecord(ShapefileException):
    """Indicates invalid metadata in Shape record headers."""


class CorruptShxShapeRecord(ShapefileException):
    """.shx offset and shape length requires .shp shape records to overlap."""


class dbfFileException(ShapefileException):
    """Indicates a problem with the .dbf file."""


class UnsuccessfulFileDownload(Warning):
    """E.g. 404s"""


class PossiblyCorruptFileHeader(Warning):
    """A Warning of inconsistent file meta data in a .shp or .shx header ."""


class PossibleDataLoss(Warning):
    """A Warning of possible data loss."""


class DbfStringDataLoss(ValueError):
    """An exception to handle truncation of the user's text data (strict=True only)."""


class CorruptDbfRecord(Warning):
    """A Warning of possible corrupt data in the .dbf. record headers
    (e.g. incorrect record lengths and deletionFlags).
    """


class UnexpectedBytesInFile(Warning):
    """Warns about possible unreadable junk in file."""


class CorruptShpRecord(Warning):
    """.shp shape record content length reaches past EOF."""


class CorruptShxRecord(Warning):
    """.shx offset starts before previous offset + previous record length."""


class LazyDeletion(Warning):
    """Shape offset doesn't follow on immediately after the
    previous shape in the .shx file.
    """


def _min_not_None(m1: float | None, m2: float | None) -> float | None:
    if m1 is None:
        return m2
    if m2 is None:
        return m1
    return min(m1, m2)


def _max_not_None(m1: float | None, m2: float | None) -> float | None:
    if m1 is None:
        return m2
    if m2 is None:
        return m1
    return max(m1, m2)


class MBox(NamedTuple):
    mmin: float | None
    mmax: float | None

    def expand(self, other: MBox) -> MBox:
        return MBox(
            _min_not_None(self.mmin, other.mmin),
            _max_not_None(self.mmax, other.mmax),
        )


class ZBox(NamedTuple):
    zmin: float
    zmax: float


class WriteableBinStream(Protocol):
    def write(self, b: bytes) -> int: ...


class ReadableBinStream(Protocol):
    def read(self, size: int = -1) -> bytes: ...


@runtime_checkable
class ReadSeekableBinStream(Protocol):
    def seek(self, offset: int, whence: int = 0) -> int: ...
    def tell(self) -> int: ...
    def read(self, size: int = -1) -> bytes: ...
    @property
    def closed(self) -> bool: ...


@runtime_checkable
class ReadWriteSeekableBinStream(Protocol):
    def read(self, size: int = -1) -> bytes: ...
    def write(self, b: bytes) -> int: ...
    def seek(self, offset: int, whence: int = 0) -> int: ...
    def tell(self) -> int: ...
    @property
    def closed(self) -> bool: ...
    def truncate(self, size: int | None = None, /) -> int: ...


# File name, file object or anything with a read() method that returns bytes.
BinaryFileT = str | PathLike[Any] | IO[bytes]
BinaryFileStreamT = IO[bytes] | io.BytesIO | ReadWriteSeekableBinStream

FieldTypeT = Literal["C", "D", "F", "L", "M", "N"]


# https://en.wikipedia.org/wiki/.dbf#Database_records
class FieldType:
    """A bare bones 'enum', as the enum library used to noticeably slow performance.
    A StrENum could be used instead, once the minimum supported Python
    version >= 3.11.  But the Public API supports passing strings into
    Field (a NamedTuple which used to just be a plain tuple[str,str,int,int]).
    """

    C: Final = "C"  # "Character"  # (str)
    D: Final = "D"  # "Date"
    F: Final = "F"  # "Floating point"
    L: Final = "L"  # "Logical"  # (bool)
    M: Final = "M"  # "Memo"  # Legacy. (10 digit str, starting block in an .dbt file)
    N: Final = "N"  # "Numeric"  # (int)
    __members__: set[FieldTypeT] = {
        "C",
        "D",
        "F",
        "L",
        "M",
        "N",
    }


FIELD_TYPE_ALIASES: dict[str | bytes, FieldTypeT] = {}
for c in FieldType.__members__:
    FIELD_TYPE_ALIASES[c.upper()] = c
    FIELD_TYPE_ALIASES[c.lower()] = c
    FIELD_TYPE_ALIASES[c.encode("ascii").lower()] = c
    FIELD_TYPE_ALIASES[c.encode("ascii").upper()] = c


class Decoder(Protocol):
    __name__: str

    def __call__(
        self,
        b: bytes,
        encoding: str = "utf8",
        encodingErrors: str = "strict",
        strict: bool = False,
    ) -> str: ...


def _truncate_utf8_str_encoding(
    s: str,
    encoded: bytes,
    size: int,
    encodingErrors: str = "strict",
    allow_empty_str: bool = True,
) -> tuple[bytes, str]:
    """Efficiently truncates the utf8 encoding, encoded,
    of a string s to size bytes.
    Exploits the fact that only UTF-8 continuation
    bytes match 0b10xxxxxx, so we can find the split
    much faster.
    Raises ValueError if truncation to length <= size
    not possible.
    """
    if len(encoded) <= size:
        return encoded, s

    # Iterate over i, the index of the next byte after
    # the candidate remaining byte string
    lowest = 0 if allow_empty_str else 1

    for i in reversed(range(lowest, size + 1)):
        first_byte_to_drop: int = encoded[i]

        # If first two bits == 10, it's a continuation byte.
        # Therefore, if the first two bits != 10, it's a starting byte
        # therefore everything before it is a valid truncation.
        # https://en.wikipedia.org/wiki/UTF-8#Description
        if (first_byte_to_drop & 0xC0) != 0x80:
            encoded = encoded[:i]
            return encoded, encoded.decode("utf-8", encodingErrors)

    raise ValueError(
        f"Could not truncate UTF8 encoded str: {encoded!r} to {size} bytes. "
        "Try creating a new Writer, and passing a bigger value of 'size' to .field() "
    )


def _decoded_code_points_and_bytes(
    pad_byte_strs: Iterable[bytes],
    bom: bytes,
    enc: str,
) -> dict[str, bytes]:
    retval = {}
    for pad_bytes in pad_byte_strs:
        try:
            s: str = (bom + pad_bytes).decode(enc)
        except UnicodeDecodeError:
            continue
        retval[s] = pad_bytes
    return retval


@functools.cache
def _BOM_and_dbf_decoded_pad_bytes(
    pad_byte: Literal[b" ", b"\x00"],
    enc: str = "utf8",
) -> tuple[bytes, dict[str, bytes], dict[str, bytes], dict[str, bytes]]:

    BOM = "".encode(enc)

    N: int  # code-unit size in bytes (possible length of
    #        byte strings, that a single code point could encode to)
    if enc.lower().replace("_", "").startswith("utf32"):
        N = 4
    elif enc.lower().replace("_", "").startswith("utf16"):
        # Null bytes and ascii spaces don't encode to Surrogate-pairs
        N = 2
    else:
        # Both Ascii and UTF-8 handled here (UTF-8 is backward compatible with ascii)
        N = 1

    # Max code unit size under UTF-8, UTF-16, and UTF-32 is 4 bytes.
    if pad_byte == b"\x00":
        # Just checking the field, in which ascii spaces are technically valid
        # even though PyShp historically has converted them to underscores
        return BOM, {}, _decoded_code_points_and_bytes([b"\x00" * N], BOM, enc), {}

    pad_byte_strs = [b" " * i + b"\x00" * (N - i) for i in range(1, N)]

    all_ascii_spaces = _decoded_code_points_and_bytes([b" "], BOM, enc)
    mixed = _decoded_code_points_and_bytes(pad_byte_strs, BOM, enc)
    all_null_bytes = _decoded_code_points_and_bytes([b"\x00"], BOM, enc)

    return BOM, all_ascii_spaces, mixed, all_null_bytes


def _encode_dbf_string(
    s: str,
    size: int,
    pad_byte: Literal[b" ", b"\x00"],
    decode: Decoder | None = None,
    encoding: str = "utf8",
    encodingErrors: str = "strict",
    strict: bool = True,
) -> tuple[bytes, str]:
    """Attempts to encode s with the codec specified,
    progressively truncating s's code points until
    the resulting bytes are less than size
    (e.g. the dbf field length or field name size == 10).
    If less, these bytes are then padded to length size.

    Replaces:    s.encode(self.encoding, self.encodingErrors)[:size]
                .ljust(size))
    in the legacy string encoding implementation:
    """
    N = len(s)
    trimmed: str
    encoded: bytes

    # i - num of characters to keep.  Starts by trying to keep all N.
    for i in reversed(range(0, N + 1)):
        trimmed = s[:i]
        encoded = trimmed.encode(encoding, encodingErrors)

        if len(encoded) <= size:
            if i <= N - 1:
                msg = (
                    f"Dropped {N - i} out of {N} code points (e.g. characters)! "
                    f"{s} was truncated to {trimmed} (discarding: {s[i:]}), "
                    f"in order to encode it under {size} bytes for the field or field name. "
                    f"Used: {encoding=} and {encodingErrors=}. "
                )
                if strict:
                    raise DbfStringDataLoss(f"Data loss. {strict=}.\n{msg}")
                warnings.warn(
                    msg,
                    category=PossibleDataLoss,
                )
            break
    else:  # for loop did not break, len(encoded) <= size,
        #    e.g. encoding "" preppends a BOM bigger than size.
        BOM = "".encode(encoding, encodingErrors)
        raise ValueError(
            f"Maximum truncation not sufficient to encode below {size=}. "
            f"Could not encode first code point (e.g. character): {s[0]} "
            f"to a short enough byte string, using {encoding=}, {encodingErrors=} ({BOM=!r})"
        )

    _BOM, all_first, mixed, all_last = _BOM_and_dbf_decoded_pad_bytes(
        pad_byte, encoding
    )
    already_warned = False

    for decoded_pad_bytes in [all_last, mixed, all_first]:
        for suffix, pad_bytes in decoded_pad_bytes.items():
            if len(suffix) >= 2:
                raise ValueError(
                    f"Multiple code points: {suffix} encoded to: {pad_bytes!r} under {encoding=}"
                )
            if trimmed.endswith(suffix):
                msg = (
                    f"Under the given encoding: {encoding}, after truncation to {size} bytes,"
                    f" the remaining text (field name or 'C' or 'M' field): {trimmed!r} "
                    f" ends with {suffix!r}, which "
                    f"encodes to the pad bytes: {pad_bytes!r}. "
                    "These characters will not be readable by applications and file formats "
                    "that discard trailing pad bytes (e.g. .dbf files and Shapefiles). "
                )
                if strict:
                    raise DbfStringDataLoss(msg)
                if not already_warned:
                    warnings.warn(msg, category=PossibleDataLoss)
                    already_warned = True
                if len(set(pad_bytes)) == 1:  # all same byte => strip all code points
                    trimmed = trimmed.rstrip(suffix)
                else:
                    trimmed = trimmed.removesuffix(suffix)

    if len(encoded) < size:
        padded = encoded.ljust(size, pad_byte)
    else:
        padded = encoded

    if decode is None:
        return padded, trimmed

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        # TODO: Fuzz test this to see what it actually catches,
        #       as it makes encoding much slower.
        decoded = decode(
            b=padded,
            encoding=encoding,
            encodingErrors=encodingErrors,
        )

    if decoded != trimmed:
        msg = f"Padded value: {padded!r} does not decode to {trimmed!r} using PyShp's decoder: {decode.__name__}"
        if len(trimmed) < len(s):
            msg = f"{msg} (trimmed, original string: {s}). "
        if strict:
            raise DbfStringDataLoss(msg)
        warnings.warn(
            msg,
            category=PossibleDataLoss,
        )

    return padded, trimmed


def _try_to_decode_dbf_name_or_text_field(
    b: bytes,
    pad_bytes: bytes,  # Pad bytes will be trimmed from the RHS (end) of b.
    encoding: str = "utf8",
    encodingErrors: str = "strict",
) -> str:
    N = len(b)
    decoded: str
    trimmed = b
    num_trailing_pad_bytes = N - len(b.rstrip(pad_bytes))

    # Test if we need to restore any pad_bytes to
    # correctly decode the remaining bytes to a string.
    # num_to_trim starts from num_trailing_pad_bytes
    # - initially trimming all trailing pad bytes
    for num_to_trim in reversed(range(num_trailing_pad_bytes + 1)):
        i = N - num_to_trim
        trimmed = b[:i]
        try:
            decoded = trimmed.decode(encoding, encodingErrors)
        except UnicodeDecodeError:
            continue
        if num_to_trim < num_trailing_pad_bytes:
            warnings.warn(
                f"Used {num_trailing_pad_bytes - num_to_trim} pad bytes ({pad_bytes!r}) "
                f"from padding to decode raw field: {b!r} "
                f"to: {decoded!r} ({encoding=}, {encodingErrors=}) ",
                category=PossibleDataLoss,
            )
        return decoded

    raise dbfFileException(
        f"Could not decode field name or text/memo field: {b!r} using {encoding=} and {encodingErrors=}"
        " no matter how many trailing pad bytes (if any) ({pad_bytes!r}) were used. "
    )


def _decode_C_or_M_field(
    b: bytes,
    encoding: str = "utf8",
    encodingErrors: str = "strict",
    strict: bool = True,
) -> str:
    return _try_to_decode_dbf_name_or_text_field(
        b=b,
        pad_bytes=b" " + b"\x00",  # Should contain an ascii space
        encoding=encoding,
        encodingErrors=encodingErrors,
    )


class Field(NamedTuple):
    name: str
    field_type: FieldTypeT
    size: int
    decimal: int

    @classmethod
    @functools.cache
    def get_struct(cls) -> Struct:
        # En/decoding the name as "<10sx" embeds the null terminator.
        return Struct("<10sxc4xBB14x")

    @staticmethod
    def decode_name(
        b: bytes,
        encoding: str = "utf8",
        encodingErrors: str = "strict",
        strict: bool = True,
    ) -> str:
        decoded = _try_to_decode_dbf_name_or_text_field(
            b=b,
            pad_bytes=b"\x00",
            encoding=encoding,
            encodingErrors=encodingErrors,
        )
        if not strict:
            # Not sure why, but preserves behaviour of v2.3.1 and earlier.
            decoded = decoded.lstrip()
        return decoded

    @classmethod
    def from_byte_stream(
        cls,
        b_io: ReadableBinStream,
        encoding: str = "utf8",
        encodingErrors: str = "strict",
    ) -> Field:
        encoded_field_tuple: tuple[bytes, bytes, int, int]
        encoded_field_tuple = cls.get_struct().unpack(b_io.read(32))
        encoded_name, encoded_type_char, size, decimal = encoded_field_tuple

        name = cls.decode_name(encoded_name, encoding, encodingErrors)

        field_type = FIELD_TYPE_ALIASES[encoded_type_char]

        return cls(
            name=name,
            field_type=field_type,
            size=size,
            decimal=decimal,
        )

    @classmethod
    def from_unchecked(
        cls,
        name: str,
        *,
        field_type: str | bytes | FieldTypeT = "C",
        size: int = 50,
        decimal: int = 0,
        encoding: str = "utf8",
        encodingErrors: str = "strict",
        strict: bool = False,
    ) -> Field:

        name = str(name)

        if "\x00" in name:
            msg = (
                "Field names ought not contain null characters, "
                "as null bytes are used for padding in the header. "
                f"Got: {name=} "
            )
            if strict:
                raise DbfStringDataLoss(msg)
            warnings.warn(msg, category=PossibleDataLoss)

        try:
            type_ = FIELD_TYPE_ALIASES[field_type]
        except KeyError:
            raise dbfFileException(
                f"field_type must be in {FieldType.__members__}. Got: {field_type=}. "
            )

        if type_ is FieldType.D:
            size = 8
            decimal = 0
        elif type_ is FieldType.L:
            size = 1
            decimal = 0

        if not strict and " " in name:
            warnings.warn(
                f"Replacing ascii spaces (0x20, ' 's) with underscores ('_'s) in {name!r}. "
                "Use a Writer(file, strict=True) to preserve the field name as it is. ",
                category=PossibleDataLoss,
            )
            name = name.replace(" ", "_")

        # Only use the portion of the name that we are able to encode to
        # 10 bytes or less.
        _encoded_name, trimmed_name = cls.trim_name_until_encodable(
            name=name,
            encoding=encoding,
            encodingErrors=encodingErrors,
            strict=strict,
        )

        # A doctest in README.md previously passed in a string ('40') for size,
        # so explicitly convert name to str, and size and decimal to ints.
        inst = cls(
            name=trimmed_name, field_type=type_, size=int(size), decimal=int(decimal)
        )

        # Raise Exception or trigger warning early, before user adds more fields
        # (fields are only written when first record added, and on close)
        # Tests field_type, size and decimal. Name already tested and cached above.
        inst.encode_field_descriptor(
            encoding=encoding,
            encodingErrors=encodingErrors,
            strict=strict,
        )
        return inst

    @classmethod
    @functools.cache
    def trim_name_until_encodable(
        cls,
        name: str,
        encoding: str = "utf8",
        encodingErrors: str = "strict",
        strict: bool = False,
    ) -> tuple[bytes, str]:
        return _encode_dbf_string(
            s=name,
            size=10,
            decode=cls.decode_name,
            pad_byte=b"\x00",
            encoding=encoding,
            encodingErrors=encodingErrors,
            strict=strict,
        )

    def encode_field_descriptor(
        self,
        encoding: str = "utf8",
        encodingErrors: str = "strict",
        strict: bool = False,
    ) -> bytes:
        # encoded_name = self.name.encode(encoding, encodingErrors)
        # encoded_name = encoded_name[:10].ljust(10, b"\x00")
        encoded_name, _trimmed_name = self.trim_name_until_encodable(
            name=self.name,
            encoding=encoding,
            encodingErrors=encodingErrors,
            strict=strict,
        )

        encoded_field_type = self.field_type.encode("ascii")
        return self.get_struct().pack(
            encoded_name,
            encoded_field_type,
            self.size,
            self.decimal,
        )

    def __repr__(self) -> str:
        return f'Field(name="{self.name}", field_type=FieldType.{self.field_type}, size={self.size}, decimal={self.decimal})'


RecordValueNotDate = bool | int | float | str | None

# A Possible value in a Shapefile dbf record, i.e. L, N, M, F, C, or D types
RecordValue = RecordValueNotDate | date | tuple[int, int, int]


@runtime_checkable
class HasGeoInterface(Protocol):
    @property
    def __geo_interface__(self) -> GeoJSONHomogeneousGeometryObject: ...


class GeoJSONPoint(TypedDict):
    type: Literal["Point"]
    # We fix to a tuple (to statically check the length is 2, 3 or 4) but
    # RFC7946 only requires: "A position is an array of numbers.  There MUST be two or more
    # elements.  "
    # RFC7946 also requires long/lat easting/northing which we do not enforce,
    # and despite the SHOULD NOT, we may use a 4th element for Shapefile M Measures.
    coordinates: PointT | tuple[()]


class GeoJSONMultiPoint(TypedDict):
    type: Literal["MultiPoint"]
    coordinates: PointsT


class GeoJSONLineString(TypedDict):
    type: Literal["LineString"]
    # "Two or more positions" not enforced by type checker
    # https://datatracker.ietf.org/doc/html/rfc7946#section-3.1.4
    coordinates: PointsT


class GeoJSONMultiLineString(TypedDict):
    type: Literal["MultiLineString"]
    coordinates: Sequence[PointsT]


class GeoJSONPolygon(TypedDict):
    type: Literal["Polygon"]
    # Other requirements for Polygon not enforced by type checker
    # https://datatracker.ietf.org/doc/html/rfc7946#section-3.1.6
    coordinates: Sequence[PointsT]


class GeoJSONMultiPolygon(TypedDict):
    type: Literal["MultiPolygon"]
    coordinates: Sequence[Sequence[PointsT]]


GeoJSONHomogeneousGeometryObject = (
    GeoJSONPoint
    | GeoJSONMultiPoint
    | GeoJSONLineString
    | GeoJSONMultiLineString
    | GeoJSONPolygon
    | GeoJSONMultiPolygon
)

GEOJSON_TO_SHAPETYPE: dict[str, int] = {
    "Null": NULL,
    "Point": POINT,
    "LineString": POLYLINE,
    "Polygon": POLYGON,
    "MultiPoint": MULTIPOINT,
    "MultiLineString": POLYLINE,
    "MultiPolygon": POLYGON,
}


class GeoJSONGeometryCollection(TypedDict):
    type: Literal["GeometryCollection"]
    geometries: Sequence[GeoJSONHomogeneousGeometryObject]


# RFC7946 3.1
GeoJSONObject = GeoJSONHomogeneousGeometryObject | GeoJSONGeometryCollection


class GeoJSONFeature(TypedDict):
    type: Literal["Feature"]
    properties: (
        dict[str, Any] | None
    )  # RFC7946 3.2 "(any JSON object or a JSON null value)"
    geometry: GeoJSONObject | None


class GeoJSONFeatureCollection(TypedDict):
    type: Literal["FeatureCollection"]
    features: list[GeoJSONFeature]


class GeoJSONFeatureCollectionWithBBox(GeoJSONFeatureCollection):
    # bbox is technically optional under the spec but this seems
    # a very minor improvement that would require NotRequired
    # from the typing-extensions backport for Python 3.9
    # (PyShp's resisted having any other dependencies so far!)
    bbox: list[float]


# Helpers

MISSING = (None, "")  # Don't make a set, as user input may not be Hashable
ISDATA_LOWER_BOUND = (
    -1e38
)  # Inclusive.  As per the ESRI shapefile spec, only used for m-values.
NODATA = (
    10 * ISDATA_LOWER_BOUND
)  # value to encode m=None as.  Must be < ISDATA_LOWER_BOUND


# Begin

ARR_TYPE = TypeVar("ARR_TYPE", int, float)


# Needed for backwards compatibility, and to keep a
# simpler list like repr, e.g. in docstrings
class _Array(array.array, Generic[ARR_TYPE]):  # type: ignore[type-arg]
    """Converts python tuples to lists of the appropriate type.
    Used to unpack different shapefile header parts."""

    def __repr__(self) -> str:
        return str(self.tolist())


def signed_area(
    coords: PointsT,
    fast: bool = False,
) -> float:
    """Return the signed area enclosed by a ring using the linear time
    algorithm. A value >= 0 indicates a counter-clockwise oriented ring.
    A faster version is possible by setting 'fast' to True, which returns
    2x the area, e.g. if you're only interested in the sign of the area.
    """
    xs, ys = map(list, list(zip(*coords))[:2])  # ignore any z or m values
    xs.append(xs[1])
    ys.append(ys[1])
    area2: float = sum(xs[i] * (ys[i + 1] - ys[i - 1]) for i in range(1, len(coords)))
    if fast:
        return area2

    return area2 / 2.0


def is_cw(coords: PointsT) -> bool:
    """Returns True if a polygon ring has clockwise orientation, determined
    by a negatively signed area.
    """
    area2 = signed_area(coords, fast=True)
    return area2 < 0


def rewind(coords: Reversible[PointT]) -> PointsT:
    """Returns the input coords in reversed order."""
    return list(reversed(coords))


def ring_bbox(coords: PointsT) -> BBox:
    """Calculates and returns the bounding box of a ring."""
    xs, ys = map(list, list(zip(*coords))[:2])  # ignore any z or m values
    # bbox = BBox(xmin=min(xs), ymin=min(ys), xmax=max(xs), ymax=max(ys))
    # return bbox
    return BBox(min(xs), min(ys), max(xs), max(ys))


def bbox_overlap(bbox1: BBox, bbox2: BBox) -> bool:
    """Tests whether two bounding boxes overlap."""
    xmin1, ymin1, xmax1, ymax1 = bbox1
    xmin2, ymin2, xmax2, ymax2 = bbox2
    overlap = xmin1 <= xmax2 and xmin2 <= xmax1 and ymin1 <= ymax2 and ymin2 <= ymax1
    return overlap


def bbox_contains(bbox1: BBox, bbox2: BBox) -> bool:
    """Tests whether bbox1 fully contains bbox2."""
    xmin1, ymin1, xmax1, ymax1 = bbox1
    xmin2, ymin2, xmax2, ymax2 = bbox2
    contains = xmin1 < xmin2 and xmax2 < xmax1 and ymin1 < ymin2 and ymax2 < ymax1
    return contains


def ring_contains_point(coords: PointsT, p: Point2D) -> bool:
    """Fast point-in-polygon crossings algorithm, MacMartin optimization.

    Adapted from code by Eric Haynes
    http://www.realtimerendering.com/resources/GraphicsGems//gemsiv/ptpoly_haines/ptinpoly.c

    Original description:
        Shoot a test ray along +X axis.  The strategy, from MacMartin, is to
        compare vertex Y values to the testing point's Y and quickly discard
        edges which are entirely to one side of the test ray.
    """
    tx, ty = p

    # get initial test bit for above/below X axis
    vtx0 = coords[0]
    yflag0 = vtx0[1] >= ty

    inside_flag = False
    for vtx1 in coords[1:]:
        yflag1 = vtx1[1] >= ty
        # check if endpoints straddle (are on opposite sides) of X axis
        # (i.e. the Y's differ); if so, +X ray could intersect this edge.
        if yflag0 != yflag1:
            xflag0 = vtx0[0] >= tx
            # check if endpoints are on same side of the Y axis (i.e. X's
            # are the same); if so, it's easy to test if edge hits or misses.
            if xflag0 == (vtx1[0] >= tx):
                # if edge's X values both right of the point, must hit
                if xflag0:
                    inside_flag = not inside_flag
            else:
                # compute intersection of pgon segment with +X ray, note
                # if >= point's X; if so, the ray hits it.
                if (
                    vtx1[0] - (vtx1[1] - ty) * (vtx0[0] - vtx1[0]) / (vtx0[1] - vtx1[1])
                ) >= tx:
                    inside_flag = not inside_flag

        # move to next pair of vertices, retaining info as possible
        yflag0 = yflag1
        vtx0 = vtx1

    return inside_flag


def ring_sample(coords: PointsT, ccw: bool = False) -> Point2D:
    """Return a sample point guaranteed to be within a ring, by efficiently
    finding the first centroid of a coordinate triplet whose orientation
    matches the orientation of the ring and passes the point-in-ring test.
    The orientation of the ring is assumed to be clockwise, unless ccw
    (counter-clockwise) is set to True.
    """
    triplet = []

    def itercoords() -> Iterator[PointT]:
        # iterate full closed ring
        yield from coords
        # finally, yield the second coordinate to the end to allow checking the last triplet
        yield coords[1]

    for p in itercoords():
        # add point to triplet (but not if duplicate)
        if p not in triplet:
            triplet.append(p)

        # new triplet, try to get sample
        if len(triplet) == 3:
            # check that triplet does not form a straight line (not a triangle)
            is_straight_line = (triplet[0][1] - triplet[1][1]) * (
                triplet[0][0] - triplet[2][0]
            ) == (triplet[0][1] - triplet[2][1]) * (triplet[0][0] - triplet[1][0])
            if not is_straight_line:
                # get triplet orientation
                closed_triplet = triplet + [triplet[0]]
                triplet_ccw = not is_cw(closed_triplet)
                # check that triplet has the same orientation as the ring (means triangle is inside the ring)
                if ccw == triplet_ccw:
                    # get triplet centroid
                    xs, ys = zip(*triplet)
                    xmean, ymean = sum(xs) / 3.0, sum(ys) / 3.0
                    # check that triplet centroid is truly inside the ring
                    if ring_contains_point(coords, (xmean, ymean)):
                        return xmean, ymean

            # failed to get sample point from this triplet
            # remove oldest triplet coord to allow iterating to next triplet
            triplet.pop(0)

    raise RingSamplingError(
        f"Unexpected error: Unable to find a ring sample point in: {coords}."
        "Ensure the ring's coordinates are oriented clockwise, "
        "and ensure the area enclosed is non-zero. "
    )


def ring_contains_ring(coords1: PointsT, coords2: Iterable[PointT]) -> bool:
    """Returns True if all vertices in coords2 are fully inside coords1."""
    # Ignore Z and M values in coords2
    return all(ring_contains_point(coords1, p2[:2]) for p2 in coords2)


_RingInfoT = TypeVar("_RingInfoT", bound="_RingInfo")


class _RingInfo(NamedTuple):
    r_index: int
    bbox: BBox
    area: float

    @staticmethod
    def unsigned_double_area(inst: _RingInfoT) -> float:
        return abs(inst.area)


def organize_polygon_rings(
    rings: Iterable[PointsT], return_errors: dict[str, int] | None = None
) -> list[list[PointsT]]:
    """Organize a list of coordinate rings into one or more polygons with holes.
    Returns a list of polygons, where each polygon is composed of a single exterior
    ring, and one or more interior holes. If a return_errors dict is provided (optional),
    any errors encountered will be added to it.

    Rings must be closed, and cannot intersect each other (non-self-intersecting polygon).
    Rings are determined as exteriors if they run in clockwise direction, or interior
    holes if they run in counter-clockwise direction. This method is used to construct
    GeoJSON (multi)polygons from the shapefile polygon shape type, which does not
    explicitly store the structure of the polygons beyond exterior/interior ring orientation.
    """
    # first iterate rings and classify as exterior or hole
    rings = list(rings)
    exteriors_info: list[tuple[int, _RingInfo]] = []
    holes_info: list[tuple[int, _RingInfo]] = []
    # Sort in descending order by abs(area), so that no ring
    # can be contained by a subsequent one.
    rings_info: list[_RingInfo] = sorted(
        (
            _RingInfo(i, ring_bbox(ring), signed_area(ring, fast=True))
            for i, ring in enumerate(rings)
        ),
        key=_RingInfo.unsigned_double_area,
        reverse=True,
    )

    for i, ring_info in enumerate(rings_info):
        # shapefile format defines a polygon as a sequence of rings
        # where exterior rings are clockwise, and holes counterclockwise
        if ring_info.area < 0:
            # ring is exterior
            exteriors_info.append((i, ring_info))
        elif ring_info.area > 0:
            # ring is a hole
            holes_info.append((i, ring_info))
        else:  # ring_info.area == 0
            # "the degenerate, zero length or zero area
            # parts that might result are not allowed "
            # TODO: Warn?   Check for floating point precision?
            raise ShapefileException(f"Ring has zero area: {rings[ring_info.r_index]}")

    # no exteriors, be nice and assume due to incorrect winding order
    if len(exteriors_info) == 0:
        if return_errors is not None:
            return_errors["polygon_only_holes"] = len(holes_info)
        # add as single exterior without any holes
        return [[rings[info.r_index]] for i, info in holes_info]

    # if only one exterior, then all holes belong to that exterior
    if len(exteriors_info) == 1:
        # exit early
        return [
            [
                rings[exteriors_info[0][1].r_index],
                *(rings[info.r_index] for i, info in holes_info),
            ]
        ]

    # assert len(exteriors) > 1:
    # multiple exteriors, ie multi-polygon, have to group holes with correct exterior
    # shapefile format does not specify which holes belong to which exteriors
    # so have to do efficient multi-stage checking of hole-to-exterior containment

    # exit early if no holes
    if not holes_info:
        return [[rings[info.r_index]] for i, info in exteriors_info]

    # first determine each hole's candidate exteriors based on simple bbox contains test
    holes_exteriors: dict[_RingInfo, list[tuple[int, _RingInfo]]] = (
        collections.defaultdict(list)
    )
    exteriors_holes: dict[_RingInfo, list[_RingInfo]] = collections.defaultdict(list)

    for ith_biggest, hole_info in holes_info:
        for jth_biggest, ext_info in exteriors_info:
            # rings_info was sorted into decreasing order by size
            if abs(ext_info.area) < abs(hole_info.area):
                break
            if bbox_contains(ext_info.bbox, hole_info.bbox):
                holes_exteriors[hole_info].append((jth_biggest, ext_info))

    # # then, for holes with still more than one possible exterior, do more detailed hole-in-ring test
    for hole_info, ext_candidates in list(holes_exteriors.items()):
        ccw = hole_info.area > 0
        hole = rings[hole_info.r_index]
        hole_sample_pt = ring_sample(hole, ccw=ccw)
        # exterior candidate with the smallest area is the hole's most immediate parent
        for jth_biggest, candidate_info in reversed(ext_candidates):
            if ring_contains_point(rings[candidate_info.r_index], hole_sample_pt):
                # Drop other candidates (with bigger areas).
                holes_exteriors[hole_info] = [(jth_biggest, candidate_info)]
                exteriors_holes[candidate_info].append(hole_info)
                break

    orphan_holes = [info for i, info in holes_info if info not in holes_exteriors]
    # each hole should now only belong to one exterior, group into exterior-holes polygons
    polys = [
        [rings[info.r_index] for info in itertools.chain([ext], exteriors_holes[ext])]
        for i, ext in exteriors_info
    ]

    for info in orphan_holes:
        polys.append([rings[info.r_index]])

    if orphan_holes and return_errors is not None:
        return_errors["polygon_orphaned_holes"] = len(orphan_holes)

    return polys


# Could be an Enum, but an isinstance check is still needed.
class _NoShapeTypeSentinel:
    """An instance is the default value for Shape.__init__,
    to preserve old behaviour for anyone who explicitly
    called Shape(shapeType=None).
    """


def _ensure_within_bounds(m: float | None) -> float | None:
    if m is not None and m >= ISDATA_LOWER_BOUND:
        return m
    return None


def _m_from_point(point: PointT, i_m: int) -> float | None:
    if 2 <= i_m < len(point):
        m = point[i_m]
        return _ensure_within_bounds(m)
    return None


def _z_from_point(point: PointT) -> float:
    if len(point) >= 3 and point[2] is not None:
        return point[2]
    return 0.0


def _with_polygon_rings_closed(
    parts: Sequence[PointsT],
) -> list[PointsT]:
    return [part if part[0] == part[-1] else [*part, part[0]] for part in parts]


def _points_and_part_indices(
    parts: list[PointsT],
) -> tuple[list[PointT], list[int]]:
    # Intended for Union[Polyline, Polygon, MultiPoint, MultiPatch]
    """From a list of parts (each part a list of points) return
    a flattened list of points, and a list of indexes into that
    flattened list corresponding to the start of each part.

    Internal method for both multipoints (formed entirely by a single part),
    and shapes that have multiple collections of points (each one
    a part): (poly)lines, polygons, and multipatchs.
    """
    part_indexes: list[int] = []
    points: list[PointT] = []

    for part in parts:
        # set part index position
        part_indexes.append(len(points))
        points.extend(part)

    return points, part_indexes


class CanHaveBboxNoLinesKwargs(TypedDict, total=False):
    oid: int | None
    points: PointsT | None
    parts: Sequence[int] | None  # index of start point of each part
    partTypes: Sequence[int] | None
    bbox: BBox | None
    m: Sequence[float | None] | None
    z: Sequence[float] | None
    mbox: MBox | None
    zbox: ZBox | None
    record_number: int | None


class Shape:
    def __init__(
        self,
        shapeType: int | _NoShapeTypeSentinel = _NoShapeTypeSentinel(),
        points: PointsT | None = None,
        parts: Sequence[int] | None = None,  # index of start point of each part
        lines: list[PointsT] | None = None,
        partTypes: Sequence[int] | None = None,
        oid: int | None = None,
        *,
        m: Sequence[float | None] | None = None,
        z: Sequence[float] | None = None,
        bbox: BBox | None = None,
        mbox: MBox | None = None,
        zbox: ZBox | None = None,
        record_number: int | None = None,
    ):
        """Stores the geometry of the different shape types
        specified in the Shapefile spec. Shape types are
        usually point, polyline, or polygons. Every shape type
        except the "Null" type contains points at some level for
        example vertices in a polygon. If a shape type has
        multiple shapes containing points within a single
        geometry record then those shapes are called parts. Parts
        are designated by their starting index in geometry record's
        list of shapes. For MultiPatch geometry, partTypes designates
        the patch type of each of the parts.
        Lines allows the points-lists and parts to be denoted together
        in one argument.  It is intended for multiple point shapes
        (polylines, polygons and multipatches) but if used as a length-1
        nested list for a multipoint (instead of points for some reason)
        PyShp will not complain, as multipoints only have 1 part internally.
        """

        # Preserve previous behaviour for anyone who set self.shapeType = None
        if isinstance(shapeType, _NoShapeTypeSentinel):
            class_name = self.__class__.__name__
            self.shapeType = SHAPETYPENUM_LOOKUP.get(class_name.upper(), NULL)
        else:
            self.shapeType = shapeType

        if partTypes is not None:
            if self.shapeType != MULTIPATCH:
                raise ShapefileException(
                    f"Only a Multipatch shape supports partTypes, not: {self.__class__.__name__} "
                    f" (shape type: {self.shapeTypeName}) "
                    f"Got: {partTypes=}"
                )
            self.partTypes = _Array[int]("i", partTypes)

        default_points: PointsT = []
        default_parts: list[int] = []

        if points and lines:
            raise ShapefileException(
                "Constructing meaningful Shapes unambiguously from both "
                "points and lines is not supported.  Provide one only. "
                f" Got: {points=} and {lines=}"
            )
        elif not points and not lines:
            if self.shapeType != NULL:
                raise ShapefileException(
                    f"Shape: {self.__class__.__name__} or shape type: {self.shapeTypeName} "
                    "requires non-empty points or non-empty lines."
                    f" Got: {points=} and {lines=}"
                )
        elif self.shapeType == NULL:
            raise ShapefileException(
                f"NullShape or shape type: {self.shapeTypeName} "
                "must have zero points and zero lines (or neither set, or both None). "
                f" Got: {points=} and {lines=}"
            )
        elif self.shapeType in Point_shapeTypes:
            if not points or len(points) >= 2:
                raise ShapefileException(
                    f"Single point Shape: {self.__class__.__name__}, shape type: {self.shapeTypeName} "
                    "requires one point only (and possibly a z coordinate and an m value), not "
                    f"lines. Got: {points=} and {lines=}"
                )
        elif self.shapeType in MultiPoint_shapeTypes and lines and len(lines) >= 2:
            raise ShapefileException(
                f"Multipoint shape: {self.__class__.__name__}, shape type: {self.shapeTypeName} "
                f"is a single part shape, but was given multiple parts - got {lines=}. "
                "Point clouds can be constructed from a list of list points supplied to lines "
                "(instead of points) but only one single 'line' is supported. "
            )

        if lines is not None:
            if self.shapeType in Polygon_shapeTypes:
                lines = _with_polygon_rings_closed(lines)

            default_points, default_parts = _points_and_part_indices(lines)

        elif not parts and self.shapeType in _CanHaveBBox_shapeTypes:
            # TODO:  Raise issue.
            # This ensures Polylines, Polygons and Multipatches with no part information are a single
            # Polyline, Polygon or Multipatch respectively.
            #
            # This is consistent with  MultiPoints shapes having single part index 0 as
            # documented in README.md, also when set from points
            #
            # Alternatively single points could be given parts = [0] too, as they do if formed
            # _from_geojson.
            default_parts = [0]

        # PyShp 2 API compatibility requires self.points = []
        # on NullShapes (and self.parts = []).
        self.points: Sequence[PointT] = points or default_points
        self.parts = _Array[int]("i", parts or default_parts)

        # and a dict to record any captured errors encountered in GeoJSON
        self._errors: dict[str, int] = {}

        # add oid
        self._oid: int = -1 if oid is None else oid

        if self.shapeType != NULL and self.shapeType not in Point_shapeTypes:
            self.bbox: BBox = bbox or self._bbox_from_points()

        ms_found = True
        if m:
            self.m: Sequence[float | None]
            if self.shapeType in PointM_shapeTypes:
                self.m = (_ensure_within_bounds(m[0]),)
            else:
                self.m = [_ensure_within_bounds(x) for x in m]
        elif self.shapeType in _HasM_shapeTypes:
            i_m = 3 if self.shapeType in _HasZ_shapeTypes | PointZ_shapeTypes else 2
            self.m = [_m_from_point(p, i_m) for p in self.points]
        elif self.shapeType in PointM_shapeTypes:
            i_m = 3 if self.shapeType == POINTZ else 2
            self.m = (_m_from_point(self.points[0], i_m),)
        else:
            ms_found = False

        zs_found = True
        if z:
            self.z: Sequence[float]
            if self.shapeType in PointZ_shapeTypes:
                self.z = (z[0],)
            else:
                self.z = _Array[float]("d", z)
        elif self.shapeType in _HasZ_shapeTypes:
            self.z = _Array[float]("d", (_z_from_point(p) for p in self.points))
        elif self.shapeType == POINTZ:
            self.z = (_z_from_point(self.points[0]),)
        else:
            zs_found = False

        if mbox is not None:
            self.mbox: MBox = mbox
        elif ms_found:
            self.mbox = self._mbox_from_ms()

        if zbox is not None:
            self.zbox: ZBox = zbox
        elif zs_found:
            self.zbox = self._zbox_from_zs()

        self.record_number = record_number

    @property
    def oid(self) -> int:
        """The index position of the shape in the original shapefile"""
        return self._oid

    @property
    def shapeTypeName(self) -> str:
        return SHAPETYPE_LOOKUP[self.shapeType]

    @property
    def content_length_B(self) -> int:
        retval = 4  # Shapetype
        st = self.shapeType

        if st == NULL:
            return retval

        if self.shapeType in Point_shapeTypes:
            numPoints = 1
        else:
            numPoints = len(self.points)
            retval += 4

        retval += numPoints * 16  # Main (x,y) points array

        if st in _HasM_shapeTypes or st in PointM_shapeTypes:
            retval += 8 * numPoints  # Marray

        if st in _HasZ_shapeTypes or st in PointZ_shapeTypes:
            retval += 8 * numPoints  # Zarray

        if st in Point_shapeTypes:
            return retval

        if st in _CanHaveBBox_shapeTypes:
            retval += 32

        if st in _HasM_shapeTypes:
            retval += 16  # MMin & MMax

        if st in _HasZ_shapeTypes:
            retval += 16  # ZMin & ZMax

        if st in _CanHaveParts_shapeTypes:
            num_parts = len(self.parts)
            retval += 4 + num_parts * 4  # NumParts & Parts

            if st in MultiPatch_shapeTypes:
                retval += num_parts * 4  # PartTypes

        return retval

    @property
    def points_2D(self) -> list[Point2D]:
        return [(x, y) for (x, y, *_rest) in self.points]

    @property
    def points_3D(self) -> list[Point3D]:
        zs = getattr(self, "z", None)
        if zs is None:
            return [(x, y, _z_from_point((x, y))) for (x, y, *_rest) in self.points]
        return [(x, y, z) for (x, y, *_rest), z in zip(self.points, zs)]

    def _lines(self, points: Sequence[PointTVar]) -> Iterator[list[PointTVar]]:
        for start, end in itertools.pairwise(
            itertools.chain(self.parts, [len(points)])
        ):
            yield list(points[start:end])

    @property
    def lines(self) -> Iterator[list[PointT]]:
        return self._lines(self.points)

    @property
    def lines_2D(self) -> Iterator[list[Point2D]]:
        return self._lines(self.points_2D)

    @property
    def lines_3D(self) -> Iterator[list[Point3D]]:
        return self._lines(self.points_3D)

    def __repr__(self) -> str:
        class_name = self.__class__.__name__
        if class_name == "Shape":
            return f"Shape #{self._oid}: {self.shapeTypeName}"
        return f"{class_name} #{self._oid}"

    def _bbox_from_points(self) -> BBox:
        xs: list[float] = []
        ys: list[float] = []

        for point in self.points:
            xs.append(point[0])
            ys.append(point[1])

        return BBox(min(xs), min(ys), max(xs), max(ys))

    def _mbox_from_ms(self) -> MBox:
        ms: list[float] = [m for m in self.m if m is not None]

        if not ms:
            return MBox(None, None)
            # # only if none of the shapes had m values, should mbox be set to missing m values
            # ms.append(NODATA)

        return MBox(min(ms), max(ms))

    def _zbox_from_zs(self) -> ZBox:
        return ZBox(min(self.z), max(self.z))

    @property
    def __geo_interface__(self) -> GeoJSONHomogeneousGeometryObject:
        if self.shapeType in Point_shapeTypes:
            # point
            if len(self.points) == 0:
                # the shape has no coordinate information, i.e. is 'empty'
                # the geojson spec does not define a proper null-geometry type
                # however, it does allow geometry types with 'empty' coordinates to be interpreted as null-geometries
                return {"type": "Point", "coordinates": ()}

            return {"type": "Point", "coordinates": self.points[0]}

        if self.shapeType in MultiPoint_shapeTypes:
            if len(self.points) == 0:
                # the shape has no coordinate information, i.e. is 'empty'
                # the geojson spec does not define a proper null-geometry type
                # however, it does allow geometry types with 'empty' coordinates to be interpreted as null-geometries
                return {"type": "MultiPoint", "coordinates": []}

            # multipoint
            return {
                "type": "MultiPoint",
                "coordinates": self.points,
            }

        if self.shapeType in Polyline_shapeTypes:
            if len(self.parts) == 0:
                # the shape has no coordinate information, i.e. is 'empty'
                # the geojson spec does not define a proper null-geometry type
                # however, it does allow geometry types with 'empty' coordinates to be interpreted as null-geometries
                return {"type": "LineString", "coordinates": []}

            if len(self.parts) == 1:
                # linestring
                return {
                    "type": "LineString",
                    "coordinates": self.points,
                }

            # assert len(self.parts) > 1
            # multilinestring
            ps = None
            coordinates = []
            for part in self.parts:
                if ps is None:
                    ps = part
                    continue

                coordinates.append(list(self.points[ps:part]))
                ps = part

            # from previous if len(self.parts) checks so part is defined
            coordinates.append(list(self.points[part:]))
            return {"type": "MultiLineString", "coordinates": coordinates}

        if self.shapeType in Polygon_shapeTypes:
            if len(self.parts) == 0:
                # the shape has no coordinate information, i.e. is 'empty'
                # the geojson spec does not define a proper null-geometry type
                # however, it does allow geometry types with 'empty' coordinates to be interpreted as null-geometries
                return {"type": "Polygon", "coordinates": []}

            # get all polygon rings
            rings = list(self.lines_2D)

            # organize rings into list of polygons, where each polygon is defined as list of rings.
            # the first ring is the exterior and any remaining rings are holes (same as GeoJSON).
            polys = organize_polygon_rings(rings, self._errors)

            # if VERBOSE is True, issue detailed warning about any shape errors
            # encountered during the Shapefile to GeoJSON conversion
            if VERBOSE and self._errors:
                header = f"Possible issue encountered when converting Shape #{self.oid} to GeoJSON: "
                orphans = self._errors.get("polygon_orphaned_holes", None)
                if orphans:
                    msg = (
                        header
                        + "Shapefile format requires that all polygon interior holes be contained by an exterior ring, \
but the Shape contained interior holes (defined by counter-clockwise orientation in the shapefile format) that were \
orphaned, i.e. not contained by any exterior rings. The rings were still included but were \
encoded as GeoJSON exterior rings instead of holes."
                    )
                    logger.warning(msg)
                only_holes = self._errors.get("polygon_only_holes", None)
                if only_holes:
                    msg = (
                        header
                        + "Shapefile format requires that polygons contain at least one exterior ring, \
but the Shape was entirely made up of interior holes (defined by counter-clockwise orientation in the shapefile format). The rings were \
still included but were encoded as GeoJSON exterior rings instead of holes."
                    )
                    logger.warning(msg)

            # return as geojson
            if len(polys) == 1:
                return {"type": "Polygon", "coordinates": polys[0]}

            return {"type": "MultiPolygon", "coordinates": polys}

        raise GeoJSON_Error(
            f'Shape type "{SHAPETYPE_LOOKUP[self.shapeType]}" cannot be represented as GeoJSON.'
        )

    @staticmethod
    def _from_geojson(geoj: GeoJSONHomogeneousGeometryObject) -> Shape:
        """This method contains lots of repeated look ups to the same
        values in geoj.
        This is to allow mypy to narrow the type of geoj to a specific
        GeoJSON TypedDict.
        """
        shapeType = GEOJSON_TO_SHAPETYPE.get(geoj["type"], None)
        if shapeType is None:
            raise GeoJSON_Error(
                f"Cannot create Shape from GeoJSON type '{geoj['type']}'"
            )

        if shapeType == NULL or geoj["coordinates"] == ():
            return NullShape()

        # set points and parts
        points: PointsT
        parts: list[int]
        if geoj["type"] == "Point" and geoj["coordinates"]:
            points = [geoj["coordinates"]]
            parts = []
        elif geoj["type"] == "MultiPoint" or geoj["type"] == "LineString":
            points = geoj["coordinates"]
            parts = [0]
        elif geoj["type"] == "Polygon":
            points = []
            parts = []
            index = 0
            for i, ext_or_hole in enumerate(geoj["coordinates"]):
                # although the latest GeoJSON spec states that exterior rings should have
                # counter-clockwise orientation, we explicitly check orientation since older
                # GeoJSONs might not enforce this.
                if i == 0 and not is_cw(ext_or_hole):
                    # flip exterior direction
                    ext_or_hole = rewind(ext_or_hole)
                elif i > 0 and is_cw(ext_or_hole):
                    # flip hole direction
                    ext_or_hole = rewind(ext_or_hole)
                points.extend(ext_or_hole)
                parts.append(index)
                index += len(ext_or_hole)
        elif geoj["type"] == "MultiLineString":
            points = []
            parts = []
            index = 0
            for linestring in geoj["coordinates"]:
                points.extend(linestring)
                parts.append(index)
                index += len(linestring)
        elif geoj["type"] == "MultiPolygon":
            points = []
            parts = []
            index = 0
            for polygon in geoj["coordinates"]:
                for i, ext_or_hole in enumerate(polygon):
                    # although the latest GeoJSON spec states that exterior rings should have
                    # counter-clockwise orientation, we explicitly check orientation since older
                    # GeoJSONs might not enforce this.
                    if i == 0 and not is_cw(ext_or_hole):
                        # flip exterior direction
                        ext_or_hole = rewind(ext_or_hole)
                    elif i > 0 and is_cw(ext_or_hole):
                        # flip hole direction
                        ext_or_hole = rewind(ext_or_hole)
                    points.extend(ext_or_hole)
                    parts.append(index)
                    index += len(ext_or_hole)
        return Shape(shapeType=shapeType, points=points, parts=parts)

    @classmethod
    def _from_geo_interface_or_dict(
        cls, s: HasGeoInterface | GeoJSONHomogeneousGeometryObject
    ) -> Shape:
        if isinstance(s, HasGeoInterface):
            shape_dict = s.__geo_interface__
        elif isinstance(s, dict):  # TypedDict is a dict at runtime
            shape_dict = s
        else:
            raise TypeError(
                "Can only write Shape objects, GeoJSON dictionaries, "
                "or objects with the __geo_interface__, "
                f"not: {s}"
            )
        return cls._from_geojson(shape_dict)


def _try_write_shape_record_header_to_byte_stream(
    b_io: WriteableBinStream,
    s: Shape,
    record_number: int | None = None,
) -> int:
    if record_number is None:
        record_number = s.record_number
    if record_number is None:
        raise ValueError(
            "record_number must be given directly, or be available on s. "
            f" Got: {record_number=} and {s=}"
        )
    content_length_16bw = s.content_length_B // 2
    # assert (s.content_length_B % 2) == 0
    return b_io.write(pack(">2i", record_number, content_length_16bw))


# Need unused arguments to keep the same call signature for
# different implementations of from_byte_stream and write_to_byte_stream
class NullShape(Shape):
    # Shape.shapeType = NULL already,
    # to preserve handling of default args in Shape.__init__
    # Repeated for the avoidance of doubt.
    def __init__(
        self,
        oid: int | None = None,
        record_number: int | None = None,
    ):
        Shape.__init__(self, shapeType=NULL, oid=oid, record_number=record_number)

    @staticmethod
    def from_byte_stream(
        shapeType: int,
        b_io: ReadSeekableBinStream,
        next_shape_pos: int,
        oid: int | None = None,
        bbox: BBox | None = None,
        record_number: int | None = None,
    ) -> NullShape:
        """In the ESRI spec, Null shapes are defined in .shp files
        entirely by a single integer encoding shape type 0
        (this happens in ShpWriter._shp_record, amongst the shape
        record header code).
        """
        # Shape.__init__ sets self.points = points or []
        return NullShape(oid=oid, record_number=record_number)

    @staticmethod
    def write_to_byte_stream(
        b_io: WriteableBinStream,
        s: Shape,
        i: int,
        record_number: int | None = None,
        include_header: bool = False,
    ) -> int:
        n = 0  # Num bytes written
        if include_header:
            n += _try_write_shape_record_header_to_byte_stream(b_io, s, record_number)
        n += b_io.write(pack("<i", s.shapeType))
        # assert n == 12
        return n


_CanHaveBBox_shapeTypes = frozenset(
    [
        POLYLINE,
        POLYLINEM,
        POLYLINEZ,
        MULTIPOINT,
        MULTIPOINTM,
        MULTIPOINTZ,
        POLYGON,
        POLYGONM,
        POLYGONZ,
        MULTIPATCH,
    ]
)


class _CanHaveBBox(Shape):
    """As well as setting bounding boxes, we also utilize the
    fact that this mixin only applies to all the shapes that are
    not a single point (polylines, polygons, multipatches and multipoints).
    """

    @staticmethod
    def _read_bbox_from_byte_stream(b_io: ReadableBinStream) -> BBox:
        return BBox(*unpack("<4d", b_io.read(32)))

    @staticmethod
    def _write_bbox_to_byte_stream(
        b_io: WriteableBinStream, i: int, bbox: BBox | None
    ) -> int:
        if not bbox or len(bbox) != 4:
            raise ShapefileException(f"Four numbers required for bbox. Got: {bbox}")
        try:
            return b_io.write(pack("<4d", *bbox))
        except StructError:
            raise ShapefileException(
                f"Failed to write bounding box for record {i}. Expected floats."
            )

    @staticmethod
    def _read_npoints_from_byte_stream(b_io: ReadableBinStream) -> int:
        (nPoints,) = unpack("<i", b_io.read(4))
        # cast(int, ...) needed until mypy interprets struct fmt strings
        # https://github.com/python/mypy/issues/20869
        return cast(int, nPoints)

    @staticmethod
    def _write_npoints_to_byte_stream(b_io: WriteableBinStream, s: _CanHaveBBox) -> int:
        return b_io.write(pack("<i", len(s.points)))

    @staticmethod
    def _read_points_from_byte_stream(
        b_io: ReadableBinStream, nPoints: int
    ) -> list[Point2D]:
        flat = unpack(f"<{2 * nPoints}d", b_io.read(16 * nPoints))
        return list(zip(*(iter(flat),) * 2))

    @staticmethod
    def _write_points_to_byte_stream(
        b_io: WriteableBinStream, s: _CanHaveBBox, i: int
    ) -> int:
        x_ys: list[float] = []
        for point in s.points:
            x_ys.extend(point[:2])
        try:
            return b_io.write(pack(f"<{len(x_ys)}d", *x_ys))
        except StructError:
            raise ShapefileException(
                f"Failed to write points for record {i}. Expected floats."
            )

    @classmethod
    def from_byte_stream(
        cls,
        shapeType: int,
        b_io: ReadSeekableBinStream,
        next_shape_pos: int,
        oid: int | None = None,
        bbox: BBox | None = None,
        record_number: int | None = None,
    ) -> Shape | None:

        if shapeType in SHAPETYPE_LOOKUP:
            b_io.seek(4)
        else:
            (shapeType,) = unpack(">i", b_io.read(4))

        ShapeClass = cast(type[_CanHaveBBox], SHAPE_CLASS_FROM_SHAPETYPE[shapeType])

        kwargs: CanHaveBboxNoLinesKwargs = {"oid": oid, "record_number": record_number}
        kwargs["bbox"] = shape_bbox = cls._read_bbox_from_byte_stream(b_io)

        # if bbox specified and no overlap, skip this shape
        if bbox is not None and not bbox_overlap(bbox, shape_bbox):
            # because we stop parsing this shape, caller must skip to beginning of
            # next shape after we return (as done in f.seek(next_shape_pos))
            return None

        nParts: int | None = (
            _CanHaveParts._read_nparts_from_byte_stream(b_io)
            if shapeType in _CanHaveParts_shapeTypes
            else None
        )
        nPoints: int = cls._read_npoints_from_byte_stream(b_io)
        # Previously, we also set __zmin = __zmax = __mmin = __mmax = None

        if nParts:
            kwargs["parts"] = _CanHaveParts._read_parts_from_byte_stream(b_io, nParts)
            if shapeType == MULTIPATCH:
                kwargs["partTypes"] = MultiPatch._read_part_types_from_byte_stream(
                    b_io, nParts
                )

        if nPoints:
            kwargs["points"] = cast(
                PointsT, cls._read_points_from_byte_stream(b_io, nPoints)
            )

            if shapeType in _HasZ_shapeTypes:
                kwargs["zbox"], kwargs["z"] = _HasZ._read_zs_from_byte_stream(
                    b_io, nPoints
                )

            if shapeType in _HasM_shapeTypes:
                kwargs["mbox"], kwargs["m"] = _HasM._read_ms_from_byte_stream(
                    b_io, nPoints, next_shape_pos
                )

        return ShapeClass(**kwargs)

    @staticmethod
    def write_to_byte_stream(
        b_io: WriteableBinStream,
        s: Shape,
        i: int,
        record_number: int | None = None,
        include_header: bool = False,
    ) -> int:
        # We use static methods here and below,
        # to support s only being an instance of the
        # Shape base class (with shapeType set)
        # i.e. not necessarily one of our newer shape specific
        # sub classes.

        n = 0
        if include_header:
            n += _try_write_shape_record_header_to_byte_stream(b_io, s, record_number)

        n += b_io.write(pack("<i", s.shapeType))

        if s.shapeType in _CanHaveBBox_shapeTypes:
            n += _CanHaveBBox._write_bbox_to_byte_stream(b_io, i, s.bbox)

        if s.shapeType in _CanHaveParts_shapeTypes:
            n += _CanHaveParts._write_nparts_to_byte_stream(
                b_io, cast(_CanHaveParts, s)
            )
        # Shape types with multiple points per record
        if s.shapeType in _CanHaveBBox_shapeTypes:
            n += _CanHaveBBox._write_npoints_to_byte_stream(b_io, cast(_CanHaveBBox, s))
        # Write part indexes.  Includes MultiPatch
        if s.shapeType in _CanHaveParts_shapeTypes:
            n += _CanHaveParts._write_part_indices_to_byte_stream(
                b_io, cast(_CanHaveParts, s)
            )

        if s.shapeType in MultiPatch_shapeTypes:
            n += MultiPatch._write_part_types_to_byte_stream(b_io, cast(MultiPatch, s))
        # Write points for multiple-point records
        if s.shapeType in _CanHaveBBox_shapeTypes:
            n += _CanHaveBBox._write_points_to_byte_stream(
                b_io, cast(_CanHaveBBox, s), i
            )
        if s.shapeType in _HasZ_shapeTypes:
            n += _HasZ._write_zs_to_byte_stream(b_io, cast(_HasZ, s), i, s.zbox)

        if s.shapeType in _HasM_shapeTypes:
            n += _HasM._write_ms_to_byte_stream(b_io, cast(_HasM, s), i, s.mbox)

        return n


_CanHaveParts_shapeTypes = frozenset(
    [
        POLYLINE,
        POLYLINEM,
        POLYLINEZ,
        POLYGON,
        POLYGONM,
        POLYGONZ,
        MULTIPATCH,
    ]
)


class _CanHaveParts(_CanHaveBBox):
    # The parts attribute is initialised by
    # the base class Shape's __init__, to parts or [].
    # "Can Have Parts" should be read as "Can Have non-empty parts".

    @staticmethod
    def _read_nparts_from_byte_stream(b_io: ReadableBinStream) -> int:
        (nParts,) = unpack("<i", b_io.read(4))
        return cast(int, nParts)

    @staticmethod
    def _write_nparts_to_byte_stream(b_io: WriteableBinStream, s: _CanHaveParts) -> int:
        return b_io.write(pack("<i", len(s.parts)))

    @staticmethod
    def _read_parts_from_byte_stream(
        b_io: ReadableBinStream, nParts: int
    ) -> _Array[int]:
        return _Array[int]("i", unpack(f"<{nParts}i", b_io.read(nParts * 4)))

    @staticmethod
    def _write_part_indices_to_byte_stream(
        b_io: WriteableBinStream, s: _CanHaveParts
    ) -> int:
        return b_io.write(pack(f"<{len(s.parts)}i", *s.parts))


Point_shapeTypes = frozenset([POINT, POINTM, POINTZ])


class Point(Shape):
    # We also use the fact that the single Point types are the only
    # shapes that cannot have their own bounding box (a user supplied
    # bbox is still used to filter out points).
    def __init__(
        self,
        x: float,
        y: float,
        oid: int | None = None,
        record_number: int | None = None,
    ):
        Shape.__init__(self, points=[(x, y)], oid=oid, record_number=record_number)

    @staticmethod
    def _x_y_from_byte_stream(b_io: ReadableBinStream) -> tuple[float, float]:
        x, y = unpack("<2d", b_io.read(16))
        # Convert to tuple
        return x, y

    @staticmethod
    def _write_x_y_to_byte_stream(
        b_io: WriteableBinStream, x: float, y: float, i: int
    ) -> int:
        try:
            return b_io.write(pack("<2d", x, y))
        except StructError:
            raise ShapefileException(
                f"Failed to write point for record {i}. Expected floats."
            )

    @classmethod
    def from_byte_stream(
        cls,
        shapeType: int,
        b_io: ReadSeekableBinStream,
        next_shape_pos: int,
        oid: int | None = None,
        bbox: BBox | None = None,
        record_number: int | None = None,
    ) -> Shape | None:

        if shapeType in SHAPETYPE_LOOKUP:
            b_io.seek(4)
        else:
            (shapeType,) = unpack(">i", b_io.read(4))
        x, y = cls._x_y_from_byte_stream(b_io)

        if bbox is not None:
            # create bounding box for Point by duplicating coordinates
            # skip shape if no overlap with bounding box
            if not bbox_overlap(bbox, BBox(x, y, x, y)):
                return None
        elif shapeType == POINT:
            return Point(x=x, y=y, oid=oid, record_number=record_number)

        if shapeType == POINTZ:
            z = PointZ._read_single_point_zs_from_byte_stream(b_io)[0]

        m = PointM._read_single_point_ms_from_byte_stream(b_io, next_shape_pos)[0]

        if shapeType == POINTZ:
            return PointZ(x=x, y=y, z=z, m=m, oid=oid, record_number=record_number)

        return PointM(x=x, y=y, m=m, oid=oid, record_number=record_number)
        # return Shape(shapeType=shapeType, points=[(x, y)], z=zs, m=ms, oid=oid)

    @staticmethod
    def write_to_byte_stream(
        b_io: WriteableBinStream,
        s: Shape,
        i: int,
        record_number: int | None = None,
        include_header: bool = False,
    ) -> int:

        n = 0
        if include_header:
            n += _try_write_shape_record_header_to_byte_stream(b_io, s, record_number)

        n += b_io.write(pack("<i", s.shapeType))

        # Serialize a single point
        x, y = s.points[0][0], s.points[0][1]
        n += Point._write_x_y_to_byte_stream(b_io, x, y, i)

        # Write a single Z value
        if s.shapeType in PointZ_shapeTypes:
            n += PointZ._write_single_z_value_to_byte_stream(b_io, cast(PointZ, s), i)

        # Write a single M value
        if s.shapeType in PointM_shapeTypes:
            n += PointM._write_single_m_value_to_byte_stream(b_io, cast(PointM, s), i)

        return n


Polyline_shapeTypes = frozenset([POLYLINE, POLYLINEM, POLYLINEZ])


class Polyline(_CanHaveParts):
    def __init__(
        self,
        *args: PointsT,
        lines: list[PointsT] | None = None,
        points: PointsT | None = None,
        parts: list[int] | None = None,
        bbox: BBox | None = None,
        oid: int | None = None,
        record_number: int | None = None,
    ):
        if args:
            if lines:
                raise ShapefileException(
                    "Specify Either: a) positional args, or: b) the keyword arg lines. "
                    f"Not both.  Got both: {args} and {lines=}. "
                    "If this was intentional, after the other positional args, "
                    "the arg passed to lines can be unpacked (arg1, arg2, *more_args, *lines, oid=oid,...)"
                )
            lines = list(args)
        Shape.__init__(
            self,
            lines=lines,
            points=points,
            parts=parts,
            bbox=bbox,
            oid=oid,
            record_number=record_number,
        )


Polygon_shapeTypes = frozenset([POLYGON, POLYGONM, POLYGONZ])


class Polygon(_CanHaveParts):
    def __init__(
        self,
        *args: PointsT,
        lines: list[PointsT] | None = None,
        parts: list[int] | None = None,
        points: PointsT | None = None,
        bbox: BBox | None = None,
        oid: int | None = None,
        record_number: int | None = None,
    ):
        lines = list(args) if args else lines
        Shape.__init__(
            self,
            lines=lines,
            points=points,
            parts=parts,
            bbox=bbox,
            oid=oid,
            record_number=record_number,
        )


MultiPoint_shapeTypes = frozenset([MULTIPOINT, MULTIPOINTM, MULTIPOINTZ])


class MultiPoint(_CanHaveBBox):
    def __init__(
        self,
        *args: PointT,
        points: PointsT | None = None,
        bbox: BBox | None = None,
        oid: int | None = None,
        record_number: int | None = None,
    ):
        if args:
            if points:
                raise ShapefileException(
                    "Specify Either: a) positional args, or: b) the keyword arg points. "
                    f"Not both.  Got both: {args} and {points=}. "
                    "If this was intentional, after the other positional args, "
                    "the arg passed to points can be unpacked, e.g. "
                    " (arg1, arg2, *more_args, *points, oid=oid,...)"
                )
            points = list(args)
        Shape.__init__(
            self, points=points, bbox=bbox, oid=oid, record_number=record_number
        )


# Not a PointM or a PointZ
_HasM_shapeTypes = frozenset(
    [
        POLYLINEM,
        POLYLINEZ,
        POLYGONM,
        POLYGONZ,
        MULTIPOINTM,
        MULTIPOINTZ,
        MULTIPATCH,
    ]
)


def replace_None_with_NODATA(ms: Iterable[float | None]) -> list[float]:
    return [m if m is not None else NODATA for m in ms]


class _HasM(_CanHaveBBox):
    m: Sequence[float | None]

    @staticmethod
    def _read_ms_from_byte_stream(
        b_io: ReadSeekableBinStream, nPoints: int, next_shape_pos: int
    ) -> tuple[MBox | None, list[float | None]]:
        mbox = None  # Ensure mbox is always defined
        if next_shape_pos - b_io.tell() >= 16:
            mbox = MBox(*unpack("<2d", b_io.read(16)))
        # Measure values less than -10e38 are nodata values according to the spec
        if next_shape_pos - b_io.tell() >= nPoints * 8:
            ms = []
            for m in unpack(f"<{nPoints}d", b_io.read(nPoints * 8)):
                if m >= ISDATA_LOWER_BOUND:
                    ms.append(m)
                else:
                    ms.append(None)
        else:
            ms = [None for _ in range(nPoints)]
        return mbox, ms

    @staticmethod
    def _write_ms_to_byte_stream(
        b_io: WriteableBinStream, s: _HasM, i: int, mbox: MBox | None
    ) -> int:
        if not mbox or len(mbox) != 2:
            raise ShapefileException(f"Two numbers required for mbox. Got: {mbox}")
        # Write m extremes and values
        # When reading a file, pyshp converts NODATA m values to None, so here we make sure to convert them back to NODATA
        # Note: missing m values are autoset to NODATA.
        try:
            num_bytes_written = b_io.write(pack("<2d", *replace_None_with_NODATA(mbox)))
        except StructError:
            raise ShapefileException(
                f"Failed to write measure extremes for record {i}. Expected floats"
            )
        ms_to_encode = replace_None_with_NODATA(s.m)
        try:
            num_bytes_written += b_io.write(pack(f"<{len(s.m)}d", *ms_to_encode))
        except StructError:
            raise ShapefileException(
                f"Failed to write measure values for record {i}. Expected floats"
            )

        return num_bytes_written


# Not a PointZ
_HasZ_shapeTypes = frozenset(
    [
        POLYLINEZ,
        POLYGONZ,
        MULTIPOINTZ,
        MULTIPATCH,
    ]
)


class _HasZ(_CanHaveBBox):
    z: Sequence[float]

    @staticmethod
    def _read_zs_from_byte_stream(
        b_io: ReadableBinStream, nPoints: int
    ) -> tuple[ZBox, Sequence[float]]:
        zbox = ZBox(*unpack("<2d", b_io.read(16)))
        return zbox, _Array[float]("d", unpack(f"<{nPoints}d", b_io.read(nPoints * 8)))

    @staticmethod
    def _write_zs_to_byte_stream(
        b_io: WriteableBinStream, s: _HasZ, i: int, zbox: ZBox | None
    ) -> int:
        if not zbox or len(zbox) != 2:
            raise ShapefileException(f"Two numbers required for zbox. Got: {zbox}")

        # Write z extremes and values
        # Note: missing z values are autoset to 0, but not sure if this is ideal.
        try:
            num_bytes_written = b_io.write(pack("<2d", *zbox))
        except StructError:
            raise ShapefileException(
                f"Failed to write elevation extremes (ZBox) for record {i}. Expected floats."
            )
        try:
            num_bytes_written += b_io.write(pack(f"<{len(s.z)}d", *s.z))
        except StructError:
            raise ShapefileException(
                f"Failed to write elevation values (z) for record {i}. Expected floats."
            )

        return num_bytes_written


MultiPatch_shapeTypes = frozenset([MULTIPATCH])


class MultiPatch(_HasM, _HasZ, _CanHaveParts):
    def __init__(
        self,
        *args: PointsT,
        lines: list[PointsT] | None = None,
        partTypes: list[int] | None = None,
        z: list[float] | None = None,
        m: list[float | None] | None = None,
        points: PointsT | None = None,
        parts: list[int] | None = None,
        bbox: BBox | None = None,
        mbox: MBox | None = None,
        zbox: ZBox | None = None,
        oid: int | None = None,
        record_number: int | None = None,
    ):
        if args:
            if lines:
                raise ShapefileException(
                    "Specify Either: a) positional args, or: b) the keyword arg lines. "
                    f"Not both.  Got both: {args} and {lines=}. "
                    "If this was intentional, after the other positional args, "
                    "the arg passed to lines can be unpacked (arg1, arg2, *more_args, *lines, oid=oid,...)"
                )
            lines = list(args)
        Shape.__init__(
            self,
            lines=lines,
            points=points,
            parts=parts,
            partTypes=partTypes,
            z=z,
            m=m,
            bbox=bbox,
            zbox=zbox,
            mbox=mbox,
            oid=oid,
            record_number=record_number,
        )

    @staticmethod
    def _read_part_types_from_byte_stream(
        b_io: ReadableBinStream, nParts: int
    ) -> Sequence[int]:
        return _Array[int]("i", unpack(f"<{nParts}i", b_io.read(nParts * 4)))

    @staticmethod
    def _write_part_types_to_byte_stream(b_io: WriteableBinStream, s: Shape) -> int:
        return b_io.write(pack(f"<{len(s.partTypes)}i", *s.partTypes))


PointM_shapeTypes = frozenset([POINTM, POINTZ])


class PointM(Point):
    def __init__(
        self,
        x: float,
        y: float,
        # same default as in Writer._shp_record (if s.shapeType in (11, 21):)
        # PyShp encodes None m values as NODATA
        m: float | None = None,
        oid: int | None = None,
        record_number: int | None = None,
    ):
        Shape.__init__(
            self, points=[(x, y)], m=(m,), oid=oid, record_number=record_number
        )

    @staticmethod
    def _read_single_point_ms_from_byte_stream(
        b_io: ReadSeekableBinStream, next_shape_pos: int
    ) -> tuple[float | None]:
        if next_shape_pos - b_io.tell() >= 8:
            (m,) = unpack("<d", b_io.read(8))
        else:
            m = NODATA
        # Measure values less than -10e38 are nodata values according to the spec
        if m >= ISDATA_LOWER_BOUND:
            return (m,)
        else:
            return (None,)

    @staticmethod
    def _write_single_m_value_to_byte_stream(
        b_io: WriteableBinStream, s: PointM, i: int
    ) -> int:

        m = s.m[0] if s.m else None
        # Set missing m values to NODATA.
        m_to_encode = m if m is not None else NODATA

        try:
            return b_io.write(pack("<1d", m_to_encode))
        except StructError:
            raise ShapefileException(
                f"Failed to write measure value for record {i}. Expected floats."
            )


PolylineM_shapeTypes = frozenset([POLYLINEM, POLYLINEZ])


class PolylineM(Polyline, _HasM):
    def __init__(
        self,
        *args: PointsT,
        lines: list[PointsT] | None = None,
        parts: list[int] | None = None,
        m: Sequence[float | None] | None = None,
        points: PointsT | None = None,
        bbox: BBox | None = None,
        mbox: MBox | None = None,
        oid: int | None = None,
        record_number: int | None = None,
    ):
        if args:
            if lines:
                raise ShapefileException(
                    "Specify Either: a) positional args, or: b) the keyword arg lines. "
                    f"Not both.  Got both: {args} and {lines=}. "
                    "If this was intentional, after the other positional args, "
                    "the arg passed to lines can be unpacked (arg1, arg2, *more_args, *lines, oid=oid,...)"
                )
            lines = list(args)
        Shape.__init__(
            self,
            lines=lines,
            points=points,
            parts=parts,
            m=m,
            bbox=bbox,
            mbox=mbox,
            oid=oid,
            record_number=record_number,
        )


PolygonM_shapeTypes = frozenset([POLYGONM, POLYGONZ])


class PolygonM(Polygon, _HasM):
    def __init__(
        self,
        *args: PointsT,
        lines: list[PointsT] | None = None,
        parts: list[int] | None = None,
        m: list[float | None] | None = None,
        points: PointsT | None = None,
        bbox: BBox | None = None,
        mbox: MBox | None = None,
        oid: int | None = None,
        record_number: int | None = None,
    ):
        if args:
            if lines:
                raise ShapefileException(
                    "Specify Either: a) positional args, or: b) the keyword arg lines. "
                    f"Not both.  Got both: {args} and {lines=}. "
                    "If this was intentional, after the other positional args, "
                    "the arg passed to lines can be unpacked (arg1, arg2, *more_args, *lines, oid=oid,...)"
                )
            lines = list(args)
        Shape.__init__(
            self,
            lines=lines,
            points=points,
            parts=parts,
            m=m,
            bbox=bbox,
            mbox=mbox,
            oid=oid,
            record_number=record_number,
        )


MultiPointM_shapeTypes = frozenset([MULTIPOINTM, MULTIPOINTZ])


class MultiPointM(MultiPoint, _HasM):
    def __init__(
        self,
        *args: PointT,
        points: PointsT | None = None,
        m: Sequence[float | None] | None = None,
        bbox: BBox | None = None,
        mbox: MBox | None = None,
        oid: int | None = None,
        record_number: int | None = None,
    ):
        if args:
            if points:
                raise ShapefileException(
                    "Specify Either: a) positional args, or: b) the keyword arg points. "
                    f"Not both.  Got both: {args} and {points=}. "
                    "If this was intentional, after the other positional args, "
                    "the arg passed to points can be unpacked, e.g. "
                    " (arg1, arg2, *more_args, *points, oid=oid,...)"
                )
            points = list(args)
        Shape.__init__(
            self,
            points=points,
            m=m,
            bbox=bbox,
            mbox=mbox,
            oid=oid,
            record_number=record_number,
        )


PointZ_shapeTypes = frozenset([POINTZ])


class PointZ(PointM):
    def __init__(
        self,
        x: float,
        y: float,
        z: float = 0.0,
        m: float | None = None,
        oid: int | None = None,
        record_number: int | None = None,
    ):
        Shape.__init__(
            self, points=[(x, y)], z=(z,), m=(m,), oid=oid, record_number=record_number
        )

    # same default as in Writer._shp_record (if s.shapeType == 11:)
    z: Sequence[float] = (0.0,)

    @staticmethod
    def _read_single_point_zs_from_byte_stream(b_io: ReadableBinStream) -> tuple[float]:
        return unpack("<d", b_io.read(8))

    @staticmethod
    def _write_single_z_value_to_byte_stream(
        b_io: WriteableBinStream, s: PointZ, i: int
    ) -> int:
        # Note: missing z values are autoset to 0, but not sure if this is ideal.
        z: float = s.z[0] if s.z else 0.0
        try:
            return b_io.write(pack("<d", z))
        except StructError:
            raise ShapefileException(
                f"Failed to write elevation value for record {i}. Expected floats."
            )


PolylineZ_shapeTypes = frozenset([POLYLINEZ])


class PolylineZ(PolylineM, _HasZ):
    def __init__(
        self,
        *args: PointsT,
        lines: list[PointsT] | None = None,
        z: list[float] | None = None,
        m: list[float | None] | None = None,
        points: PointsT | None = None,
        parts: list[int] | None = None,
        bbox: BBox | None = None,
        mbox: MBox | None = None,
        zbox: ZBox | None = None,
        oid: int | None = None,
        record_number: int | None = None,
    ):
        if args:
            if lines:
                raise ShapefileException(
                    "Specify Either: a) positional args, or: b) the keyword arg lines. "
                    f"Not both.  Got both: {args} and {lines=}. "
                    "If this was intentional, after the other positional args, "
                    "the arg passed to lines can be unpacked (arg1, arg2, *more_args, *lines, oid=oid,...)"
                )
            lines = list(args)
        Shape.__init__(
            self,
            lines=lines,
            points=points,
            parts=parts,
            z=z,
            m=m,
            bbox=bbox,
            zbox=zbox,
            mbox=mbox,
            oid=oid,
            record_number=record_number,
        )


PolygonZ_shapeTypes = frozenset([POLYGONZ])


class PolygonZ(PolygonM, _HasZ):
    def __init__(
        self,
        *args: PointsT,
        lines: list[PointsT] | None = None,
        parts: list[int] | None = None,
        z: list[float] | None = None,
        m: list[float | None] | None = None,
        points: PointsT | None = None,
        bbox: BBox | None = None,
        mbox: MBox | None = None,
        zbox: ZBox | None = None,
        oid: int | None = None,
        record_number: int | None = None,
    ):
        if args:
            if lines:
                raise ShapefileException(
                    "Specify Either: a) positional args, or: b) the keyword arg lines. "
                    f"Not both.  Got both: {args} and {lines=}. "
                    "If this was intentional, after the other positional args, "
                    "the arg passed to lines can be unpacked (arg1, arg2, *more_args, *lines, oid=oid,...)"
                )
            lines = list(args)
        Shape.__init__(
            self,
            lines=lines,
            points=points,
            parts=parts,
            z=z,
            m=m,
            bbox=bbox,
            mbox=mbox,
            zbox=zbox,
            oid=oid,
            record_number=record_number,
        )


MultiPointZ_shapeTypes = frozenset([MULTIPOINTZ])


class MultiPointZ(MultiPointM, _HasZ):
    def __init__(
        self,
        *args: PointT,
        points: PointsT | None = None,
        z: list[float] | None = None,
        m: Sequence[float | None] | None = None,
        bbox: BBox | None = None,
        mbox: MBox | None = None,
        zbox: ZBox | None = None,
        oid: int | None = None,
        record_number: int | None = None,
    ):
        if args:
            if points:
                raise ShapefileException(
                    "Specify Either: a) positional args, or: b) the keyword arg points. "
                    f"Not both. Got both: {args} and {points=}. "
                    "If this was intentional, after the other positional args, "
                    "the arg passed to points can be unpacked, e.g. "
                    " (arg1, arg2, , ..., *more_args, *points, oid=oid, ...)"
                )
            points = list(args)
        Shape.__init__(
            self,
            points=points,
            bbox=bbox,
            z=z,
            m=m,
            zbox=zbox,
            mbox=mbox,
            oid=oid,
            record_number=record_number,
        )


SHAPE_CLASS_FROM_SHAPETYPE: dict[int, type[NullShape | Point | _CanHaveBBox]] = {
    NULL: NullShape,
    POINT: Point,
    POLYLINE: Polyline,
    POLYGON: Polygon,
    MULTIPOINT: MultiPoint,
    POINTZ: PointZ,
    POLYLINEZ: PolylineZ,
    POLYGONZ: PolygonZ,
    MULTIPOINTZ: MultiPointZ,
    POINTM: PointM,
    POLYLINEM: PolylineM,
    POLYGONM: PolygonM,
    MULTIPOINTM: MultiPointM,
    MULTIPATCH: MultiPatch,
}


def shape_from_byte_stream(
    b_io: ReadSeekableBinStream,
    next_shape_pos: int,
    oid: int | None = None,
    bbox: BBox | None = None,
    record_number: int | None = None,
) -> Shape | None:
    (shapeType,) = unpack("<i", b_io.read(4))
    ShapeClass = SHAPE_CLASS_FROM_SHAPETYPE[shapeType]
    return ShapeClass.from_byte_stream(
        shapeType=-(1 << 31),
        b_io=b_io,
        next_shape_pos=next_shape_pos,
        oid=oid,
        bbox=bbox,
        record_number=record_number,
    )


class _Record(list[RecordValue]):
    """
    A class to hold a record. Subclasses list to ensure compatibility with
    former work and to reuse all the optimizations of the builtin list.
    In addition to the list interface, the values of the record
    can also be retrieved using the field's name. For example if the dbf contains
    a field ID at position 0, the ID can be retrieved with the position, the field name
    as a key, or the field name as an attribute.

    >>> # Create a Record with one field, normally the record is created by the Reader class
    >>> r = _Record({'ID': 0}, [0])
    >>> print(r[0])
    >>> print(r['ID'])
    >>> print(r.ID)
    """

    def __init__(
        self,
        field_positions: dict[str, int],
        values: Iterable[RecordValue],
        oid: int | None = None,
        deletion_flag: bytes = b" ",
    ):
        """
        A Record should be created by the Reader class

        :param field_positions: A dict mapping field names to field positions
        :param values: A sequence of values
        :param oid: The object id, an int (optional)
        """
        self._field_positions = field_positions
        if oid is not None:
            self._oid = oid
        else:
            self._oid = -1
        self._deletion_flag = deletion_flag
        list.__init__(self, values)

    @property
    def deletion_flag(self) -> bytes:
        return self._deletion_flag

    def __getattr__(self, item: str) -> RecordValue:
        """
        __getattr__ is called if an attribute is used that does
        not exist in the normal sense. For example r=Record(...), r.ID
        calls r.__getattr__('ID'), but r.index(5) calls list.index(r, 5)
        :param item: The field name, used as attribute
        :return: Value of the field
        :raises: AttributeError, if item is not a field of the shapefile
                and IndexError, if the field exists but the field's
                corresponding value in the Record does not exist
        """
        try:
            if item == "__setstate__":  # Prevent infinite loop from copy.deepcopy()
                raise AttributeError("_Record does not implement __setstate__")
            index = self._field_positions[item]
            return list.__getitem__(self, index)
        except KeyError:
            raise AttributeError(f"{item} is not a field name")
        except IndexError:
            raise IndexError(
                f"{item} found as a field but not enough values available."
            )

    def __setattr__(self, key: str, value: RecordValue) -> None:
        """
        Sets a value of a field attribute
        :param key: The field name
        :param value: the value of that field
        :return: None
        :raises: AttributeError, if key is not a field of the shapefile
        """
        if key.startswith("_"):  # Prevent infinite loop when setting mangled attribute
            return list.__setattr__(self, key, value)
        try:
            index = self._field_positions[key]
            return list.__setitem__(self, index, value)
        except KeyError:
            raise AttributeError(f"{key} is not a field name")

    @overload
    def __getitem__(self, item: SupportsIndex) -> RecordValue: ...
    @overload
    def __getitem__(self, item: slice) -> list[RecordValue]: ...
    @overload
    def __getitem__(self, item: str) -> RecordValue: ...
    def __getitem__(
        self, item: SupportsIndex | slice | str
    ) -> RecordValue | list[RecordValue]:
        """
        Extends the normal list item access with
        access using a fieldname

        For example r['ID'], r[0]
        :param item: Either the position of the value or the name of a field
        :return: the value of the field
        """
        try:
            return list.__getitem__(self, cast(SupportsIndex | slice, item))
        except TypeError:
            try:
                index = self._field_positions[cast(str, item)]
            except KeyError:
                index = None
        if index is not None:
            return list.__getitem__(self, index)

        raise IndexError(f'"{item}" is not a field name and not an int')

    @overload
    def __setitem__(self, key: SupportsIndex, value: RecordValue) -> None: ...
    @overload
    def __setitem__(self, key: slice, value: Iterable[RecordValue]) -> None: ...
    @overload
    def __setitem__(self, key: str, value: RecordValue) -> None: ...
    def __setitem__(
        self,
        key: SupportsIndex | slice | str,
        value: RecordValue | Iterable[RecordValue],
    ) -> None:
        """
        Extends the normal list item access with
        access using a fieldname

        For example r['ID']=2, r[0]=2
        :param key: Either the position of the value or the name of a field
        :param value: the new value of the field
        """
        ValidKVTuple = (
            tuple[SupportsIndex, RecordValue] | tuple[slice, Iterable[RecordValue]]
        )
        try:
            list.__setitem__(self, *cast(ValidKVTuple, (key, value)))
            return
        except TypeError:
            index = self._field_positions.get(cast(str, key))
            if index is not None:
                list.__setitem__(self, index, cast(RecordValue, value))
                return

            raise IndexError(f"{key} is not a field name and not an int")

    @property
    def oid(self) -> int:
        """The index position of the record in the original shapefile"""
        return self._oid

    def as_dict(self, date_strings: bool = False) -> dict[str, RecordValue]:
        """
        Returns this Record as a dictionary using the field names as keys
        :return: dict
        """
        dct = {f: self[i] for f, i in self._field_positions.items()}
        if date_strings:
            for k, v in dct.items():
                if isinstance(v, date):
                    dct[k] = v.strftime("%Y%m%d")
        return dct

    def __repr__(self) -> str:
        return f"Record #{self._oid}: {list(self)}"

    def __dir__(self) -> list[str]:
        """
        Helps to show the field names in an interactive environment like IPython.
        See: http://ipython.readthedocs.io/en/stable/config/integrating.html

        :return: List of method names and fields
        """
        default = list(
            dir(type(self))
        )  # default list methods and attributes of this class
        fnames = list(self._field_positions.keys())  # plus field names
        return default + fnames

    def __eq__(self, other: Any) -> bool:
        if isinstance(other, _Record):
            if self._field_positions != other._field_positions:
                return False
        return list.__eq__(self, other)


class ShapeRecord:
    """A ShapeRecord object containing a shape along with its attributes.
    Provides the GeoJSON __geo_interface__ to return a Feature dictionary."""

    def __init__(self, shape: Shape | None = None, record: _Record | None = None):
        self.shape = shape
        self.record = record

    @property
    def __geo_interface__(self) -> GeoJSONFeature:
        return {
            "type": "Feature",
            "properties": None
            if self.record is None
            else self.record.as_dict(date_strings=True),
            "geometry": None
            if self.shape is None or self.shape.shapeType == NULL
            else self.shape.__geo_interface__,
        }


class Shapes(list[Shape | None]):
    """A class to hold a list of Shape objects. Subclasses list to ensure compatibility with
    former work and to reuse all the optimizations of the builtin list.
    In addition to the list interface, this also provides the GeoJSON __geo_interface__
    to return a GeometryCollection dictionary."""

    def __repr__(self) -> str:
        return f"Shapes: {list(self)}"

    @property
    def __geo_interface__(self) -> GeoJSONGeometryCollection:
        # Note: currently this will fail if any of the shapes are null-geometries
        # could be fixed by storing the shapefile shapeType upon init, returning geojson type with empty coords
        collection = GeoJSONGeometryCollection(
            type="GeometryCollection",
            geometries=[shape.__geo_interface__ for shape in self if shape is not None],
        )
        return collection


class ShapeRecords(list[ShapeRecord]):
    """A class to hold a list of ShapeRecord objects. Subclasses list to ensure compatibility with
    former work and to reuse all the optimizations of the builtin list.
    In addition to the list interface, this also provides the GeoJSON __geo_interface__
    to return a FeatureCollection dictionary."""

    def __repr__(self) -> str:
        return f"ShapeRecords: {list(self)}"

    @property
    def __geo_interface__(self) -> GeoJSONFeatureCollection:
        return GeoJSONFeatureCollection(
            type="FeatureCollection",
            features=[shaperec.__geo_interface__ for shaperec in self],
        )


def _save_to_named_tmp_file(
    bytes_stream: ReadableBinStream,
    initial_bytes: bytes = b"",
    suffix: str | None = None,
) -> _TemporaryFileWrapper[bytes]:
    """Write stream to a read+write tempfile.
    Gets deleted when garbage collected.
    """
    tmp_file_obj = NamedTemporaryFile(mode="w+b", suffix=suffix, delete=True)
    if initial_bytes:
        tmp_file_obj.write(initial_bytes)
    tmp_file_obj.write(bytes_stream.read())
    tmp_file_obj.seek(0)
    return tmp_file_obj


HTML_SIGNATURES_UC = (
    b"<!DOCTYPE",
    b"<HTML",
    b"<HEAD",
    b"<BODY",
)


# Must be tuple of lower case strings (for str.lower.startswith(<tuple>)),
# and must not include Windows drive letters.
SUPPORTED_URL_SCHEMES = ("http", "https")
DEFAULT_USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_9_3) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/35.0.1916.47 Safari/537.36"


@overload
def _try_to_download_binary_file(
    urlinfo: SplitResult,
) -> tuple[bytes, ReadableBinStream]: ...
@overload
def _try_to_download_binary_file(
    urlinfo: SplitResult,
    ext: str | None,
    suppress_http_errors: bool,
    user_agent: str,
) -> tuple[bytes, ReadableBinStream | None]: ...
@overload
def _try_to_download_binary_file(
    urlinfo: SplitResult,
    ext: str | None,
    suppress_http_errors: bool,
) -> tuple[bytes, ReadableBinStream | None]: ...
def _try_to_download_binary_file(
    urlinfo: SplitResult,
    ext: str | None = None,
    suppress_http_errors: bool = False,
    user_agent: str = DEFAULT_USER_AGENT,
) -> tuple[bytes, ReadableBinStream | None]:
    """Tries to open a parsed url and download a file served from it.
    Warns if Content-Type is html and if bytes look like html
    """

    if ext is not None and ext not in (".zip", ".shz"):
        urlinfo = urlinfo._replace(path=Path(urlinfo.path).with_suffix(ext).as_posix())

    url = urlunsplit(urlinfo)

    req = Request(
        url,
        headers={
            "User-agent": user_agent,
        },
        # Don't enforce method="GET", let urllib pick
        # whichever defaults it thinks are best,
        # to allow possible future
        # support for shapefiles via ftp or on local network addresses.
    )

    try:
        resp = urlopen(req)
    except HTTPError as e:
        msg = f"{e.msg}, {e.code} occurred when trying to open: {url}, reason: {e.reason}. "
        if not suppress_http_errors:
            e.msg = msg  # Add helpful info to the default abrupt 404 message.
            raise e
        elif ext != ".shx":
            # Technically the .shx is required for an ESRI Shapefile,
            # but it's not needed for PyShp.  It only contains indices of shapes.
            warnings.warn(msg, category=UnsuccessfulFileDownload)
        return b"", None

    content_type = resp.headers.get("Content-Type", "")
    if "text/html" in content_type:
        msg = f"Server returned HTML Content-Type: {content_type})"

        # It is preferable not to add special cases for every possible
        # hosting service, but Github is a frequent source of frustration
        # in our own tests, and there has literally been an issue open for
        # over a year to locate a shapefile downloadable from elsewhere
        # that nobody has yet answered.  So if someone requests support
        # for another service hosting a public shapefile, at least that
        # issue can finally be closed (and James can delete his Github
        # test data repo).
        if urlinfo.netloc.lower().endswith("github.com"):
            msg = f'{msg}\nAppend "?raw=true" after the file name to download from Github repos. '
        warnings.warn(msg, category=UnsuccessfulFileDownload)
        return b"", None

    initial_bytes = resp.read(40)
    if initial_bytes.upper().startswith(HTML_SIGNATURES_UC):
        msg = f"Response body appears to be HTML despite Content-Type: '{content_type}'"
        warnings.warn(msg, category=UnsuccessfulFileDownload)

    # All PyShp cares about is that the response has a .read method
    # that returns bytes.  But at the cost of importing http.client
    # we could type this stricter as tuple[bytes, HTTPResponse]:
    # "For HTTP and HTTPS URLs, this function returns a
    # http.client.HTTPResponse object slightly modified."
    return initial_bytes, cast(ReadableBinStream, resp)


def ensure_within_bounds(i: int, num_records: int) -> int:
    """Provides list-like handling of a record index with a clearer
    error message if the index is out of bounds."""
    rmax = num_records - 1
    if abs(i) > rmax:
        raise IndexError(f"Shape or Record index: {i} out of range.  Max index: {rmax}")
    if i < 0:
        i = range(num_records)[i]
    return i


_HasExitStackT = TypeVar("_HasExitStackT", bound="_HasExitStack")


# Use ExitStack to Support not closing opened file objects passed in e.g.(handled by some
# external context manager, or the caller manually calling .close).
#
# This will only ever hold at most one context manager.
# But an ExitStack is the right tool for the job
# when the number of context manager(s) depends on user input.
class _HasExitStack:
    """This mixin / base class lets all 8 Reader and Writer
    instances be used as context managers without
    repeating the typed __exit__ signature, and without
    adding ExitStack's other 'public' methods to their API.
    """

    def __init__(self) -> None:
        self.exit_stack = ExitStack()

    def __enter__(self: _HasExitStackT) -> _HasExitStackT:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        self.exit_stack.close()


FileObjT = TypeVar("FileObjT", bound=ReadSeekableBinStream | ReadWriteSeekableBinStream)


class _FileCtx(Protocol):
    ext: Literal[".shp", ".shx", ".dbf"]

    @property
    def FileObj(
        self,
    ) -> type[ReadSeekableBinStream] | type[ReadWriteSeekableBinStream]: ...
    @property
    def mode(self) -> Literal["rb", "r+b"]: ...
    @property
    def ExceptionClass(self) -> type[ShapefileException]:
        return ShapefileException


@dataclass
class _ReadableFileCtx(_FileCtx):
    ext: Literal[".shp", ".shx", ".dbf"]
    FileObj = ReadSeekableBinStream
    mode: Literal["rb", "r+b"] = "rb"
    ExceptionClass: type[ShapefileException] = ShapefileException


@dataclass
class _ReadWriteableFileCtx(_FileCtx):
    ext: Literal[".shp", ".shx", ".dbf"]
    FileObj = ReadWriteSeekableBinStream
    mode: Literal["rb", "r+b"] = "r+b"
    ExceptionClass: type[ShapefileException] = ShapefileException


def _ensure_file_obj(
    file: str | os.PathLike[Any] | FileObjT,
    exit_stack: ExitStack,
    ctx: _FileCtx,
) -> FileObjT:

    if isinstance(file, (str, os.PathLike)):
        path = Path(file).with_suffix(ctx.ext)

        # Avoid error when opening a non-existent file in "r+b" mode.
        if ctx.mode == "r+b" and not path.exists():
            parent = path.parent
            parent.mkdir(exist_ok=True, parents=True)
            path.touch()

        fp = path.open(ctx.mode)

        # Only push files created here to the exit stack.
        # The user must close their own file objects.
        exit_stack.enter_context(fp)
        return cast(FileObjT, fp)

    # See Minor hack below, to get these instance checks to work.
    if isinstance(file, ctx.FileObj):
        return file

    # Ugly, but perhaps needed to avoid weird Python 3.14
    # specific bug in run_benchmarks.py on Windows
    # if (
    #     (attrs := getattr(FileObj, "__protocol_attrs__", None))
    #     and all(hasattr(file, attr) for attr in attrs)
    # ):
    #     return file

    raise ctx.ExceptionClass(
        f"Unsupported file-like object: {file}.  Must satisfy: {ctx.FileObj}"
    )


# Minor hack.  Relies on Protocols being ABC subclasses.
# They are currently ABCs anyway, so why not use that
# for something useful?
#
# tempfile.NamedTemporaryFile is a dynamic wrapper
# https://github.com/python/cpython/blob/2dd91d2b92a6c74d78cd3385ede328190cd8eaa9/Lib/tempfile.py#L510
# so normal (naive) isinstance checks of tempfile.NamedTemporaryFiles
# against @runtime_checkable Protocols are not possible.
ReadSeekableBinStream.register(_TemporaryFileWrapper)
ReadWriteSeekableBinStream.register(_TemporaryFileWrapper)


def _ensure_readable_file_obj(
    file: str | os.PathLike[Any] | FileObjT,
    exit_stack: ExitStack,
    ctx: _FileCtx,
) -> tuple[FileObjT, int]:

    if ctx.ext is None:
        raise ValueError("_FileCtx object needed")

    file_obj = _ensure_file_obj(file, exit_stack, ctx)
    file_obj.seek(0, 2)  # offset=0, whence = 2 => EOF
    file_size_B = file_obj.tell()

    return file_obj, file_size_B


def _check_file_length(
    declared_file_length_B: int,
    actual_file_size_B: int,
    file: FileObjT,
    ctx: _FileCtx,
    strict: bool = False,
) -> None:
    if declared_file_length_B == actual_file_size_B:
        return

    file_name = getattr(file, "name", ctx.ext)
    if declared_file_length_B > actual_file_size_B:
        msg = (
            f"Declared file size: {declared_file_length_B} in {file_name} header "
            f"larger than actual file size: {actual_file_size_B} (bytes)"
        )
        if strict:
            raise ctx.ExceptionClass(msg)
        warnings.warn(msg, category=PossiblyCorruptFileHeader)

    msg = (
        f"Declared file size in {file_name} header: {declared_file_length_B} "
        f"smaller than actual file size: {actual_file_size_B} "
        "(both in bytes)"
    )
    if strict:
        raise ctx.ExceptionClass(msg)
    warnings.warn(msg, category=PossiblyCorruptFileHeader)


def _is_del_flag_marked(del_flag: bytes) -> bool:
    return del_flag == b"*"


def _is_rec_not_active(del_flag: bytes) -> bool:
    return del_flag != b" "


class DbfReader(_HasExitStack):
    """Reads a dbf file's fields and records."""

    _ctx = _ReadableFileCtx(ext=".dbf", ExceptionClass=dbfFileException)

    def __init__(
        self,
        dbf: str | PathLike[Any] | ReadSeekableBinStream,
        *,
        encoding: str = "utf-8",
        encodingErrors: str = "strict",
        strict: bool = False,
    ):
        super().__init__()
        self.file, self.file_size_B = _ensure_readable_file_obj(
            file=dbf,
            exit_stack=self.exit_stack,
            ctx=self._ctx,
        )

        self.dbf = dbf
        self.encoding = encoding
        self.encodingErrors = encodingErrors
        self.strict = strict

        self.data_fields: list[Field] = []
        self._fieldLookup: dict[str, int] = {}
        # Use a dict[int, bytes] instead of list[bytes] so
        # cache entries can be added in any order.
        self._deletion_flags_cache: dict[int, bytes] = {}
        self._undeleted_records_indices: list[int] = []

        self._dbfHeader()

        self.file.seek(-1, 2)  # one byte before EOF
        self.last_byte = self.file.read(1)

        if self.declared_file_length_B == self.file_size_B:
            if self.last_byte != b"\x1a":
                msg = (
                    "Actual file size matches declared file size (header and records size + 1) "
                    rf"but EOF byte: {self.last_byte!r} is not b'\x1a' "
                )
                if self.strict:
                    raise dbfFileException(msg)
                warnings.warn(msg)
        elif self.declared_file_length_B - 1 == self.file_size_B:
            # Missing EOF byte
            msg = (
                "File length is exactly the declared header and records size, "
                "but misses the EOF byte. "
            )
            if self.last_byte == b"\x1a":
                msg += f"Last byte: {self.last_byte!r} is not b'\x1a' (EOF byte special value) "
            else:
                msg += "Last byte is 0x1a, but that value could also be from the last record's data. "
            msg += "Note: In previous versions of PyShp, Writers did not output a .dbf EOF byte "
            if self.strict:
                raise PossiblyCorruptFileHeader(msg)
            msg += "so no warning will be given.  Set strict=True to raise an Exception for this instead. "
            logger.info(msg)

        else:
            _check_file_length(
                self.declared_file_length_B,
                self.file_size_B,
                self.file,
                self._ctx,
                self.strict,
            )

    @property
    def declared_file_length_B(self) -> int:
        return self._dbfHdrLength + self.numRecords * self._record_length + 1

    def __len__(self) -> int:
        """Returns the number of records in the .dbf file."""
        return self.numRecords

    @property
    def last_updated(self) -> date:
        return date(self._year_since_1900 + 1900, self._month, self._day)

    def _dbfHeader(self) -> None:
        """Reads a dbf header. Xbase-related code borrows heavily from
        ActiveState Python Cookbook Recipe 362715 by Raymond Hettinger
        """

        self.file.seek(0)
        # The struct format str from DbfWriter.write_header is "<BBBBLHH20x"
        self.version, self._year_since_1900, self._month, self._day = cast(
            tuple[int, int, int, int], unpack("<BBBB", self.file.read(4))
        )
        self.numRecords, self._dbfHdrLength, self._record_length = cast(
            tuple[int, int, int], unpack("<LHH20x", self.file.read(28))
        )

        # read fields
        numFields = (self._dbfHdrLength - 33) // 32
        for __ in range(numFields):
            self.data_fields.append(
                Field.from_byte_stream(
                    b_io=self.file,
                    encoding=self.encoding,
                    encodingErrors=self.encodingErrors,
                )
            )

        self.terminator = self.file.read(1)
        if self.terminator != b"\r":
            msg = f"Dbf header lacks expected terminator (likely corrupt?). File: {self.dbf}"
            if self.strict:
                raise dbfFileException(msg)
            warnings.warn(msg, category=PossiblyCorruptFileHeader)

        # store all field positions for easy lookups
        # note: fieldLookup gives the index position of a field inside Reader.fields
        self._fieldLookup = {f.name: i for i, f in enumerate(self.data_fields)}

        # note: recLookup gives the index position of a field inside a _Record list
        fieldnames = [f.name for f in self.data_fields]
        __fieldTuples, recLookup, recStruct = self._record_fields(fieldnames)
        self._fullRecStruct = recStruct
        self._fullRecLookup = recLookup

    def _add_deletion_flag_to_cache(self, del_flag: bytes, i: int) -> None:
        self._deletion_flags_cache[i] = del_flag
        if _is_del_flag_marked(del_flag) or not _is_rec_not_active(del_flag):
            return None
        msg = (
            f"On record index: {i}, deletion flag not marked for deletion (not b'*') "
            f"but also not an ascii space( not b' ').  Got: {del_flag!r}"
        )
        if self.strict:
            raise dbfFileException(msg)
        msg += f". {self.strict=}, treating as not deleted. "
        warnings.warn(msg, category=CorruptDbfRecord)

    def record_deletion_flag(self, i: int) -> bytes:
        if i not in self._deletion_flags_cache:
            self.seek_to_rec(i)
            del_flag = self.file.read(1)
            self._add_deletion_flag_to_cache(del_flag, i)
        return self._deletion_flags_cache[i]

    @functools.cache  # Only read through record headers at most once.
    def _deletion_flags_gen(self) -> Iterator[bytes]:
        for i in range(self.numRecords):
            del_flag = self.record_deletion_flag(i)
            if not self._is_deleted(del_flag):
                # We do this here instead of in either record_deletion_flag
                # or _add_deletion_flag_to_cache above, because:
                # i) we know the index, of the undeleted index &
                # ii) we can avoid both sorting the unordered indices,
                # and ensuring all previous candidates have had their
                # del flags checked
                self._undeleted_records_indices.append(i)
            yield del_flag

    _is_deleted: Callable[[bytes], bool] = staticmethod(_is_del_flag_marked)

    def nth_undeleted_rec_index(self, n: int) -> int | None:
        while n < 0 or n >= len(self._undeleted_records_indices):
            try:
                next(self._deletion_flags_gen())
            except StopIteration:
                break
        if n >= len(self._undeleted_records_indices):
            return None
        return self._undeleted_records_indices[n]

    def cache_all_deletion_flags(self) -> None:
        self.nth_undeleted_rec_index(-1)

    @functools.cache
    def get_num_deleted_records(self) -> int:
        self.cache_all_deletion_flags()
        return self.numRecords - len(self._undeleted_records_indices)

    @property
    def undeleted_records_indices(self) -> Iterator[int]:
        """Those whose own indices are known - so far."""
        return iter(self._undeleted_records_indices)

    @property
    def fields(self) -> list[Field]:
        """To preserve legacy behaviour, prepend data fields with the DeletionFlag."""
        return [Field("DeletionFlag", FieldType.C, 1, 0), *self.data_fields]

    def _record_fmt(self, fields: Container[str] | None = None) -> str:
        """Calculates the struct format string for a .dbf record. Optional 'fields' arg
        specifies which fieldnames to unpack and which to ignore. Note that this
        The DeletionFlag is always included at index 0 (to correctly unpack the dbf record).
        The items in fields may appear in any order.
        """
        structcodes = ["s"]  # Always unpack DeletionFlag
        for fieldinfo in self.data_fields:
            if (
                fieldinfo.size >= 2
            ):  # "1s" or "s", makes no difference to struct fmt strs
                structcodes.append(str(fieldinfo.size))
            structcodes.append(
                "s" if fields is None or fieldinfo.name in fields else "x"
            )

        fmt = "".join(structcodes)
        fmt_size = calcsize(fmt)
        # total size of fields should add up to recordlength from the header
        # so calculate the difference, and concat a field of that many pad bytes.

        num_pad_bytes = self._record_length - fmt_size
        if num_pad_bytes != 0:
            msg = (
                f"The (fixed) record length declared in the file header: {self._record_length} "
                f"did not match the record size: {fmt_size} "
                f"calculated from the struct format string: {fmt}"
            )

            if num_pad_bytes < 0 or self.strict:
                raise dbfFileException(msg)
            else:
                warnings.warn(
                    f"{msg}. Struct fmt string will be padded with '{num_pad_bytes}x' (any such bytes in the record will be ignored). ",
                    category=CorruptDbfRecord,
                )

            fmt = f"{fmt}{num_pad_bytes}x"

        return fmt

    def _record_fields(
        self, fields: Iterable[str] | None = None
    ) -> tuple[list[Field], dict[str, int], Struct]:
        """Returns the necessary info required to unpack a record's fields,
        restricted to a subset of fieldnames 'fields' if specified.
        Returns a list of field info tuples, a name-index lookup dict,
        and a Struct instance for unpacking these fields.
        """
        if fields is not None:
            # restrict info to the specified fields
            # first ignore repeated field names (order doesn't matter)
            unique_fields = set(fields)
            # get the struct
            fmt = self._record_fmt(fields=unique_fields)
            recStruct = Struct(fmt)
            # make sure the given fieldnames exist
            for name in unique_fields:
                if name not in self._fieldLookup:
                    raise ValueError(f'"{name}" is not a valid field name')
            # fetch relevant field info tuples
            fieldTuples = [
                fieldinfo
                for fieldinfo in self.data_fields
                if fieldinfo.name in unique_fields
            ]
            # store the field positions
            recLookup = {f.name: i for i, f in enumerate(fieldTuples)}
        else:
            fieldTuples = self.data_fields
            recStruct = self._fullRecStruct
            recLookup = self._fullRecLookup
        return fieldTuples, recLookup, recStruct

    def _record(
        self,
        fieldTuples: list[Field],
        recLookup: dict[str, int],
        recStruct: Struct,
        oid: int | None = None,
        include_deleted: bool = False,
    ) -> _Record | None:
        """Reads and returns a dbf record row as a list of values. Requires self.file
        to already be pointing to the start of the record (e.g. from a previous call
        to self.file.seek).  Also requires specifying a list of field info Field
        namedtuples 'fieldTuples', a record name-index dict 'recLookup', and a Struct
        instance 'recStruct' for unpacking these fields.

        None is returned for 'deleted' records (those with their deletion flag marked).
        """
        # The only format chars from self._record_fmt, in recStruct from _record_fields,
        # are s and x (ascii encoded str and pad byte) so everything in recordContents is bytes
        # https://docs.python.org/3/library/struct.html#format-characters
        deletion_flag, *recordContents = recStruct.unpack(
            self.file.read(recStruct.size)
        )

        if oid is not None and oid not in self._deletion_flags_cache:
            self._add_deletion_flag_to_cache(deletion_flag, oid)

        if _is_del_flag_marked(deletion_flag) and not include_deleted:
            return None

        # check that values match fields
        if len(fieldTuples) != len(recordContents):
            raise ShapefileException(
                f"Number of record values ({len(recordContents)}) is different from the requested "
                f"number of fields ({len(fieldTuples)})"
            )

        # parse each value
        record = []
        for (__name, typ, __size, decimal), value in zip(fieldTuples, recordContents):
            if typ is FieldType.N or typ is FieldType.F:
                # numeric or float: number stored as a string, right justified, and padded with blanks to the width of the field.
                value, __, __ = value.partition(b"\x00")
                value = value.strip(b"*")  # QGIS NULL is all '*' chars
                if value == b"":
                    value = None
                elif decimal:
                    try:
                        value = float(value)
                    except ValueError:
                        # not parseable as float, set to None
                        value = None
                else:
                    # force to int
                    try:
                        # first try to force directly to int.
                        # forcing a large int to float and back to int
                        # will lose information and result in wrong nr.
                        value = int(value)
                    except ValueError:
                        # forcing directly to int failed, so was probably a float.
                        try:
                            value = int(float(value))
                        except ValueError:
                            # not parseable as int, set to None
                            value = None
            elif typ is FieldType.D:
                # date: 8 bytes - date stored as a string in the format YYYYMMDD.
                if (
                    not value.replace(b"\x00", b"")
                    .replace(b" ", b"")
                    .replace(b"0", b"")
                ):
                    # dbf date field has no official null value
                    # but can check for all hex null-chars, all spaces, or all 0s (QGIS null)
                    value = None
                else:
                    date_str = value.decode("ascii")
                    try:
                        # return as python date object
                        value = datetime.strptime(date_str, "%Y%m%d").date()
                    except (TypeError, ValueError):
                        # if invalid date, just return as unicode string so user can handle it.
                        value = date_str
            elif typ is FieldType.L:
                # logical: 1 byte - initialized to 0x20 (space) otherwise T or F.
                if value == b" ":
                    value = None  # space means missing or not yet set
                else:
                    if value in b"YyTt1":
                        value = True
                    elif value in b"NnFf0":
                        value = False
                    else:
                        value = None  # unknown value is set to missing
            else:
                value = _decode_C_or_M_field(
                    value,
                    encoding=self.encoding,
                    encodingErrors=self.encodingErrors,
                )
            record.append(value)

        return _Record(recLookup, record, oid=oid, deletion_flag=deletion_flag)

    def record(
        self,
        i: int = 0,
        fields: list[str] | None = None,
        ignore_deletion_flag: bool = False,
    ) -> _Record | None:
        """Returns a specific dbf record based on the supplied index i.
        To only read some of the fields, specify the 'fields' arg as a
        list of one or more fieldnames.

        Returns None if record's deletion flag is marked (unless
        ignore_deletion_flag=True).
        """
        i = ensure_within_bounds(i, self.numRecords)
        self.seek_to_rec(index=i)
        fieldTuples, recLookup, recStruct = self._record_fields(fields)
        return self._record(
            oid=i,
            fieldTuples=fieldTuples,
            recLookup=recLookup,
            recStruct=recStruct,
            include_deleted=ignore_deletion_flag,
        )

    def undeleted_record(
        self,
        n: int,
    ) -> _Record | None:
        """Returns either the undeleted dbf record of index n (as
        determined by self._is_deleted) or None if there are
        fewer than n+1 undeleted records.
        """
        i = self.nth_undeleted_rec_index(n)
        if i is None:
            # n too big; fewer than n+1 undeleted records.
            return None
        rec = self.record(i, ignore_deletion_flag=True)
        del_flag = None if rec is None else rec.deletion_flag
        if del_flag is None or self._is_deleted(del_flag):
            msg = (
                f"{n}th 'undeleted' record at index {i} has deletion flag: {del_flag!r}, "
                f"current predicate: {self._is_deleted}. "
                "Has self._undeleted_records_indices been mutated? "
            )
            if del_flag != b"*":
                msg += "Was self._is_deleted changed? "
            if i in self._deletion_flags_cache:
                msg += f"Cached deletion flag for rec {i}: {self._deletion_flags_cache[i]!r} "
            else:
                msg += f"No cached deletion flag found for rec {i} "
            if self.strict:
                raise dbfFileException(msg)
            warnings.warn(msg)
        return rec

    def records(
        self,
        fields: list[str] | None = None,
        start: int = 0,
        stop: int | None = None,
        deleted_as_None: bool = False,
        include_deleted: bool = False,
    ) -> list[_Record | None]:
        """Returns a list of records in a dbf file.
        To only read some of the fields, specify the 'fields' arg as a
        list of one or more fieldnames.
        By default returns all records.  Otherwise, specify start
        (default: 0) or stop (default: number_of_records)
        to only yield record numbers i, where
        start <= i < stop, (or
        start <= i < number_of_records + stop
        if stop < 0).

        Excludes 'deleted' records (those whose deletion flag is marked).
        Set deleted_as_None=True to insert None for these, to preserve
        the indexing, as for DbfReader.record, or set include_deleted=True
        to read them just like any other record (the del flag value is
        visible on .deletion_flag).
        If include_deleted=True, deleted_as_None has no effect.
        """
        return list(
            self.iterRecords(
                fields=fields,
                start=start,
                stop=stop,
                deleted_as_None=deleted_as_None,
                include_deleted=include_deleted,
            )
        )

    def iterRecords(
        self,
        fields: list[str] | None = None,
        start: int = 0,
        stop: int | None = None,
        deleted_as_None: bool = False,
        include_deleted: bool = False,
    ) -> Iterator[_Record | None]:
        """Returns a generator of records in a dbf file.
        Useful for large shapefiles or dbf files.
        To only read some of the fields, specify the 'fields' arg as a
        list of one or more fieldnames.
        By default yields all records.  Otherwise, specify start
        (default: 0) or stop (default: number_of_records)
        to only yield record numbers i, where
        start <= i < stop, (or
        start <= i < number_of_records + stop
        if stop < 0).

        Excludes 'deleted' records (those whose deletion flag is marked).
        Set deleted_as_None=True to insert None for these, to preserve
        the indexing, as for DbfReader.record, or set include_deleted=True
        to read them just like any other record (the del flag value is
        visible on .deletion_flag).
        If include_deleted=True, deleted_as_None has no effect.
        """
        if not isinstance(self.numRecords, int):
            raise ShapefileException(
                "Error when reading number of Records in dbf file header"
            )

        # Exit early if there are no records
        if self.numRecords == 0:
            return

        start = ensure_within_bounds(start, self.numRecords)
        if stop is None:
            stop = self.numRecords
        elif abs(stop) > self.numRecords:
            raise IndexError(
                f"abs(stop): {abs(stop)} exceeds number of records: {self.numRecords}."
            )
        elif stop < 0:
            stop += self.numRecords
        self.seek_to_rec(index=start)
        fieldTuples, recLookup, recStruct = self._record_fields(fields)
        for i in range(start, stop):
            # This will read the wrong data if self.file.seek(elsewhere)
            # is called before the returned iterator is consumed,
            # e.g. if self.record is called in the middle of iteration.
            r = self._record(
                oid=i,
                fieldTuples=fieldTuples,
                recLookup=recLookup,
                recStruct=recStruct,
                include_deleted=include_deleted,
            )
            if r is not None or deleted_as_None:
                yield r

    def seek_to_rec(self, index: int) -> None:
        recSize = self._record_length
        self.file.seek(self._dbfHdrLength + (index * recSize))


def _read_shp_shx_header(
    file: ReadSeekableBinStream,
) -> tuple[int, int, BBox, ZBox, MBox]:
    """Reads the header information from a .shp file."""
    # Byte 24: File length (in 16-bit words (pairs of bytes)) (Esri spec, p4, Table 1)
    file.seek(24)
    declared_file_size_B = unpack(">i", file.read(4))[0] * 2
    # Shape type
    file.seek(32)
    shapeType = unpack("<i", file.read(4))[0]
    # The shapefile's bounding box (lower left, upper right)
    bbox = BBox(*unpack("<4d", file.read(32)))
    # Elevation
    zbox = ZBox(*unpack("<2d", file.read(16)))
    # Measure
    # Measure values less than -1e38 are nodata values according to the spec
    mbox = MBox(
        *(
            float(m_bound) if m_bound >= ISDATA_LOWER_BOUND else None
            for m_bound in unpack("<2d", file.read(16))
        )
    )
    return declared_file_size_B, shapeType, bbox, zbox, mbox


def _check_overlap(
    offset: int,
    next_available_offset: int,
    index: int,
    suppress_exception: bool = False,
    ExceptionClass: type[Exception] = CorruptShxShapeRecord,
    WarningClass: type[Warning] = CorruptShxRecord,
) -> None:
    if offset >= next_available_offset:
        return
    msg = (
        f"In .shp shape-record header or .shx record index {index}, "
        f"the offset: {offset} starts too early (i.e. in the middle "
        f" of the previous record before byte {next_available_offset}) "
    )
    if not suppress_exception:
        raise ExceptionClass(msg)
    warnings.warn(msg, category=WarningClass)


def _is_lazy_deletion_possible(
    offset: int,
    next_available_offset: int,
    index: int,
    suppress_warning: bool = False,
) -> bool:
    if offset <= next_available_offset:
        return False
    if not suppress_warning:
        warnings.warn(
            (
                f"Shape(s) before shape at index: {index} possibly skipped. "
                f"Bytes {next_available_offset} to {offset} in the .shp file "
                "will be skipped. "
            ),
            category=LazyDeletion,
        )
    return True


class ShxReader(_HasExitStack):
    """Reads an shx file (a file of file positions
    of shapes in a .shp file).
    """

    _ctx = _ReadableFileCtx(ext=".shx")

    def __init__(
        self,
        shx: str | PathLike[Any] | ReadSeekableBinStream,
        *,
        strict: bool = False,
        suppress_shape_record_overlap_exception: bool = False,
        suppress_lazy_deletion_warning: bool = True,
    ):
        super().__init__()
        self.file, self.file_size_B = _ensure_readable_file_obj(
            file=shx,
            exit_stack=self.exit_stack,
            ctx=self._ctx,
        )
        self.strict = strict
        self.numShapes: int
        self._shape_lengths_B: list[int]
        self._offsets: list[int]
        self._lazy_deletion_gaps: dict[int, tuple[int, int]]
        self._shxHeader()
        self._shxRecords_16bw: array.array[int] | None = None
        self._suppress_shape_record_overlap_exception = (
            suppress_shape_record_overlap_exception
        )
        self._suppress_lazy_deletion_warning = suppress_lazy_deletion_warning

    def _shxHeader(self) -> None:

        self.shx_file_size_B, self.shapeType, self.bbox, self.zbox, self.mbox = (
            _read_shp_shx_header(self.file)
        )
        _check_file_length(
            self.shx_file_size_B, self.file_size_B, self.file, self._ctx, self.strict
        )
        shx_records_length_B = self.shx_file_size_B - 100
        self.numShapes = shx_records_length_B // 8

    @functools.cache
    def _read_shxRecords(self) -> None:
        """Reads the shape offset positions from a .shx file"""
        # Jump to the first record.
        self.file.seek(100)
        self._shxRecords_16bw = array.array("i", self.file.read(2 * self.numShapes * 4))
        if sys.byteorder != "big":
            self._shxRecords_16bw.byteswap()

        self._shape_lengths_B = []
        self._offsets = []
        self._lazy_deletion_gaps = {}
        next_available_offset = 100  # Initialise to header
        # Convert from 16b Words to Bytes (8b).
        it_B = (2 * x for x in self._shxRecords_16bw)
        for i, (offset, shape_length_B) in enumerate(zip(it_B, it_B)):
            _check_overlap(
                offset,
                next_available_offset,
                i,
                self._suppress_shape_record_overlap_exception,
            )
            if _is_lazy_deletion_possible(
                offset, next_available_offset, i, self._suppress_lazy_deletion_warning
            ):
                self._lazy_deletion_gaps[i] = (next_available_offset, offset)

            next_available_offset = offset + shape_length_B + 8
            self._offsets.append(offset)
            self._shape_lengths_B.append(shape_length_B)

    # Only read .shx file body lazily
    @functools.cached_property
    def offsets(self) -> list[int]:
        self._read_shxRecords()
        return self._offsets

    @functools.cached_property
    def shape_lengths_B(self) -> list[int]:
        self._read_shxRecords()
        return self._shape_lengths_B


class ShapeHeaderInfo(NamedTuple):
    """The data from a .shp Shape-record's header,
    including the record number. Both the
    shape content length, and offset the header
    was read in the file at, are in Bytes.
    """

    offset: int
    length_B: int
    record_number: int

    @functools.cache
    def _next_offset(self) -> int:
        return self.offset + 8 + self.length_B


_ShpReaderT = TypeVar("_ShpReaderT", bound="ShpReader")


class ShpReader(_HasExitStack):
    """Reads a .shp file."""

    _ctx = _ReadableFileCtx(ext=".shp")

    @classmethod
    def try_to_get(
        cls: type[_ShpReaderT],
        shp: str | PathLike[Any] | ReadSeekableBinStream,
        strict: bool = False,
    ) -> _ShpReaderT | None:
        try:
            return cls(shp=shp, strict=strict)
        except (AttributeError, io.UnsupportedOperation, StructError):
            return None

    def __init__(
        self,
        shp: str | PathLike[Any] | ReadSeekableBinStream,
        *,
        strict: bool = False,
    ):
        super().__init__()
        self.file, self.file_size_B = _ensure_readable_file_obj(
            file=shp,
            exit_stack=self.exit_stack,
            ctx=self._ctx,
        )
        self.strict = strict
        self.shapeType: int | None = None
        self._last_index_at_EOF: int | None = None
        self._last_offset_at_EOF: int | None = None
        self._last_file_size_at_EOF_B: int | None = None
        self._cache_fully_populated: bool = False
        self._lazy_deletion_gaps: dict[int, tuple[int, int]]
        self._shpHeader()
        self.headers_cache: dict[int, ShapeHeaderInfo] = {}

    @property
    def shapeTypeName(self) -> str | None:
        if self.shapeType is None:
            return None
        return SHAPETYPE_LOOKUP[self.shapeType]

    def _shpHeader(self) -> None:
        self.shp_file_size_B, self.shapeType, self.bbox, self.zbox, self.mbox = (
            _read_shp_shx_header(self.file)
        )
        _check_file_length(self.shp_file_size_B, self.file_size_B, self.file, self._ctx)

    def update_file_size(self, val: int | None = None) -> None:
        """Call this after appending to or truncating the underlying file."""
        if val is None:
            self.file.seek(0, 2)
            val = self.file.tell()
        self.file_size_B = val

    def update_shape_type(self, code: int | None) -> None:
        if (
            self.shapeType in (None, NULL)
            and code not in (None, NULL)
            and code in SHAPETYPE_LOOKUP
        ):
            self.shapeType = code

    def flag_cache_as_incomplete(self) -> None:
        self._cache_fully_populated = False

    def pop_header_from_cache(self, index: int) -> ShapeHeaderInfo:
        """To support using the same ShpReader on a file object
        something else (e.g. an owning ShpWriter) modifies.
        """
        self.flag_cache_as_incomplete()
        return self.headers_cache.pop(index)

    def _headers_cache_missing_indices(self) -> Iterator[int]:
        # This check allows taking advantage of multiple overlapping
        # iterators (it does not require a single one to be consumed from
        # i=0 to EOF).  But it assumes all the indices given to
        # self._get_and_cache_shape_header (used as cache keys) were
        # correct.
        for i in range(len(self.headers_cache)):
            if i not in self.headers_cache:
                self.flag_cache_as_incomplete()
                yield i

    def _headers_cache_has_no_missing_indices(self) -> bool:
        return next(self._headers_cache_missing_indices(), None) is None

    def _check_cached_shape_headers_are_valid(self) -> None:
        N = len(self.headers_cache)
        prev = -1
        next_available_offset = 100
        self._lazy_deletion_gaps = {}
        # Ensure headers considered in increasing order by index (without a sort).
        for i in range(N):
            header = self.headers_cache.get(i)
            if header is None:
                continue
            _check_overlap(
                header.offset,
                next_available_offset,
                i,
                False,
                CorruptShpShapeRecord,
                CorruptShpRecord,
            )
            # Don't count a skipped/unread shape-record header as lazy deletion
            if i - prev == 1 and _is_lazy_deletion_possible(
                header.offset,
                next_available_offset,
                i,
                False,
            ):
                self._lazy_deletion_gaps[i] = (next_available_offset, header.offset)

            prev, next_available_offset = i, header._next_offset()

    def _unpack_shape_header(
        self,
        header: bytes,
        offset: int,
        shape_len_B_from_shx: int | None = None,
    ) -> ShapeHeaderInfo:
        recNum, recLength_16bw = unpack(">2i", header)
        if recLength_16bw <= 1:
            raise CorruptShpShapeRecord(
                f"At offset: {offset}B in .shp file got claimed record num: {recNum}"
                f" and shape record length: {recLength_16bw} (16 bit words) "
                "(a minimum of 2 16bw (4B) are required for a Null Shape)"
            )
        shp_length_B = 2 * recLength_16bw

        if shape_len_B_from_shx not in (None, shp_length_B):
            msg = (
                f"Specified {shape_len_B_from_shx=} (from .shx file?) did not match "
                f"content length {shp_length_B} from .shp shape-record header"
            )
            if self.strict:
                raise ValueError(msg)
            warnings.warn(msg)

        header_info = ShapeHeaderInfo(offset, shp_length_B, recNum)

        # TODO: Handle self.file_size_B being old, and out of date.
        # E.g. when ShpReader was created by a ShpWriter, that has now
        # written extra shape records to the file, that the ShpReader
        # doesn't know about yet.
        if header_info._next_offset() > self.file_size_B:
            msg = (
                f"At offset: {offset} in .shp file, got claimed record num: {recNum} "
                f"and shape record length: {recLength_16bw} (16 bit words) "
                f"that ends past the end of the .shp file ({self.file_size_B} bytes). "
            )
            if self.strict:
                raise CorruptShpShapeRecord(msg)
            warnings.warn(msg, category=CorruptShpRecord)

        return header_info

    def _get_and_cache_shape_header(
        self, index: int, offset: int
    ) -> ShapeHeaderInfo | None:
        if index not in self.headers_cache:
            self.file.seek(offset)
            header_bytes = self.file.read(8)
            if len(header_bytes) == 8:
                self.headers_cache[index] = self._unpack_shape_header(
                    header_bytes, offset
                )
            else:  # Past EOF
                self._handle_eof_when_reading_header(index, offset)
                return None
            #
        return self.headers_cache[index]

    def _handle_eof_when_reading_header(
        self, index: int, offset: int, last_bytes: bytes = b""
    ) -> None:
        self._last_index_at_EOF = index
        self._last_offset_at_EOF = offset

        # Don't assume the header has been re-read and re-checked
        self.file.seek(0, 2)
        file_size_B = self.file.tell()
        self._last_file_size_at_EOF_B = file_size_B

        if offset == file_size_B and len(last_bytes) == 0:
            if (
                len(self.headers_cache) == index
                and self._headers_cache_has_no_missing_indices()
            ):
                self._cache_fully_populated = True
            return

        msg = (
            f"Offset when EOF hit (from attempted 8B read, of {last_bytes!r}): "
            f"{offset} != file size: {file_size_B}.  "
            " Was something else modifying the file at the same time? "
            "Was there an issue or error elsewhere, causing something "
            "else to fail in the middle of appending a shape record to "
            "the file.  Is there enough free disk space?"
        )
        if self.strict:
            raise CorruptShpShapeRecord(msg)
        warnings.warn(msg, category=CorruptShpRecord)

    def _highest_earlier_cached_index_and_offset(
        self, index: int = 0
    ) -> tuple[int, int]:
        """Searches cached shape-record-headers, both from earlier
        iterations through _headers_gen and from earlier calls
        to self.shape with offsets given (e.g. from a .shx file).
        """
        # As range(-N) and range(0) yield no items,
        # (0, 100) is returned if index <= 0
        for i in reversed(range(index + 1)):
            if i in self.headers_cache:
                return i, self.headers_cache[i]._next_offset()
        return 0, 100

    def _headers_gen(self, yield_from: int = 0) -> Iterator[ShapeHeaderInfo]:

        i, offset = self._highest_earlier_cached_index_and_offset(yield_from)
        header_info: ShapeHeaderInfo | None

        # Support the possibility that since the file was first loaded, its
        # size changed, e.g. if a ShpWriter appended a new shape to it.
        while (
            header_info := self._get_and_cache_shape_header(index=i, offset=offset)
        ) is not None:
            if yield_from >= 0 and i >= yield_from:
                yield header_info
            offset = header_info._next_offset()
            i += 1

    @property
    def numShapes(self) -> int | None:
        if not self._cache_fully_populated:
            return None
        N = len(self.headers_cache)
        # Since we were previously last sure we've read
        # all the shape record headers (by hitting EOF):
        #
        # If N > self._last_index_at_EOF, more new shape recs
        # have been appended to the file, (and fewer entries may
        # have been expired from the cache) but not all of the new
        # ones have been read yet.
        #
        # If N < self._last_index_at_EOF more new shape recs have
        # been expired from the cache, than new ones have been appended
        # to the file, and we haven't re-read all the remaining
        # shape-headers to EOF yet, so can't yet know for sure
        # exactly how many of them there are.
        if N != self._last_index_at_EOF:
            return None
        # If N == self._last_index_at_EOF, an equal number of new shape recs
        # have been written to the file and read into the cache, as the number
        # of shape record headers that've been expired from it, so
        # self.numShapes is technically unchanged, but lets check the file
        # size too.

        if not self._headers_cache_has_no_missing_indices():
            return None

        self.update_file_size()
        if self.file_size_B != self._last_file_size_at_EOF_B:
            # Even though the cache is the same size as our previous known value
            # for self.numShapes, since then the file size has changed and we
            # haven't reread the headers to EOF, so we can no longer be sure
            # N is still correct.
            return None
        # Henceforth there still remain edge cases, such as when a large record has
        # been deleted (and the deleter expired it from this ShpReader's cache)
        # and that freed up space has been overwritten by more than one smaller
        # record, needing exactly the same space, but only one of these smaller
        # records has been read in to the cache so far - we haven't actually
        # hit EOF again, and the old _last_index_at_EOF and _last_offset_at_EOF
        # are coincidentally correct.
        # Therefore Writers owning this Reader instance and mutating the
        # underlying file must call self.flag_cache_as_incomplete (and
        # self.update_file_size to avoid other errors).

        return N

    def shape_header(self, index: int) -> ShapeHeaderInfo | None:
        """Finds the shape header from its index only.
        If the shape record's offset is known too,
        _get_and_cache_shape_header is much faster.
        """
        headers_it = self._headers_gen(index)
        header = next(headers_it, None)
        if index >= 0:
            return header

        # Negative index.
        if self.numShapes in (None, 0):
            return None
        if index < 0:
            index += len(self.headers_cache)
        return self.headers_cache.get(index, None)

    def cache_all_headers(self) -> None:
        self.shape_header(-1)

    @functools.cached_property
    def offsets(self) -> list[int]:
        self.cache_all_headers()
        return [header.offset for header in self.headers_cache.values()]

    def shape(
        self,
        index: int,
        offset: int | None = None,
        shape_len_B: int | None = None,
        bbox: list[float] | tuple[float, float, float, float] | BBox | None = None,
        record_number: int | None = None,
    ) -> Shape | None:
        """Finds the shape at a given offset, of a given content length
        (or otherwise at the given index via the previous shapes' headers).
        Returns the shape, of None if it is outside the specified bbox.
        If a corresponding .shx file is available, it
        is faster to provide offset and shape_len_B from it, e.g. via the main
        Shapefile Reader class.  Otherwise offsets (and record numbers
        and shape lengths) will be read on the fly as needed, and
        cached in memory.
        """
        if offset is None or shape_len_B is None:
            header_info = self.shape_header(index)
            if header_info is None:
                return None
            offset, shape_len_B, record_number = header_info

        if self.strict:
            self.file.seek(offset)
            # offset and shape_len_B from .shx file but .shp shape reader not yet read
            header_info = self._unpack_shape_header(
                self.file.read(8), offset, shape_len_B
            )

            if record_number is None:
                record_number = header_info.record_number
        else:
            self.file.seek(offset + 8)

        shape = self._shape(
            shape_len_B=shape_len_B,
            oid=index,
            bbox=None if bbox is None else BBox(*bbox),
            record_number=record_number,
        )
        return shape

    def _shape(
        self,
        shape_len_B: int,  # Excluding the 8 byte header
        oid: int | None = None,
        bbox: BBox | None = None,
        record_number: int | None = None,
    ) -> Shape | None:
        """Returns geometry for a single shape (or None if
        it is outside the specified bbox).

        Requires the size in B of the shape, and the .shp
        file to have already been .seeked to the start of
        the shape data (immediately after the shape's header).
        """

        # Read entire shape-record into memory (inc header)
        # to avoid having to call seek on the file afterwards
        b_io = io.BytesIO(self.file.read(shape_len_B))

        try:
            shapeType = unpack("<i", b_io.read(4))[0]
        except StructError as e:
            raise e

        if shapeType not in (NULL, self.shapeType):
            raise CorruptShpShapeRecord(
                f"Shape type code in .shp file header: {self.shapeType} does not match "
                f"the non-null shape type code in the shape record: {shapeType} (oid: {oid!r})"
            )

        ShapeClass = SHAPE_CLASS_FROM_SHAPETYPE[shapeType]
        shape = ShapeClass.from_byte_stream(
            shapeType=shapeType,
            b_io=b_io,
            next_shape_pos=shape_len_B,
            oid=oid,
            bbox=bbox,
            record_number=record_number,
        )

        return shape

    def shapes(
        self,
        shape_lengths_B: list[int] | None = None,
        bbox: list[float] | tuple[float, float, float, float] | BBox | None = None,
    ) -> Shapes:
        """Returns all shapes in file.
        To only read shapes within a given spatial region, specify the 'bbox'
        arg as a list or tuple of xmin,ymin,xmax,ymax.
        """
        return Shapes(
            self.iterShapes(
                shape_lengths_B=shape_lengths_B,
                bbox=bbox,
            )
        )

    def iterShapes(
        self,
        shape_lengths_B: list[int] | None = None,
        bbox: list[float] | tuple[float, float, float, float] | BBox | None = None,
        outside_bbox_as_None: bool = False,
    ) -> Iterator[Shape | None]:
        """Returns a generator of shapes in a shapefile (or None for shapes
        outside a specified bbox). Useful for handling large shapefiles.
        bbox should be a tuple or list containing xmin,ymin,xmax,ymax.
        """

        bbox = BBox(*bbox) if bbox is not None else None

        if shape_lengths_B is not None:
            offset = 100
            # Iterate exactly the number of shapes as shape
            # lengths were provided for, e.g. from shx header
            for i, shape_len_B in enumerate(shape_lengths_B):
                if self.strict:
                    cached = i in self.headers_cache
                    header_info = self._get_and_cache_shape_header(i, offset)
                    if header_info is None:  # EOF
                        break
                    record_number = header_info.record_number
                    if cached:
                        self.file.seek(offset + 8)
                else:
                    self.file.seek(offset + 8)
                    record_number = None
                shape = self._shape(
                    shape_len_B=shape_len_B,
                    oid=i,
                    bbox=bbox,
                    record_number=record_number,
                )
                if shape is not None or outside_bbox_as_None:
                    yield shape
                offset += (
                    shape_len_B + 8
                )  # TODO:  Use .shx offsets instead, to double check sorted, and for lazy deletion?

            # MAYBE: check if more left of file (treat as for lazy deletion) or exit early?
            return

        num_shapes_found = 0  # Even if outside bbox

        # No shx file, unknown number of shapes
        # Instead iterate until reach end of file
        # Calculate the offset indices during iteration
        for i, (offset, shape_len_B, recNum) in enumerate(self._headers_gen()):
            self.file.seek(
                offset + 8
            )  # On first iteration through _headers_gen, file is already here
            shape = self._shape(
                shape_len_B=shape_len_B, oid=i, bbox=bbox, record_number=recNum
            )
            num_shapes_found += 1
            if shape is not None or outside_bbox_as_None:
                yield shape

        if num_shapes_found < len(self.headers_cache):
            warnings.warn(
                f"Total shapes found: {num_shapes_found} was less than {len(self.headers_cache)=}. "
                "Calling iterShapes again may error - "
                "consider creating a new ShpReader instance. "
                "Was an extra item added into self.headers_cache?"
            )
        if num_shapes_found > len(self.headers_cache):
            warnings.warn(
                (
                    f"Total shapes found: {num_shapes_found} was more than {len(self.headers_cache)=}. "
                    "Calling iterShapes again may skip a shape - "
                    "consider creating a new ShpReader instance. "
                    "Was an item removed from self.headers_cache?"
                ),
                category=PossibleDataLoss,
            )


# Could be an enum, but an isinstance check is still needed.
class _NoShpSentinel:
    """An instance is the default value for shp to preserve the
    old behaviour (from when all keyword args were gathered
    in the **kwargs dict) in case someone explicitly
    called Reader(shp=None) to load self.shx.
    """


class Reader(_HasExitStack):
    """Reads the three files of a shapefile as a unit or
    separately.  If one of the three files (.shp, .shx,
    .dbf) is missing no exception is thrown until you try
    to call a method that depends on that particular file.
    The .shx index file is used if available for efficiency
    but is not required to read the geometry from the .shp
    file. If present, the "shapefile_path" argument in the
    constructor must be a string, path or otherwise satisfy
    os.PathLike.  It is the name of the file you want to open,
    and can be the path to a shapefile on a local filesystem,
    inside a zipfile, or a url.

    You can instantiate a Reader without specifying a shapefile
    and then specify one later with the load() method.

    Only the shapefile headers are read upon loading. Content
    within each file is only accessed when required and as
    efficiently as possible. Shapefiles are usually not large
    but they can be.
    """

    FileProto = ReadSeekableBinStream
    new_file_obj_mode = "rb"
    ext = ".shp"
    ExceptionClass = ShapefileException

    def __init__(
        self,
        shapefile_path: str | PathLike[Any] = "",
        /,
        *,
        encoding: str | None = None,
        encodingErrors: str = "strict",
        shp: _NoShpSentinel | BinaryFileT | None = _NoShpSentinel(),
        shx: BinaryFileT | None = None,
        dbf: BinaryFileT | None = None,
        cpg: BinaryFileT | None = None,
        strict: bool = False,
        # Keep kwargs even though unused, to preserve PyShp 2.4 API
        **kwargs: Any,
    ):
        super().__init__()
        # Store encoding info to use if lazy loading DbfReader later.
        self._user_specified_encoding = encoding
        self.encodingErrors = encodingErrors
        self._shp = None
        self._shx = None
        self._dbf = None
        self._cpg = None
        self.strict = strict
        self.shapeName = "Not specified"
        self.path: str | os.PathLike[Any] | None = None
        # See if a shapefile name was passed as the first argument
        if shapefile_path:
            if not isinstance(shapefile_path, (str, os.PathLike)):
                raise TypeError(
                    f"Unsupported shapefile path argument type: {type(shapefile_path)}. "
                    "The first arg of Reader must be a str or pathlib.Path"
                    " (or satisfy os.PathLike). "
                )
            discarded_kwargs = {}
            if shp is not None and not isinstance(shp, _NoShpSentinel):
                discarded_kwargs["shp"] = shp
            if shx is not None:
                discarded_kwargs["shx"] = shx
            if dbf is not None:
                discarded_kwargs["dbf"] = dbf
            if cpg is not None:
                discarded_kwargs["cpg"] = cpg
            if discarded_kwargs:
                raise TypeError(
                    "Please be specific about the shapefile you want to load. "
                    f"Got: {shapefile_path}, plus the following unusable "
                    " kwargs: {discarded_kwargs} which previous versions of PyShp ignored. \n"
                    "Only either: i) exactly one positional arg \n"
                    "         or: ii) one or both of shp and dbf, optionally plus shx and cpg kwargs\n"
                    "is currently supported.  All other kwargs may be set (or not). "
                )
            self.path = shapefile_path

            if isinstance(self.path, str):
                # Try to parse to a supported URL first, as
                # because pathlib.Path parses URLs like relative file paths
                # (Path.resolve even returns an absolute one from one, which
                # could even exist on a Posix file system if the user has a dir
                # called "https:").
                url_info = urlsplit(self.path)
                if (
                    url_info.netloc
                    and url_info.scheme
                    and (
                        not IS_WINDOWS or not Path(f"{url_info.scheme}:").is_dir()
                    )  # scheme != drive letter
                    and url_info.scheme.lower().startswith(SUPPORTED_URL_SCHEMES)
                ):
                    # i) ".zip" in the domain name no longer implies it's a url
                    # to a .zip file (e.g. www.zipfiles.com/unzipped_shapefile.shp).
                    # ii) Paths to specific shapefiles within zip files from URLs not supported.
                    ext = Path(url_info.path).suffix.lower()
                    if ext in (".zip", ".shz"):
                        zipfileobj = self._download_binary_file_from_url(
                            url_info,
                            cast(Literal[".zip", ".shz"], ext),
                            add_to_exit_stack=False,
                            suppress_http_errors=False,
                        )
                        if zipfileobj is None:
                            raise ShapefileException("Error downloading: {self.path}")
                        self._load_from_zipfileobj(zipfileobj)
                    else:
                        self._load_from_url(url_info)
                        # Raises ShapefileException if not self._shp or self._dbf
                    return

            path = Path(self.path).resolve()
            paths = [path]
            paths.extend(path.parents)
            # Checking path.anchor != "" (e.g. "/" or r"c:\") because Path("https://...").parents[-1] == Path(".")
            # Only test paths[-1].is_dir() because later path dirs could be inside a zip file.
            if path.anchor and paths[-1].is_dir():
                zippath = next(
                    (
                        p
                        for p in reversed(paths)
                        if p.suffix.lower() in (".zip", ".shz") and p.is_file()
                    ),
                    None,
                )
                if zippath is not None:
                    self._load_from_local_zip_file(path, zippath)
                    # Raises ShapefileException if not self._shp or self._dbf
                    return

            self.load(path)
            # Raises ShapefileException if not self._shp or self._dbf
            #
            return

        if not isinstance(shp, _NoShpSentinel):
            self._shp = self._seek_0_on_file_obj_wrap_or_open_from_name(".shp", shp)
            self._shx = self._seek_0_on_file_obj_wrap_or_open_from_name(".shx", shx)

        self._cpg = self._seek_0_on_file_obj_wrap_or_open_from_name(".cpg", cpg)
        self._dbf = self._seek_0_on_file_obj_wrap_or_open_from_name(".dbf", dbf)

        # Load the files
        if self._shp:
            self._get_shp_reader()
        if self._dbf:
            # Sets self.encoding
            self._get_dbf_reader()
        if self._shx:
            self._get_shx_reader()

    @functools.cache
    def _get_shp_reader(self) -> ShpReader:
        if self._shp is None:
            raise ShapefileException(
                "ShpReader requires a .shp file or file-like object."
            )
        shp_reader = ShpReader(
            shp=self._shp,
            strict=self.strict,
        )
        return shp_reader

    @functools.cache
    def _get_shx_reader(self) -> ShxReader:
        if self._shx is None:
            raise ShapefileException(
                "ShxReader requires a .shx file or file-like object."
            )
        shx_reader = ShxReader(
            shx=self._shx,
            suppress_shape_record_overlap_exception=False,
            suppress_lazy_deletion_warning=not self.strict,
        )
        return shx_reader

    @functools.cache
    def _get_dbf_reader(self) -> DbfReader:
        if self._dbf is None:
            raise ShapefileException(
                "DbfReader requires a .dbf file or file-like object."
            )
        self._set_encoding()
        return DbfReader(
            dbf=self._dbf,
            encoding=self.encoding,
            encodingErrors=self.encodingErrors,
            strict=self.strict,
        )

    @functools.cache
    def _set_encoding(self) -> None:
        if self._cpg is None:
            encoding_from_cpg = ""
        else:
            encoding_from_cpg = (
                self._cpg.read().decode().lower().replace("-", "_").strip()
            )
            if not encoding_from_cpg:
                warnings.warn("Empty .cpg file (no encoding found). ")

        if self._user_specified_encoding is None:
            encoding = encoding_from_cpg
        else:
            encoding = self._user_specified_encoding.lower().replace("-", "_").strip()

            if encoding_from_cpg and encoding != encoding_from_cpg:
                warnings.warn(
                    f"Specified encoding: {encoding} "
                    "different to encoding read from "
                    f".cpg file: {encoding_from_cpg}",
                )
        self.encoding = encoding or "utf-8"

    @property
    def shp_reader(self) -> ShpReader:
        return self._get_shp_reader()

    @property
    def shx_reader(self) -> ShxReader:
        return self._get_shx_reader()

    @property
    def dbf_reader(self) -> DbfReader:
        return self._get_dbf_reader()

    # Simple references to the 3 constituent file objects for backwards compatibility.
    @property
    def shp(self) -> ReadSeekableBinStream:
        return self.shp_reader.file

    @property
    def shx(self) -> ReadSeekableBinStream:
        return self.shx_reader.file

    @property
    def dbf(self) -> ReadSeekableBinStream:
        return self.dbf_reader.file

    @property
    def shapeTypeName(self) -> str | None:
        return self.shp_reader.shapeTypeName

    @property
    def shapeType(self) -> int | None:
        # TODO:  Add audit/validation method to check this against self.shx_reader's
        return self.shp_reader.shapeType

    @property
    def bbox(self) -> BBox:
        return self.shp_reader.bbox

    @property
    def mbox(self) -> MBox:
        return self.shp_reader.mbox

    @property
    def zbox(self) -> ZBox:
        return self.shp_reader.zbox

    @property
    def numRecords(self) -> int | None:
        if self._dbf is None:
            return None
        return self.dbf_reader.numRecords

    @property
    def fields(self) -> list[Field]:
        """Includes DeletionFlag to preserve legacy behaviour."""
        return self.dbf_reader.fields

    @property
    def data_fields(self) -> list[Field]:
        return self.dbf_reader.data_fields

    @property
    def numShapes(self) -> int:
        if self._shx:
            # Use checked value from .shx header without reading the whole file.
            return self.shx_reader.numShapes
        if not self._shp or self.shp_reader.numShapes is None:
            return 0
        return self.shp_reader.numShapes

    def record(self, i: int = 0, fields: list[str] | None = None) -> _Record | None:
        return self.dbf_reader.record(i, fields)

    def records(
        self,
        fields: list[str] | None = None,
        start: int = 0,
        stop: int | None = None,
        deleted_as_None: bool = False,
        include_deleted: bool = False,
    ) -> list[_Record | None]:
        return self.dbf_reader.records(
            fields=fields,
            start=start,
            stop=stop,
            deleted_as_None=deleted_as_None,
            include_deleted=include_deleted,
        )

    def iterRecords(
        self,
        fields: list[str] | None = None,
        start: int = 0,
        stop: int | None = None,
        deleted_as_None: bool = False,
        include_deleted: bool = False,
    ) -> Iterator[_Record | None]:
        return self.dbf_reader.iterRecords(
            fields=fields,
            start=start,
            stop=stop,
            deleted_as_None=deleted_as_None,
            include_deleted=include_deleted,
        )

    record.__doc__ = DbfReader.record.__doc__
    records.__doc__ = DbfReader.records.__doc__
    iterRecords.__doc__ = DbfReader.iterRecords.__doc__

    def _try_get_open_constituent_file(
        self,
        file: Path,
        ext: Literal[".shp", ".shx", ".dbf", ".cpg"],
    ) -> IO[bytes] | None:
        """
        Attempts to open a .shp, .dbf or .shx file,
        with both lower case and upper case file extensions,
        and return it.  If it was not possible to open the file, None is returned.
        """
        exts = {ext, ext.upper(), ext.lower()}

        for candidate_ext in exts:
            try:
                file_obj = file.with_suffix(candidate_ext).open("rb")
            except OSError:
                continue
            self.exit_stack.enter_context(file_obj)
            return file_obj
        return None

    def _seek_0_on_file_obj_wrap_or_open_from_name(
        self,
        ext: Literal[".shp", ".shx", ".dbf", ".cpg"],
        file: BinaryFileT | None,
    ) -> None | IO[bytes]:
        if file is None:
            return None

        if isinstance(file, (str, PathLike)):
            # Added to exit stack if opened.
            return self._try_get_open_constituent_file(Path(file), ext)

        # Other user-opened file objects not added to exit stack.
        # The user must close them.
        if hasattr(file, "read"):
            # Copy if required
            try:
                file.seek(0)
                return file
            except (NameError, io.UnsupportedOperation):
                # Read the whole file into a seekable wrapper.
                return io.BytesIO(file.read())

        raise ShapefileException(
            f"Could not load shapefile constituent file from: {file}"
        )

    def _download_binary_file_from_url(
        self,
        urlinfo: SplitResult,
        ext: Literal[".shp", ".shx", ".dbf", ".cpg", ".zip", ".shz"],
        add_to_exit_stack: bool = True,
        suppress_http_errors: bool = True,
    ) -> _TemporaryFileWrapper[bytes] | None:
        sniffed_bytes, resp = _try_to_download_binary_file(
            urlinfo=urlinfo,
            ext=ext,
            suppress_http_errors=suppress_http_errors,
        )
        if resp is None:
            return None
        # Use tempfile as source for url data.
        fileobj = _save_to_named_tmp_file(resp, initial_bytes=sniffed_bytes)
        if add_to_exit_stack:
            self.exit_stack.enter_context(fileobj)
        return fileobj

    def _load_from_url(self, urlinfo: SplitResult) -> None:
        # Shapefile is from a url
        # Download each file to temporary path and treat as normal shapefile path
        self._shp = self._download_binary_file_from_url(urlinfo, ".shp")
        self._shx = self._download_binary_file_from_url(urlinfo, ".shx")
        self._cpg = self._download_binary_file_from_url(urlinfo, ".cpg")
        self._dbf = self._download_binary_file_from_url(urlinfo, ".dbf")

        if self._shp is None and self._dbf is None:
            raise ShapefileException(
                f"Failed to download .shp or .dbf from: {urlunsplit(urlinfo)}"
            )

    def _load_file_from_zip_to_tmp_file(
        self,
        archive: zipfile.ZipFile,
        file: Path,
        ext: Literal[".shp", ".shx", ".dbf", ".cpg"],
    ) -> _TemporaryFileWrapper[bytes] | None:
        for cased_ext in {ext.lower(), ext.upper(), ext}:
            try:
                member = archive.open(file.with_suffix(cased_ext).as_posix())
            except (OSError, KeyError):
                continue
            # Use read+write tempfile as source for member data.
            fileobj = _save_to_named_tmp_file(member)
            self.exit_stack.enter_context(fileobj)
            return fileobj
        return None

    def _load_from_local_zip_file(
        self,
        path: Path,
        zippath: Path,
    ) -> None:

        shapefile: Path | None

        if path != zippath:
            more_zipfile_parents = [
                parent
                for parent in path.relative_to(zippath).parents
                if parent.suffix.lower() in (".zip", ".shz")
            ]
            if more_zipfile_parents:
                warnings.warn(
                    f"Reading from multiple nested zipfiles is not supported. "
                    "Multiple path segments requested within zip file, that "
                    f"also look like zip files: {more_zipfile_parents}. "
                    "Trying to open Shapefile at: {path} anyway "
                )
            shapefile = path.relative_to(zippath)
        else:
            shapefile = None

        with open(zippath, mode="rb") as zipfileobj:
            self._load_from_zipfileobj(zipfileobj, shapefile)

    def _load_from_zipfileobj(
        self,
        zipfileobj: _TemporaryFileWrapper[bytes] | io.BufferedReader,
        shapefile: Path | None = None,
    ) -> None:
        # Open the zipfile archive
        with zipfile.ZipFile(zipfileobj, "r") as archive:
            if shapefile is None:
                # Only the zipfile path is given
                # Inspect zipfile contents to find the full shapefile path
                constituent_files = (
                    Path(name)
                    for name in archive.namelist()
                    if name.lower().endswith((".shp", ".dbf", ".shx", ".cpg"))
                )

                def without_ext(path: Path) -> Path:
                    return path.with_suffix("")

                shapefiles = list(itertools.groupby(constituent_files, without_ext))
                # The zipfile must contain exactly one shapefile
                if not shapefiles:
                    raise ShapefileException("Zipfile does not contain any shapefiles")
                if len(shapefiles) >= 2:
                    raise ShapefileException(
                        f"Zipfile contains more than one shapefile: {shapefiles}. "
                        "Please ensure the zip file is on the file system "
                        "(download it if necessary) "
                        "and specify the full path to the shapefile in it "
                        "that you would like to open, "
                        "e.g. 'my_zip_file.zip/this_particular_shape_file.shp'. "
                    )
                shapefile, _files = shapefiles[0]
            # Try to extract file-like objects from zipfile
            self._shp = self._load_file_from_zip_to_tmp_file(archive, shapefile, ".shp")
            self._shx = self._load_file_from_zip_to_tmp_file(archive, shapefile, ".shx")
            self._cpg = self._load_file_from_zip_to_tmp_file(archive, shapefile, ".cpg")
            self._dbf = self._load_file_from_zip_to_tmp_file(archive, shapefile, ".dbf")

    def load(self, file: str | os.PathLike[Any]) -> None:
        """Opens a shapefile from a filename or file-like
        object. Normally this method would be called by the
        constructor with the file name as an argument."""
        if not file:
            raise ShapefileException(f"No Shapefile to load.  Got: {file=}")
        self.path = file
        file = Path(file)
        self.shapeName = file.stem
        self.load_shp(file)
        self.load_shx(file)
        self.load_dbf(file)
        if not (self._shp or self._dbf):
            raise ShapefileException(
                f"Neither {self.shapeName}.dbf nor {self.shapeName}.shp could be opened "
            )

    def load_shp(self, file: Path) -> None:
        """
        Attempts to load file with .shp extension as both lower and upper case
        """
        self._shp = self._try_get_open_constituent_file(file, ".shp")
        if self._shp is not None:
            self._get_shp_reader()

    def load_shx(self, file: Path) -> None:
        """
        Attempts to load file with .shx extension as both lower and upper case
        """
        self._shx = self._try_get_open_constituent_file(file, ".shx")
        if self._shx is not None:
            self._get_shx_reader()

    def load_dbf(self, file: Path) -> None:
        """
        Attempts to load file with .dbf extension as both lower and upper case
        """
        self._dbf = self._try_get_open_constituent_file(file, ".dbf")
        if self._dbf is not None:
            self._cpg = self._try_get_open_constituent_file(file, ".cpg")
            self._get_dbf_reader()

    def __len__(self) -> int:
        """Returns the number of shapes/records in the shapefile."""
        if self._dbf:
            # Preferably use dbf record count
            return len(self.dbf_reader)
        # If files not yet loaded
        if not self._shx:
            if not self._shp:
                return 0
            self.shp_reader.cache_all_headers()

        return self.numShapes

    def __iter__(self) -> Iterator[ShapeRecord]:
        """Iterates through the shapes/records in the shapefile."""
        return self.iterShapeRecords()

    @property
    def __geo_interface__(self) -> GeoJSONFeatureCollectionWithBBox:
        return GeoJSONFeatureCollectionWithBBox(
            bbox=list(self.bbox),
            **self.shapeRecords().__geo_interface__,
        )

    def __del__(self) -> None:
        self.close()

    def __str__(self) -> str:
        """
        Use some general info on the shapefile as __str__
        """
        info = ["shapefile Reader"]
        if self._shp:
            info.append(f"    {self.numShapes} shapes (type '{self.shapeTypeName}')")
        if self._dbf:
            info.append(f"    {self.numRecords} records ({len(self.fields)} fields)")
        return "\n".join(info)

    def shape(
        self,
        i: int = 0,
        bbox: list[float] | tuple[float, float, float, float] | BBox | None = None,
    ) -> Shape | None:
        """Returns a shape object for a shape in the geometry
        record file.
        If the 'bbox' arg is given (list or tuple of xmin,ymin,xmax,ymax),
        returns None if the shape is not within that region.
        If available, uses the offset and shape length from the .shx file.
        """
        N = len(self)
        if N == 0:
            raise ShapefileException("No shapes loaded.")
        i = ensure_within_bounds(i, N)
        if self._shx:
            offset, shape_len_B = (
                self.shx_reader.offsets[i],
                self.shx_reader.shape_lengths_B[i],
            )
        else:
            offset, shape_len_B = None, None
        return self.shp_reader.shape(i, offset, shape_len_B, bbox)

    def shapes(
        self, bbox: list[float] | tuple[float, float, float, float] | BBox | None = None
    ) -> Shapes:
        """Returns all shapes in a shapefile.
        If available, uses the offsets and shape lengths from the .shx file.
        To only read shapes within a given spatial region, specify the 'bbox'
        arg as a list or tuple of xmin,ymin,xmax,ymax.
        """
        shapes = Shapes(self.iterShapes(bbox=bbox))
        return shapes

    def iterShapes(
        self,
        bbox: list[float] | tuple[float, float, float, float] | BBox | None = None,
        outside_bbox_as_None: bool = False,
    ) -> Iterator[Shape | None]:
        """Returns a generator of shapes in a shapefile. Useful
        for handling large shapefiles.
        If available, uses the offsets and shape lengths from the .shx file.
        To only read shapes within a given spatial region, specify the 'bbox'
        arg as a list or tuple of xmin,ymin,xmax,ymax.  To return None for
        shapes outside bbox instead of skipping them, use outside_bbox_as_None=True.
        """
        shape_lengths_B = self.shx_reader.shape_lengths_B if self._shx else None
        bbox = BBox(*bbox) if bbox is not None else None
        yield from self.shp_reader.iterShapes(
            shape_lengths_B=shape_lengths_B,
            bbox=bbox,
            outside_bbox_as_None=outside_bbox_as_None,
        )

    def shapeRecord(
        self,
        i: int = 0,
        fields: list[str] | None = None,
        bbox: list[float] | tuple[float, float, float, float] | BBox | None = None,
    ) -> ShapeRecord | None:
        """Returns a combination geometry and attribute record for the
        supplied record index.
        To only read some of the fields, specify the 'fields' arg as a
        list of one or more fieldnames.
        If the 'bbox' arg is given (list or tuple of xmin,ymin,xmax,ymax),
        returns None if the shape is not within that region.
        """
        if self.numRecords is None:
            raise ShapefileException(
                "A .dbf file is required to read Records, for ShapeRecords"
            )
        i = ensure_within_bounds(i, self.numRecords)
        shape = self.shape(i, bbox=bbox)
        if shape:
            record = self.dbf_reader.record(i, fields=fields)
            return ShapeRecord(shape=shape, record=record)
        return None

    def shapeRecords(
        self,
        fields: list[str] | None = None,
        bbox: list[float] | tuple[float, float, float, float] | BBox | None = None,
    ) -> ShapeRecords:
        """Returns a list of combination geometry/attribute records for
        all records in a shapefile.
        To only read some of the fields, specify the 'fields' arg as a
        list of one or more fieldnames.
        To only read entries within a given spatial region, specify the 'bbox'
        arg as a list or tuple of xmin,ymin,xmax,ymax.
        Dbf records with their deletion flag marked as returned as None unless
        include_deleted_recs=True.
        """
        return ShapeRecords(
            self.iterShapeRecords(
                fields=fields,
                bbox=bbox,
            )
        )

    def iterShapeRecords(
        self,
        fields: list[str] | None = None,
        bbox: list[float] | tuple[float, float, float, float] | BBox | None = None,
        include_deleted_recs: bool = False,
        skip_shaperecs_with_del_flag_marked: bool = False,
    ) -> Iterator[ShapeRecord]:
        """Returns a generator of combination geometry/attribute records for
        all records in a shapefile.
        To only read some of the fields, specify the 'fields' arg as a
        list of one or more fieldnames.
        To only read entries within a given spatial region, specify the 'bbox'
        arg as a list or tuple of xmin,ymin,xmax,ymax.
        If include_deleted_recs=True, del flags are treated just the same
        as the dbf data fields.  Otherwise, Dbf records with their deletion
        flag marked are either included in their ShapeRecord as None if
        skip_shaperecs_with_del_flag_marked=False, or they and their ShapeRecord
        are both skipped if skip_shaperecs_with_del_flag_marked=True.
        """

        if bbox is None:
            # iterate through all shapes and records
            for shape, record in zip(
                self.iterShapes(),
                self.dbf_reader.iterRecords(
                    fields=fields,
                    deleted_as_None=True,
                    include_deleted=include_deleted_recs,
                ),
            ):
                if record is None and skip_shaperecs_with_del_flag_marked:
                    continue
                yield ShapeRecord(shape=shape, record=record)

            return

        # Only yield ShapeRecords whose shape.bbox overlaps with bbox.

        fieldTuples, recLookup, recStruct = self.dbf_reader._record_fields(fields)
        last_oid: None | int = None
        for shape in self.iterShapes(bbox=bbox, outside_bbox_as_None=True):
            if shape:
                if shape.oid - 1 != last_oid:
                    self.dbf_reader.seek_to_rec(index=shape.oid)

                record = self.dbf_reader._record(
                    fieldTuples=fieldTuples,
                    recLookup=recLookup,
                    recStruct=recStruct,
                    oid=shape.oid,
                    include_deleted=include_deleted_recs,
                )
                last_oid = shape.oid
                if record is None and skip_shaperecs_with_del_flag_marked:
                    continue
                yield ShapeRecord(shape=shape, record=record)


def _is_file_obj_open(f: ReadWriteSeekableBinStream | str | None) -> bool:
    if not f:
        return False
    # If it doesn't declare itself closed, assume it's open.
    return not getattr(f, "closed", False)


def _try_to_flush_file_obj(f: ReadWriteSeekableBinStream | str | None) -> None:
    if not f or not hasattr(f, "flush"):
        return
    if getattr(f, "closed", False):
        return
    try:
        f.flush()
    except OSError:
        pass


class _WriterBase(_HasExitStack):
    _ctx = _ReadWriteableFileCtx(ext=".shp", ExceptionClass=ShapefileException)

    def __init__(
        self,
        file: str | PathLike[Any] | ReadWriteSeekableBinStream,
        ctx: _ReadWriteableFileCtx,
    ):
        super().__init__()
        self.file = _ensure_file_obj(
            file=file,
            exit_stack=self.exit_stack,
            ctx=self._ctx,
        )
        self.file.seek(0, 2)  # offset=0, whence = 2 => EOF
        self.file_size_B = self.file.tell()

    def is_open(self) -> bool:
        return bool(self.file and _is_file_obj_open(self.file))

    def write_header(self) -> None:
        raise NotImplementedError

    def close(self) -> None:
        self.write_header()
        if self.is_open():
            _try_to_flush_file_obj(self.file)
        super().close()


class DbfWriter(_WriterBase):
    """Writes .dbf files (dBASE database files), in particular those of Shapefiles."""

    _ctx = _ReadWriteableFileCtx(ext=".dbf", ExceptionClass=dbfFileException)

    def __init__(
        self,
        dbf: str | PathLike[Any] | ReadWriteSeekableBinStream,
        *,
        encoding: str = "utf-8",
        encodingErrors: str = "strict",
        max_num_fields: int = 2046,
        strict: bool = False,
        # Keep kwargs even though unused, to preserve PyShp 2.4 API
        version: int = 3,
        last_updated: date | None = None,
        require_fields: bool = True,
        **kwargs: Any,
    ):
        super().__init__(
            file=dbf,
            ctx=self._ctx,
        )

        self.encoding = encoding
        self.encodingErrors = encodingErrors
        self._is_utf8 = encoding.replace("-", "").replace("_", "").lower() == "utf8"
        (
            self._BOM,
            self._decoded_ascii_spaces,
            self._decoded_mixed_bytes,
            self._decoded_null_bytes,
        ) = _BOM_and_dbf_decoded_pad_bytes(b" ", encoding)
        self.max_num_fields = max_num_fields
        self.strict = strict
        self.require_fields = require_fields

        # Assumes self.file_size_B set by _WriterBase.__init__
        if self.file_size_B == 0:
            self.version = version
            self.last_updated = last_updated
            self.fields: list[Field] = []
            self.recNum = 0
            self.write_header(require_fields=False)  # No fields needed for now.
            return

        if self.file_size_B < 0:
            raise ValueError(
                f"Negative file size: {self.file_size_B} from {self.file}. Custom file object? "
            )

        with DbfReader(
            dbf=self.file,
            encoding=encoding,
            encodingErrors=encodingErrors,
            strict=strict,
        ) as dbf_reader:
            self.version = dbf_reader.version
            self.last_updated = (
                dbf_reader.last_updated if last_updated is None else last_updated
            )
            self.fields = list(dbf_reader.data_fields)
            self.recNum = dbf_reader.numRecords

            has_EOF_byte = (
                dbf_reader.declared_file_length_B == self.file_size_B
                and dbf_reader.last_byte == b"\x1a"
            )
        #

        if has_EOF_byte:
            # Drop EOF byte (self.close() will restore it after any new records).
            self.file.seek(-1, 2)
            self.file.truncate()

    def field(
        # Types of args should match *Field
        self,
        name: str,
        field_type: FieldTypeT = "C",
        size: int = 50,
        decimal: int = 0,
    ) -> None:
        """Adds a dbf field descriptor to the .dbf file (in its header)."""
        if self.recNum > 0:
            raise dbfFileException(
                f"All .dbf fields must be written to the .dbf file before records are added to it. "
                f"There are already {self.recNum} records in the file: {self.file}. "
                "No new fields can be added by DbfWriter. To add these fields, it is recommended to: "
                " i) create a new .dbf file, "
                " ii) copy the fields from the old to the new .dbf file, "
                " iii) add the new fields to the new .dbf file, "
                " iv) read each record from the old .dbf file, extend it with the value for each "
                " new field, and write each extended record to the new .dbf file "
            )
        if len(self.fields) >= self.max_num_fields:
            raise dbfFileException(
                f".dbf Writer reached maximum number of fields: {self.max_num_fields}."
            )
        field = Field.from_unchecked(
            name=name,
            field_type=field_type,
            size=size,
            decimal=decimal,
            encoding=self.encoding,
            encodingErrors=self.encodingErrors,
            strict=self.strict,
        )
        self.fields.append(field)

    @property
    def _header_length(self) -> int:
        num_fields = len(self.fields)
        header_length = num_fields * 32 + 33
        if header_length >= 65535:
            raise dbfFileException(
                f"Shapefile dbf header length: {header_length} exceeds maximum length of 65535 B. "
                f"(Num fields: {num_fields=}). "
            )
        return header_length

    @property
    def _record_length(self) -> int:
        # + 1 for deletion flag.
        return sum(field.size for field in self.fields) + 1

    def write_header(self, require_fields: bool | None = None) -> None:
        """Writes the dbf header and field descriptors."""
        if require_fields is None:
            require_fields = self.require_fields
        f = self.file
        f.seek(0)
        if self.last_updated is None:
            self.last_updated = date.today()
        year = self.last_updated.year
        year -= 1900
        if year < 0 or year >= 256:
            raise ValueError(
                "Need: 0 <= Num years since 1900 <= 255 "
                f"to encode as a single byte. Got: {self.last_updated}"
            )

        # Ensure has at least one field
        if require_fields and not self.fields:
            raise dbfFileException(
                "Dbf file must contain at least one data field "
                f"(require_fields: {self.require_fields}, fields: {self.fields})"
            )
        numRecs = self.recNum

        header = pack(
            "<BBBBLHH20x",
            self.version,
            year,
            self.last_updated.month,
            self.last_updated.day,
            numRecs,
            self._header_length,
            self._record_length,
        )
        f.write(header)

        # Field descriptors
        for field in self.fields:
            f.write(
                field.encode_field_descriptor(
                    encoding=self.encoding,
                    encodingErrors=self.encodingErrors,
                    strict=self.strict,
                )
            )

        # Terminator (0x0d from dbf spec https://en.wikipedia.org/wiki/.dbf#File_header)
        f.write(b"\r")

    def close(self) -> None:

        if self.recNum == 0:
            # Ensure header is written, even if there are no records,
            # so the EOF byte is still written in the correct place.
            self.write_header()

        # EOF byte (0x1a from dbf spec https://en.wikipedia.org/wiki/.dbf#File_format_of_Level_5_DOS_dBASE)
        self.file.seek(0, 2)
        self.file.write(b"\x1a")
        actual_file_size_B = self.file.tell()

        # Rewrites header, now that self.numRecs is finalised
        super().close()

        declared_file_length_B = (
            self._header_length + self.recNum * self._record_length + 1
        )

        _check_file_length(
            declared_file_length_B,
            actual_file_size_B,
            self.file,
            self._ctx,
            self.strict,
        )

    def record(
        self,
        *recordList: RecordValue,
        # "set_deletion_flag" is more than 10 characters, so can't be a .dbf field name.
        # Nonetheless, I'm unsure how best to support _record's option here in the public API
        # (e.g. a _Record with a deletion_flag could be required here - users are really
        # unlikely to want to use this, it's mainly for testing PyShp's handling of del flags).
        **recordDict: RecordValue,
    ) -> None:
        """Creates a dbf attribute record. You can submit either a sequence of
        field values or keyword arguments of field names and values. Before
        adding records you must add fields for the record values using the
        field() method. If the record values exceed the number of fields the
        extra ones won't be added. In the case of using keyword arguments to specify
        field/value pairs only fields matching the already registered fields
        will be added."""
        record: list[RecordValue]
        fieldCount = len(self.fields)
        if recordList:
            record = list(recordList)
            record += [""] * (fieldCount - len(record))

        elif recordDict:
            record = []
            for field in self.fields:
                if field[0] in recordDict:
                    val = recordDict[field[0]]
                    if val is None:
                        record.append("")
                    else:
                        record.append(val)
                else:
                    record.append("")  # need empty value for missing dict entries
        else:
            # Blank fields for empty record
            record = ["" for _ in range(fieldCount)]
        self._record(record)

    def _record(
        self,
        record: list[RecordValue],
        set_deletion_flag: bool = False,
    ) -> None:
        """Writes the dbf records."""

        # TODO:  Pre-fill with pad bytes, and seek to each field value's start?
        record_stream = io.BytesIO()  # Temporary buffer to make record writing atomic.

        if self.recNum == 0:
            # first records, so all fields should be set
            # allowing us to write the dbf header
            # cannot change the fields after this point
            self.write_header()
        # first byte of the record is deletion flag
        # (b" " for not deleted, b"*" for deleted).
        deletion_flag = b"*" if set_deletion_flag else b" "
        record_stream.write(deletion_flag)

        for (fieldName, fieldType, size, deci), value in zip(self.fields, record):
            # write
            # fieldName, fieldType, size and deci were already checked
            # when their Field instance was created and added to self.fields
            str_val: str | None = None

            if fieldType in ("N", "F"):
                # numeric or float: number stored as a string, right justified, and padded with blanks to the width of the field.
                if value in MISSING:
                    str_val = "*" * size  # QGIS NULL
                elif not deci:
                    # force to int
                    try:
                        # first try to force directly to int.
                        # forcing a large int to float and back to int
                        # will lose information and result in wrong nr.
                        num_val = int(cast(int, value))
                    except ValueError:
                        # forcing directly to int failed, so was probably a float.
                        num_val = int(float(cast(float, value)))
                    str_val = format(num_val, "d")[:size].rjust(
                        size
                    )  # caps the size if exceeds the field size
                else:
                    f_val = float(cast(float, value))
                    str_val = format(f_val, f".{deci}f")[:size].rjust(
                        size
                    )  # caps the size if exceeds the field size
            elif fieldType == "D":
                # date: 8 bytes - date stored as a string in the format YYYYMMDD.
                if isinstance(value, (list, tuple)) and len(value) == 3:
                    value = date(*value)
                if isinstance(value, date):
                    # In Pythons using certain glibc versions.
                    # date.strftime does not prepend zeros.
                    str_val = value.strftime("%Y%m%d").zfill(8)
                    # b"".join(ord(c).to_bytes() for c in s)
                elif value in MISSING:
                    str_val = "0" * 8  # QGIS NULL for date type
                elif isinstance(value, str) and len(value) == 8:
                    str_val = value
                else:
                    raise ShapefileException(
                        f"Could not read as date: {value}. "
                        "Date values must be either a datetime.date object, "
                        "a list, a YYYYMMDD string, or a missing value."
                    )
            elif fieldType == "L":
                # logical: 1 byte - initialized to 0x20 (space) otherwise T or F.
                if value in MISSING:
                    str_val = " "  # missing is set to space
                elif value in [True, 1]:
                    str_val = "T"
                elif value in [False, 0]:
                    str_val = "F"
                else:
                    str_val = " "  # unknown is set to space

            if str_val is None:
                # Types C and M, and anything else, value is forced to string.
                # TODO: Handle value being None explicitly.  E.g. map  to "" instead of "None".
                str_val = str(value)

                encoded = str_val.encode(self.encoding, self.encodingErrors)

                # "ignore" is the only error handler that could reduce the number of code points encoded.
                # https://docs.python.org/3/library/codecs.html#error-handlers
                # If we subtract off any BOM prefix (e.g. utf-16), and if we know no other mechanism
                # that can cause a code point(s) to encode to b"", then if the number of remaining bytes
                # is equal to the number of code points, the encoding used exactly 1 byte for each.
                one_to_one_code_points_to_bytes = (
                    self.encodingErrors != "ignore"
                    and len(encoded) - len(self._BOM) == len(str_val)
                )
                if one_to_one_code_points_to_bytes or self._is_utf8:
                    if one_to_one_code_points_to_bytes:
                        encoded = encoded[:size]
                        trimmed = str_val[:size]
                    elif self._is_utf8:
                        encoded, trimmed = _truncate_utf8_str_encoding(
                            str_val, encoded, size, self.encodingErrors
                        )

                    if len(trimmed) < len(str_val):
                        msg = (
                            f"Stringified: {str_val} data: {value} "
                            f"was truncated to: {trimmed} "
                            f"so that its encoding: {encoded!r} "
                            f"fits within the {size=} bytes of the field. "
                            "To avoid data loss, make a new Writer or dbfWriter "
                            "and call .field with a bigger size "
                        )
                        if self.strict:
                            raise DbfStringDataLoss(msg)
                        warnings.warn(msg, category=PossibleDataLoss)

                    depadded = trimmed
                    for byte in [b"\x00", b" "]:
                        try:
                            decoded_pad_byte = byte.decode(
                                self.encoding, self.encodingErrors
                            )
                        except UnicodeDecodeError:
                            continue
                        depadded = depadded.rstrip(decoded_pad_byte)

                    if len(depadded) < len(trimmed):
                        msg = (
                            f"Trimmed: {trimmed!r}, stringified: {str_val!r} of data: {value!r} "
                            f"ends in decoded pad bytes or decoded null bytes. "
                            "Data encoded as null bytes and pad bytes will probably not "
                            "be recovered by applications reading the Shapefile or dbf file "
                            f"(encoding: {self.encoding}, encodingErrors: {self.encodingErrors})."
                        )
                        if self.strict:
                            raise DbfStringDataLoss(msg)
                        warnings.warn(msg, category=PossibleDataLoss)

                    encoded = encoded.ljust(size)
                else:
                    encoded, _trimmed = _encode_dbf_string(
                        s=str_val,
                        size=size,
                        decode=_decode_C_or_M_field if self.strict else None,
                        pad_byte=b" ",
                        encoding=self.encoding,
                        encodingErrors=self.encodingErrors,
                        strict=self.strict,
                    )
            else:
                # str_val was given a not-None string value
                # under the checks for fieldTypes "N", "F", "D", or "L" above
                # Numeric, logical, and date numeric types are ascii already, but
                # for Shapefile or dbf spec reasons ( "All field data is ASCII"
                # https://en.wikipedia.org/wiki/.dbf#Database_records )
                # "should be default ascii encoding"
                encoded = str_val.encode("ascii", self.encodingErrors)

            if len(encoded) != size:
                raise ShapefileException(
                    f"Shapefile Writer unable to pack incorrect sized {value=}"
                    f" (encoded as {len(encoded)}B) into field '{fieldName}' ({size}B)."
                )
            record_stream.write(encoded)

        self.file.write(record_stream.getvalue())
        self.recNum += 1


class _ShpWriterInfo(Protocol):
    """The info about a .shp file, needed to write its .shx file."""

    @property
    def shapeType(self) -> int | None: ...
    @property
    def shpNum(self) -> int: ...
    @property
    def bbox(self) -> BBox | None: ...
    @property
    def zbox(self) -> ZBox | None: ...
    @property
    def mbox(self) -> MBox | None: ...


def _reserve_bytes_for_shp_or_shx_header(file: ReadWriteSeekableBinStream) -> None:
    # Write 100 bytes of
    file.seek(0)
    file.write(b"9" * 100)


def _shp_or_shx_header(
    f: ReadWriteSeekableBinStream,
    shp_info: _ShpWriterInfo,
    file_size_B: int,
) -> None:
    """Writes the specified header type to the specified file-like object.
    Several of the shapefile formats are so similar that a single generic
    method to read or write them is warranted."""
    f.seek(0)
    # File code, Unused bytes
    f.write(pack(">6i", 9994, 0, 0, 0, 0, 0))

    # File length (Bytes / 2 = 16-bit words).
    # Hook for shx and shp specific subclasses to implement.

    size_16b_words = file_size_B // 2
    f.write(pack(">i", size_16b_words))

    f.write(pack("<2i", 1000, shp_info.shapeType or NULL))

    # BBox, the shapefile's bounding box (lower left, upper right)
    # In such cases of empty shapefiles, ESRI spec says the bbox values are 'unspecified'.
    # Not sure what that means, so for now just setting to 0s, which is the same behavior as in previous versions.
    # This would also make sense since the Z and M bounds are similarly set to 0 for non-Z/M type shapefiles.
    # bbox: BBox = (0, 0, 0, 0)
    bbox = shp_info.bbox or (0, 0, 0, 0)
    try:
        f.write(pack("<4d", *bbox))
    except StructError:
        raise ShapefileException(
            "Failed to write shapefile bounding box. Floats required."
        )

    # Elevation
    # As per the ESRI shapefile spec, the zbox for non-Z type shapefiles are set to 0s
    # zbox : ZBox = (0, 0).  We also do this for empty shapefiles and null-shapes only files.
    zbox = shp_info.zbox or (0, 0)

    # Ms
    # As per the ESRI shapefile spec, the mbox for non-M type shapefiles are set to 0s
    # mbox: Mbox = (0, 0).  We also do this for empty shapefiles and null-shapes only files.
    mbox = shp_info.mbox or (0, 0)

    # Try writing
    try:
        f.write(pack("<4d", *zbox, *replace_None_with_NODATA(mbox)))
    except StructError:
        raise ShapefileException(
            "Failed to write shapefile elevation and measure values. Floats required."
        )


class ShpWriter(_WriterBase):
    ext = ".shp"
    _ctx = _ReadWriteableFileCtx(ext=".shp")

    def __init__(
        self,
        shp: str | PathLike[Any] | ReadWriteSeekableBinStream,
        shapeType: int | None = None,
        *,
        strict: bool = False,
        _num_shapes: int | None = None,
        shp_reader: ShpReader | None = None,
    ):
        super().__init__(
            file=shp,
            ctx=self._ctx,
        )
        self.strict = strict
        self._bbox: BBox | None
        self._zbox: ZBox | None
        self._mbox: MBox | None

        # Assumes self.file_size_B set by _WriterBase.__init__

        if self.file_size_B < 0:
            raise ValueError(
                f"Negative file size: {self.file_size_B} from {self.file}. Custom file object? "
            )

        if shp_reader is None:
            shp_reader = ShpReader.try_to_get(shp=self.file, strict=self.strict)

        if shp_reader is None:
            # E.g. self.file was empty, or write-only

            _reserve_bytes_for_shp_or_shx_header(self.file)
            self.shapeType: int | None = shapeType
            # Geometry record offsets and lengths for writing shx file.
            self.shpNum = 0 if _num_shapes is None else _num_shapes
            self.set_bbox_zbox_and_mbox()
            self._num_bytes_written: int = 100

            self.write_header()

            return

        # Currently if the caller closes the file object themselves,
        # ShpReader doesn't need to do any clean up.
        # If this ever changes, to do the ShpReader's clean up when
        # the ShpWriter closes, add (e.g. here):
        # self.exit_stack.enter_context(shp_reader)
        if shapeType is None:
            self.shapeType = shp_reader.shapeType
        elif shp_reader.shapeType not in (shapeType, NULL):
            raise ValueError(
                f"Cannot convert Shapefile of type: {shp_reader.shapeTypeName} "
                f"to {SHAPETYPE_LOOKUP.get(shapeType)} ({shapeType}). "
            )
        else:
            self.shapeType = shapeType

        if _num_shapes is None:
            shp_reader.cache_all_headers()
            self.shpNum = len(shp_reader.offsets)
        elif _num_shapes < 0:
            raise ValueError(f"Negative number of shapes: {_num_shapes}")
        else:
            # To support number of shapes being supplied from a .shx file.
            # Just trust the number is correct until proven otherwise
            # (e.g. if the user expressly validates it).
            self.shpNum = _num_shapes

        self.set_bbox_zbox_and_mbox(shp_reader.bbox, shp_reader.zbox, shp_reader.mbox)
        self._num_bytes_written = self.file_size_B

        # self.shape and self._shape_record currently expect to start writing
        # to the end of the file (they're both essentially append ops).
        self.file.seek(0, 2)

    def set_bbox_zbox_and_mbox(
        self,
        bbox: BBox | None = None,
        zbox: ZBox | None = None,
        mbox: MBox | None = None,
    ) -> None:
        self._bbox = bbox
        self._zbox = zbox
        self._mbox = mbox

    def write_header(self) -> None:
        declared_size_B = self._num_bytes_written
        self.file.seek(0, 2)
        actual_size_B = self.file.tell()
        _shp_or_shx_header(self.file, shp_info=self, file_size_B=declared_size_B)

        _check_file_length(
            declared_size_B,
            actual_size_B,
            self.file,
            self._ctx,
            self.strict,
        )

    def update_file_bbox(self, s: Shape) -> None:
        if s.shapeType == NULL:
            shape_bbox = None
        elif s.shapeType in _CanHaveBBox_shapeTypes:
            shape_bbox = s.bbox
        else:
            x, y = s.points[0][:2]
            shape_bbox = BBox(xmin=x, ymin=y, xmax=x, ymax=y)

        if shape_bbox is None:
            return None

        if self._bbox:
            # compare with existing
            self._bbox = BBox(
                xmin=min(shape_bbox.xmin, self._bbox.xmin),
                ymin=min(shape_bbox.ymin, self._bbox.ymin),
                xmax=max(shape_bbox.xmax, self._bbox.xmax),
                ymax=max(shape_bbox.ymax, self._bbox.ymax),
            )
        else:
            # first time bbox is being set
            self._bbox = shape_bbox
        return None

    def update_file_zbox(self, s: _HasZ | PointZ) -> None:
        if self._zbox:
            # compare with existing
            self._zbox = ZBox(
                zmin=min(s.zbox.zmin, self._zbox.zmin),
                zmax=max(s.zbox.zmax, self._zbox.zmax),
            )
        else:
            # first time zbox is being set
            self._zbox = s.zbox

    def update_file_mbox(self, s: _HasM | PointM) -> None:
        mbox = s.mbox
        if self._mbox:
            # compare with existing
            self._mbox = self._mbox.expand(mbox)
        else:
            # first time mbox is being set
            self._mbox = mbox

    @property
    def bbox(self) -> BBox | None:
        """Returns the current bounding box for the shapefile which is
        the lower-left and upper-right corners. It does not contain the
        elevation or measure extremes."""
        return self._bbox

    @property
    def zbox(self) -> ZBox | None:
        """Returns the current z extremes for the shapefile."""
        return self._zbox

    @property
    def mbox(self) -> MBox | None:
        """Returns the current m extremes for the shapefile."""
        return self._mbox

    def shape(
        self,
        s: Shape | HasGeoInterface | GeoJSONHomogeneousGeometryObject,
        record_number: int | None = None,
    ) -> tuple[int, int]:
        """Appends s to the file.
        First coerces s to a Shape.
        Returns s's offset and content length in Bytes.
        """
        if not isinstance(s, Shape):
            s = Shape._from_geo_interface_or_dict(s)

        self.shpNum += 1  # "Record numbers begin at 1." (page 5 of the ESRI spec).

        self.file.seek(0, 2)
        offset = self.file.tell()

        if offset != self._num_bytes_written:
            msg = "Before appending shape, file size (byte pos at EOF) is "
            msg += "smaller" if offset <= self._num_bytes_written else "bigger"
            msg += f" than last known file size: {self._num_bytes_written}"
            if self.strict:
                raise ShapefileException
            WarningClass = (
                PossibleDataLoss
                if offset <= self._num_bytes_written
                else CorruptShpRecord
            )
            warnings.warn(msg, category=WarningClass)

        if record_number is None:
            record_number = self.shpNum

        N = self._shp_record(s, record_number=record_number)

        self._num_bytes_written += N

        return offset, N - 8

    def set_num_bytes_written(self, n: int) -> None:
        self._num_bytes_written = n

    def overwrite_same_sized_shape(
        self,
        s: Shape,
        index: int,
        offset: int,
        existing_content_length: int,
        record_number: int | None = None,
    ) -> tuple[int, int]:
        """Overwrites the shape at position index with s,
        a shape that encodes to exactly the same length in bytes.
        If record_number is not specified, it is set to either index+1
        if index is given, or the current shape record count.
        record_number relates to the file - to use either the old shape's
        record_number, or the new shape's record number, specify it directly,
        e.g. record_number=s.record_number.

        Returns s's offset and content length in Bytes.
        """

        if existing_content_length != s.content_length_B:
            raise ValueError(
                f"Shape to write: {s} must encode to exactly the same number of bytes "
                f"as the previous shape being overwritten ({existing_content_length}) "
                f"but it would need: {s.content_length_B} bytes. "
            )

        self.file.seek(offset)

        if record_number is None:
            record_number = index + 1

        return offset, self._shp_record(s, record_number=record_number) - 8

    def _shp_record(
        self,
        s: Shape,
        record_number: int | None = None,
    ) -> int:
        """Writes s to the file.  Returns shape's offset and header+content length in Bytes.
        The file must already have .seeked to the start of the shape
        record's header.
        """

        # Create an in-memory binary buffer to avoid
        # unnecessary seeks to files on disk
        # (other ops are already buffered until .seek
        # or .flush is called if not using RawIOBase).
        # https://docs.python.org/3/library/io.html#id2
        # https://docs.python.org/3/library/io.html#io.BufferedWriter
        b_io: ReadWriteSeekableBinStream = io.BytesIO()

        # Support s being an instance of Shape (as per legacy behaviour),
        # not one of the newer shape-type specific subclasses of Shape.
        ShapeClass = SHAPE_CLASS_FROM_SHAPETYPE[s.shapeType]
        content_length = ShapeClass.write_to_byte_stream(
            b_io=b_io,
            s=s,
            i=self.shpNum,
            record_number=record_number,
            include_header=True,
        )

        # Shape Type
        if self.shapeType is None and s.shapeType != NULL:
            self.shapeType = s.shapeType
        if s.shapeType not in (NULL, self.shapeType):
            raise ShapefileException(
                f"The shape's type: {s.shapeType} must be Null, or match "
                f"the type of the shapefile: {self.shapeType}."
            )

        # For both single point and multiple-points non-null shapes,
        # update bbox, mbox and zbox of the whole shapefile
        if s.shapeType != NULL:
            self.update_file_bbox(s)

        if s.shapeType in PointM_shapeTypes | _HasM_shapeTypes:
            self.update_file_mbox(cast(_HasM | PointM, s))

        if s.shapeType in PointZ_shapeTypes | _HasZ_shapeTypes:
            self.update_file_zbox(cast(_HasZ | PointZ, s))

        # Flush to file.
        b_io.seek(0)
        N = self.file.write(b_io.read())
        if N != content_length:
            raise ShapefileException(
                f"Wrote a different number of bytes to file: {N}, "
                f"than were written to buffer: {content_length}"
            )

        return content_length


def _new_replacement_file_obj(
    file: ReadWriteSeekableBinStream,
    tmp_dir: Path | None = None,
    *,
    _force_replace_file_obj: bool = False,
) -> tuple[_TemporaryFileWrapper[bytes], Path] | tuple[io.BytesIO, None]:
    file_name = getattr(file, "name", "")
    path: Path | None = Path(file_name).resolve() if file_name else None
    new_path: Path | None = None
    if path is not None and path.is_file():
        dir_ = path.parent if tmp_dir is None else tmp_dir
        file_obj = NamedTemporaryFile(
            delete=False, prefix=f"{file_name}_", suffix=".shp", dir=dir_
        )
        new_path = Path(file_obj.file.name)
        return file_obj, new_path

    if _force_replace_file_obj:
        logger.warning(
            f"Got {_force_replace_file_obj=} in _replace_file_obj_with_updated_copy"
        )
    elif not isinstance(file, io.BytesIO):
        raise NotImplementedError(
            "_replace_file_obj_with_updated_copy replaces the reference to the current file object. "
            "Only normal files on disk and io.BytesIO are supported "
            "(as it makes no difference if those file objects are replaced with copies) "
            f"not: {type(file)} ({file=}, {new_path=}, {path=}). "
        )

    return io.BytesIO(), None


def first_item(t: tuple[int, *Any]) -> int:
    return t[0]


class ShpEditor(_HasExitStack):
    _ctx = _ReadWriteableFileCtx(ext=".shp")

    def __init__(
        self,
        shp: str | PathLike[Any] | ReadWriteSeekableBinStream,
        shapeType: int | None = None,
        *,
        strict: bool = False,
    ):
        super().__init__()
        self.shapeType = shapeType
        self.strict = strict
        self._setup(shp)

    def _setup(self, shp: str | PathLike[Any] | ReadWriteSeekableBinStream) -> None:
        self.file = _ensure_file_obj(
            file=shp,
            exit_stack=self.exit_stack,
            ctx=self._ctx,
        )
        shp_reader = ShpReader.try_to_get(shp=self.file, strict=self.strict)
        self.shp_writer = ShpWriter(
            shp=self.file,
            shapeType=self.shapeType,
            shp_reader=shp_reader,
            strict=self.strict,
        )
        if shp_reader is None:  # If shp was empty, ShpWriter has now filled it
            shp_reader = ShpReader(shp=shp, strict=self.strict)
        self.shp_reader = shp_reader
        self.exit_stack.enter_context(self.shp_writer)

    def append_shape(
        self,
        s: Shape | HasGeoInterface | GeoJSONHomogeneousGeometryObject,
        record_number: int | None = None,
    ) -> tuple[int, int]:
        """Appends s to the file.
        First coerces s to a Shape.
        Returns s's offset and content length in Bytes.
        """
        offset, content_length_B = self.shp_writer.shape(s, record_number)

        self.shp_reader.flag_cache_as_incomplete()
        self.shp_reader.update_file_size(offset + content_length_B + 8)
        self.shp_reader.update_shape_type(self.shp_writer.shapeType)

        return offset, content_length_B

    def overwrite_same_sized_shape(
        self,
        s: Shape,
        index: int,
        offset: int | None = None,
        existing_content_length: int | None = None,
        record_number: int | None = None,
    ) -> tuple[int, int]:
        """Overwrites the shape at position index with s,
        a shape that serialises to exactly the same length in bytes.
        If offset and existing_content_length are both specified (e.g.
        from a .shx file) all the preceding shape record headers in
        the .shp file, do not need to be read (if not cached).
        If record_number is not specified, it is set to either index+1
        if index is given, or the current shape record count.
        record_number relates to the file - to use either the old shape's
        record_number, or the new shape's record number, specify it directly,
        e.g. record_number=s.record_number.

        Returns s's offset and content length in Bytes.
        """

        shp_header_info: ShapeHeaderInfo | None = None

        if offset is None:
            shp_header_info = self.shp_reader.shape_header(index)
            if shp_header_info is not None:
                offset = shp_header_info.offset

        if existing_content_length is None:
            shp_header_info = self.shp_reader.shape_header(index)
            if shp_header_info is not None:
                existing_content_length = shp_header_info.length_B

        if offset is None or existing_content_length is None:
            raise ValueError(
                f"{offset=} or {existing_content_length=} not given "
                "so need readable .shp file to find them "
                "from shape-rec headers before overwriting existing shapes. "
                f"Note: {shp_header_info=}, {self.shp_reader=}"
            )
        # TODO: Handle incorrect shapeType, e.g. overwriting a Polygon with a Polyline
        return self.shp_writer.overwrite_same_sized_shape(
            s, index, offset, existing_content_length, record_number
        )

    def truncate(
        self,
        index: int,
        offset: int | None = None,
        *,
        _update_b_z_and_mboxes: bool = False,
    ) -> None:
        """Delete all the shape-records in the .shp file from
        the shape found at offset or index, to the last one (inclusive).
        Returns the number of shapes remaining in the file.
        """

        if offset is None:
            shp_header_info = self.shp_reader.shape_header(index)
            if shp_header_info is None:
                raise ValueError(
                    f"Could not read shape-record header for {index=}"
                    "Is there a shape at that index to delete from? "
                    f"Num cached shape-record headers: {len(self.shp_reader.headers_cache)}"
                )
            offset = shp_header_info.offset

        N = self.file.truncate(offset)

        for i in range(index, max(self.shp_reader.headers_cache) + 1):
            self.shp_reader.pop_header_from_cache(i)
        self.shp_reader.update_file_size(offset)

        self.shp_writer.set_num_bytes_written(N)

        if _update_b_z_and_mboxes or self.shp_writer.shapeType == NULL:
            return

        self.shp_writer.set_bbox_zbox_and_mbox()

        for s in self.shp_reader.iterShapes():
            if s is None:
                continue
            self.shp_writer.update_file_bbox(s)

            if s.shapeType in PointM_shapeTypes | _HasM_shapeTypes:
                self.shp_writer.update_file_mbox(cast(_HasM | PointM, s))

            if s.shapeType in PointZ_shapeTypes | _HasZ_shapeTypes:
                self.shp_writer.update_file_zbox(cast(_HasZ | PointZ, s))

    def _yield_shapes_with_modifications(
        self,
        insertions: Iterable[tuple[int, Shape | Iterable[Shape]]] = (),
        *,
        deletions: Container[int] = (),
    ) -> Iterator[Shape]:
        indexed_shapes_it = enumerate(self.shp_reader.iterShapes())

        last = 0
        for insert_at, new_shapes in sorted(insertions, key=first_item):
            for i, existing_shape in itertools.islice(
                indexed_shapes_it, insert_at - last
            ):
                if i in deletions or existing_shape is None:
                    continue
                yield existing_shape
            last = insert_at

            if isinstance(new_shapes, Shape):
                new_shapes = [new_shapes]
            yield from new_shapes
        #
        for i, remaining_shape in indexed_shapes_it:
            if i in deletions or remaining_shape is None:
                continue
            yield remaining_shape

    def _copy_shapes_with_modifications_to(
        self,
        file: ReadWriteSeekableBinStream,
        insertions: Iterable[tuple[int, Shape | Iterable[Shape]]] = (),
        *,
        deletions: Container[int] = (),
    ) -> None:

        self.shp_writer.write_header()

        with ShpWriter(file, strict=self.strict) as shp_writer:
            for shape in self._yield_shapes_with_modifications(
                insertions=insertions, deletions=deletions
            ):
                shp_writer.shape(shape)

    def _replace_file_obj_with_updated_copy(
        self,
        insertions: Iterable[tuple[int, Shape | Iterable[Shape]]] = (),
        *,
        deletions: Container[int] = (),
        tmp_dir: Path | None = None,
        _force_replace_file_obj: bool = False,
    ) -> None:

        new_file, path = _new_replacement_file_obj(
            self.file, tmp_dir, _force_replace_file_obj=_force_replace_file_obj
        )

        self._copy_shapes_with_modifications_to(
            new_file, insertions=insertions, deletions=deletions
        )

        self.exit_stack.close()

        if isinstance(new_file, io.BytesIO):
            self._setup(new_file)
            return
        path = cast(Path, path)
        new_file.close()
        shutil.move(new_file.file.name, path)
        self._setup(path)

    def insert(self, index: int, shapes: Shape | Iterable[Shape]) -> None:
        self._replace_file_obj_with_updated_copy(insertions=[(index, shapes)])

    def delete(self, indices: Container[int]) -> None:
        self._replace_file_obj_with_updated_copy(deletions=indices)

    def update(
        self,
        insertions: Iterable[tuple[int, Shape | Iterable[Shape]]] = (),
        *,
        deletions: Container[int] = (),
    ) -> None:
        self._replace_file_obj_with_updated_copy(
            insertions=insertions, deletions=deletions
        )

    def overwrite(
        self, replacements: Iterable[tuple[int, Shape | Iterable[Shape]]]
    ) -> None:
        new_indexed_shapes = collections.defaultdict(list)
        for i, shapes in replacements:
            if isinstance(shapes, Shape):
                new_indexed_shapes[i].append(shapes)
            else:
                new_indexed_shapes[i].extend(shapes)
        all_new_same_size_as_old = True
        for i, shapes in new_indexed_shapes.items():
            if len(shapes) != 1:
                all_new_same_size_as_old = False
                break
            shape = shapes[0]
            shape_header = self.shp_reader.shape_header(i)
            if shape_header is None or shape_header.length_B != shape.content_length_B:
                all_new_same_size_as_old = False
                break

        if all_new_same_size_as_old:
            for i, shapes in new_indexed_shapes.items():
                shape = shapes[0]
                self.overwrite_same_sized_shape(shape, i)
            return

        self._replace_file_obj_with_updated_copy(
            insertions=new_indexed_shapes.items(),
            deletions=new_indexed_shapes,
        )


class ShxWriter(_WriterBase):
    ext = ".shx"

    _ctx = _ReadWriteableFileCtx(ext=".shx")

    def __init__(
        self,
        shx: str | PathLike[Any] | ReadWriteSeekableBinStream,
        shp_writer: _ShpWriterInfo,
        *,
        strict: bool = False,
        suppress_shape_record_overlap_exception: bool = False,
    ):
        super().__init__(
            file=shx,
            ctx=self._ctx,
        )

        self.shp_writer = shp_writer
        self.strict = strict
        self._suppress_shape_record_overlap_exception = (
            suppress_shape_record_overlap_exception
        )

        # Assumes self.file_size_B set by _WriterBase.__init__
        if self.file_size_B == 0:
            _reserve_bytes_for_shp_or_shx_header(self.file)
            return

        if self.file_size_B < 0:
            raise ValueError(
                f"Negative file size: {self.file_size_B} from {self.file}. Custom file object? "
            )

        # ShxWriter seems to require no state variables other than self.file
        ShxReader(
            shx=self.file,
            suppress_lazy_deletion_warning=not strict,
            suppress_shape_record_overlap_exception=suppress_shape_record_overlap_exception,
        )

        self.file.seek(0, 2)

    def _shx_record(self, offset: int, length: int) -> None:
        """Writes the shx records.  Offset and length are in bytes."""

        f = self.file
        max_value = (1 << 32) - 2  # 4294967294 Bytes
        if offset > max_value:
            raise ShapefileException(
                f".shp file position offset too big. Max_value: {max_value=}.  Got: {offset}. \n"
                "It's over 4GB, perhaps split the .shp or the Shapefile into smaller ones? "
            )

        offset_16bw, length_16bw = offset // 2, length // 2
        f.write(pack(">2i", offset_16bw, length_16bw))

    def write_header(self) -> None:
        # 100 B were already reserved for the header, with any recs written
        # afterwards, so check file size now when it's already at EOF
        self.file.seek(0, 2)
        actual_size_B = self.file.tell()

        declared_size_B = 100 + (self.shp_writer.shpNum * 8)
        _shp_or_shx_header(
            self.file, shp_info=self.shp_writer, file_size_B=declared_size_B
        )

        _check_file_length(
            declared_size_B,
            actual_size_B,
            self.file,
            self._ctx,
            self.strict,
        )


class Writer(_HasExitStack):
    """Provides write support for ESRI Shapefiles."""

    def __init__(
        self,
        target: str | PathLike[Any] | None = None,
        shapeType: int | None = None,
        autoBalance: bool = False,
        *,
        encoding: str = "utf-8",
        encodingErrors: str = "strict",
        strict: bool = False,
        shp: str | PathLike[Any] | ReadWriteSeekableBinStream | None = None,
        shx: str | PathLike[Any] | ReadWriteSeekableBinStream | None = None,
        dbf: str | PathLike[Any] | ReadWriteSeekableBinStream | None = None,
        require_fields: bool = True,
        dbf_version: int = 3,
        dbf_last_updated: date | None = None,
        # Keep kwargs even though unused, to preserve PyShp 2.4 API
        **kwargs: Any,
    ) -> None:
        # Don't call super().__init
        if target is not None:
            try:
                target = Path(target)
            except (ValueError, TypeError):
                raise TypeError(
                    f"The target filepath {target!r} must be a str, Path, or os.PathLike, not {type(target)}."
                )
        self.target: Path | None = target

        # User settable - see ### Geometry and Record Balancing in README.md
        self.autoBalance = autoBalance

        self._shp = shp
        self._shx = shx
        self._dbf = dbf
        self._shp_writer: ShpWriter | None = None
        self._shx_writer: ShxWriter | None = None
        self._dbf_writer: DbfWriter | None = None
        self.exit_stack = ExitStack()
        if target is not None:
            if shp or shx or dbf:
                raise TypeError(
                    "Unused kwargs were silently ignored by previous versions of PyShp. "
                    "Either specify target (first positional only arg), "
                    "or shp and/or dbf, possibly plus shx"
                )
            self._shp = target.with_suffix(".shp")
            self._shx = target.with_suffix(".shx")
            self._dbf = target.with_suffix(".dbf")
        elif not (shp or shx or dbf):
            raise TypeError(
                "Either the target filepath, or any of shp, shx, or dbf must be set to create a shapefile."
            )
        if self._shp:
            self._shp_writer = ShpWriter(
                shp=self._shp,
                shapeType=shapeType,
                strict=strict,
            )
            self.exit_stack.enter_context(self._shp_writer)
        if self._shx:
            if self._shp_writer is None:
                raise ShapefileException(
                    "a .shp file object is required to for a .shx file object "
                    ", to have shapes to actually create indices for. "
                )
            self._shx_writer = ShxWriter(
                shx=self._shx,
                shp_writer=self._shp_writer,
            )
            self.exit_stack.enter_context(self._shx_writer)
        if self._dbf:
            self._dbf_writer = DbfWriter(
                dbf=self._dbf,
                encoding=encoding,
                encodingErrors=encodingErrors,
                strict=strict,
                version=dbf_version,
                last_updated=dbf_last_updated,
                require_fields=require_fields,
            )
            self.exit_stack.enter_context(self._dbf_writer)

    @property
    def shp_writer(self) -> ShpWriter:
        if self._shp_writer is None:
            raise ShapefileException(
                f"No shp file.  Got target: {self.target} & shp: {self._shp}"
            )
        return self._shp_writer

    @property
    def shx_writer(self) -> ShxWriter:
        if self._shx_writer is None:
            raise ShapefileException(
                f"No shx file.  Got target: {self.target} & shx: {self._shx}"
            )
        return self._shx_writer

    @property
    def dbf_writer(self) -> DbfWriter:
        if self._dbf_writer is None:
            raise dbfFileException(
                f"No dbf file.  Got target: {self.target} & dbf: {self._dbf}"
            )
        return self._dbf_writer

    @property
    def shp(self) -> ReadWriteSeekableBinStream:
        return self.shp_writer.file

    @property
    def shx(self) -> ReadWriteSeekableBinStream:
        return self.shx_writer.file

    @property
    def dbf(self) -> ReadWriteSeekableBinStream:
        return self.dbf_writer.file

    @property
    def fields(self) -> list[Field]:
        return self.dbf_writer.fields

    @fields.setter
    def fields(self, value: list[Field]) -> None:
        self.dbf_writer.fields = value

    @property
    def strict(self) -> bool:
        return self.dbf_writer.strict

    @strict.setter
    def strict(self, value: bool) -> None:
        self.dbf_writer.strict = value

    @property
    def recNum(self) -> int:
        if not self._dbf_writer:
            return 0
        return self.dbf_writer.recNum

    def balance(self) -> None:
        """Adds corresponding empty attributes or null geometry records depending
        on which type of record was created to make sure all three files
        are in synch."""
        while self.dbf_writer.recNum > self.shp_writer.shpNum:
            self.null()
        while self.dbf_writer.recNum < self.shp_writer.shpNum:
            self.record()

    def shape(
        self,
        s: Shape | HasGeoInterface | GeoJSONHomogeneousGeometryObject,
    ) -> None:
        # Balance if already not balanced
        if self.autoBalance and self.dbf_writer.recNum < self.shp_writer.shpNum:
            self.balance()
        offset_B, length_B = self.shp_writer.shape(s)
        if self._shx:
            self.shx_writer._shx_record(offset_B, length_B)

    def record(
        self,
        *recordList: RecordValue,
        **recordDict: RecordValue,
    ) -> None:
        # Balance if already not balanced
        if self.autoBalance and self.dbf_writer.recNum > self.shp_writer.shpNum:
            self.balance()
        self.dbf_writer.record(*recordList, **recordDict)

    record.__doc__ = DbfWriter.__doc__

    def __len__(self) -> int:
        """Returns the current number of features written to the shapefile.
        If shapes and records are unbalanced, the length is considered the highest
        of the two."""

        if self._dbf_writer and self._shp_writer:
            return max(self.dbf_writer.recNum, self.shp_writer.shpNum)
        if self._shp_writer:
            return self.shp_writer.shpNum
        if self._dbf_writer:
            return self.dbf_writer.recNum
        return 0

    def __del__(self) -> None:
        self.close()

    def close(self) -> None:
        """
        Write final shp, shx, and dbf headers, close opened files.
        """

        # Check if user supplied shp or dbf file objects have
        # already been closed by the user for some reason.
        #
        # TODO: Do we really need to support this?
        #       Isn't "for some reason" an edge case by definition?
        # A user who supplies custom file objects for shp and
        # dbf, opens a Writer
        # to partially write the Shapefile, manually closes the .shp object
        # but uses the context manager or calls .close expecting
        # Writer to create the dbf's header?
        shp_open = False if self._shp_writer is None else self.shp_writer.is_open()
        dbf_open = False if self._dbf_writer is None else self.dbf_writer.is_open()
        # dbf_open = (
        #     False
        #     if self._dbf_writer is None
        #     else _is_file_obj_open(self.dbf_writer.file)
        # )

        # Balance if already not balanced
        if shp_open and dbf_open:
            if self.autoBalance:
                self.balance()
            if self.dbf_writer.recNum != self.shp_writer.shpNum:
                raise ShapefileException(
                    "When saving both the dbf and shp file, "
                    f"the number of records ({self.dbf_writer.recNum}) must correspond "
                    f"with the number of shapes ({self.shp_writer.shpNum})"
                )

        # self.exit_stack contains any self.{shp,shx,dbf}_writer instances.
        # Those created are triggered to write their headers here.
        # The point of using the exit stack is
        # i) that the above are guaranteed to be pushed on to
        #    it to dynamically if accessed via their properties.
        # ii) but in particular it should not contain
        #  user-supplied, already opened file objects that
        #  might be closed by an outer context manager).
        #
        # Idempotent.
        super().close()

    @property
    def shapeType(self) -> int | None:
        return self.shp_writer.shapeType

    @shapeType.setter
    def shapeType(self, val: int | None) -> None:
        # User settable - see #### Setting the Shape Type in README.md
        self.shp_writer.shapeType = val

    @property
    def shapeTypeName(self) -> str:
        return SHAPETYPE_LOOKUP[self.shapeType or 0]

    @property
    def shpNum(self) -> int:
        return self.shp_writer.shpNum

    def bbox(self) -> BBox | None:
        return self.shp_writer.bbox

    def zbox(self) -> ZBox | None:
        return self.shp_writer.zbox

    def mbox(self) -> MBox | None:
        return self.shp_writer.mbox

    bbox.__doc__ = ShpWriter.bbox.__doc__
    zbox.__doc__ = ShpWriter.zbox.__doc__
    mbox.__doc__ = ShpWriter.mbox.__doc__

    def field(
        # Types of args should match *Field
        self,
        name: str,
        field_type: FieldTypeT = "C",
        size: int = 50,
        decimal: int = 0,
    ) -> None:
        self.dbf_writer.field(name, field_type, size, decimal)

    field.__doc__ = DbfWriter.field.__doc__

    def null(self) -> None:
        """Creates a null shape."""
        self.shape(NullShape())

    def point(self, x: float, y: float) -> None:
        """Creates a POINT shape."""
        pointShape = Point(x, y)
        self.shape(pointShape)

    def pointm(self, x: float, y: float, m: float | None = None) -> None:
        """Creates a POINTM shape.
        If the m (measure) value is not set, it defaults to NoData."""
        pointShape = PointM(x, y, m)
        self.shape(pointShape)

    def pointz(
        self, x: float, y: float, z: float = 0.0, m: float | None = None
    ) -> None:
        """Creates a POINTZ shape.
        If the z (elevation) value is not set, it defaults to 0.
        If the m (measure) value is not set, it defaults to NoData."""
        pointShape = PointZ(x, y, z, m)
        self.shape(pointShape)

    def multipoint(self, points: PointsT) -> None:
        """Creates a MULTIPOINT shape.
        Points is a list of xy values."""
        # nest the points inside a list to be compatible with the generic shapeparts method
        shape = MultiPoint(points=points)
        self.shape(shape)

    def multipointm(self, points: PointsT) -> None:
        """Creates a MULTIPOINTM shape.
        Points is a list of xym values.
        If the m (measure) value is not included, it defaults to None (NoData)."""
        # nest the points inside a list to be compatible with the generic shapeparts method
        shape = MultiPointM(points=points)
        self.shape(shape)

    def multipointz(self, points: PointsT) -> None:
        """Creates a MULTIPOINTZ shape.
        Points is a list of xyzm values.
        If the z (elevation) value is not included, it defaults to 0.
        If the m (measure) value is not included, it defaults to None (NoData)."""
        # nest the points inside a list to be compatible with the generic shapeparts method
        shape = MultiPointZ(points=points)
        self.shape(shape)

    def line(self, lines: list[PointsT]) -> None:
        """Creates a POLYLINE shape.
        Lines is a collection of lines, each made up of a list of xy values."""
        shape = Polyline(lines=lines)
        self.shape(shape)

    def linem(self, lines: list[PointsT]) -> None:
        """Creates a POLYLINEM shape.
        Lines is a collection of lines, each made up of a list of xym values.
        If the m (measure) value is not included, it defaults to None (NoData)."""
        shape = PolylineM(lines=lines)
        self.shape(shape)

    def linez(self, lines: list[PointsT]) -> None:
        """Creates a POLYLINEZ shape.
        Lines is a collection of lines, each made up of a list of xyzm values.
        If the z (elevation) value is not included, it defaults to 0.
        If the m (measure) value is not included, it defaults to None (NoData)."""
        shape = PolylineZ(lines=lines)
        self.shape(shape)

    def poly(self, polys: list[PointsT]) -> None:
        """Creates a POLYGON shape.
        Polys is a collection of polygons, each made up of a list of xy values.
        Note that for ordinary polygons the coordinates must run in a clockwise direction.
        If some of the polygons are holes, these must run in a counterclockwise direction."""
        shape = Polygon(lines=polys)
        self.shape(shape)

    def polym(self, polys: list[PointsT]) -> None:
        """Creates a POLYGONM shape.
        Polys is a collection of polygons, each made up of a list of xym values.
        Note that for ordinary polygons the coordinates must run in a clockwise direction.
        If some of the polygons are holes, these must run in a counterclockwise direction.
        If the m (measure) value is not included, it defaults to None (NoData)."""
        shape = PolygonM(lines=polys)
        self.shape(shape)

    def polyz(self, polys: list[PointsT]) -> None:
        """Creates a POLYGONZ shape.
        Polys is a collection of polygons, each made up of a list of xyzm values.
        Note that for ordinary polygons the coordinates must run in a clockwise direction.
        If some of the polygons are holes, these must run in a counterclockwise direction.
        If the z (elevation) value is not included, it defaults to 0.
        If the m (measure) value is not included, it defaults to None (NoData)."""
        shape = PolygonZ(lines=polys)
        self.shape(shape)

    def multipatch(self, parts: list[PointsT], partTypes: list[int]) -> None:
        """Creates a MULTIPATCH shape.
        Parts is a collection of 3D surface patches, each made up of a list of xyzm values.
        PartTypes is a list of types that define each of the surface patches.
        The types can be any of the following module constants: TRIANGLE_STRIP,
        TRIANGLE_FAN, OUTER_RING, INNER_RING, FIRST_RING, or RING.
        If the z (elevation) value is not included, it defaults to 0.
        If the m (measure) value is not included, it defaults to None (NoData)."""
        shape = MultiPatch(lines=parts, partTypes=partTypes)
        self.shape(shape)
