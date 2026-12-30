from __future__ import annotations

import collections
import contextlib
import functools
import io
import itertools
import os
import string
import warnings
from collections.abc import Container, Iterable, Iterator
from datetime import date
from typing import Any, Literal, TypedDict, TypeVar, cast

import pytest
from hypothesis import HealthCheck, given, reject, settings  # , reproduce_failure
from hypothesis.strategies import (
    SearchStrategy,
    booleans,
    builds,
    characters,
    composite,  # Preferably avoid.  Shrinking composite strategies is slow.
    dates,
    floats,
    integers,
    just,
    lists,
    none,
    one_of,
    sampled_from,
    text,
    tuples,
)

import shapefile as shp

IN_CI = bool(os.getenv("CI") or os.getenv("GITHUB_ACTIONS"))


@contextlib.contextmanager
def ignore_warnings(category: type[Warning] | None = None) -> Iterator[Any]:
    with warnings.catch_warnings():
        if category:
            warnings.simplefilter("ignore", category)
        else:
            warnings.simplefilter("ignore")
        yield


float_nums = floats(allow_nan=False, allow_infinity=False)
xs = float_nums
ys = float_nums
ms = one_of(none(), float_nums)
zs = one_of(just(0.0), float_nums)
PointsLengths = integers(min_value=1, max_value=8000)  # length of points
oid = one_of(none(), integers(min_value=0))
null_shapes = builds(shp.NullShape, oid=oid)
point_2D = builds(shp.Point, x=xs, y=ys, oid=oid)
pointm = builds(
    shp.PointM,
    x=xs,
    y=ys,
    m=ms,
    oid=oid,
)
pointz = builds(
    shp.PointZ,
    x=xs,
    y=ys,
    z=zs,
    m=ms,
    oid=oid,
)


@composite
def indices(
    draw: Any,
    seq_length: int,
    min_value: int = 0,
    num_parts: int | None = None,
) -> list[int]:

    if seq_length == 0:
        return []

    if seq_length == 1 and min_value >= seq_length:
        return []

    ints_st = integers(min_value=min_value, max_value=seq_length - 1)
    retval: list[int]
    if num_parts is None:
        retval = draw(
            lists(
                ints_st,
                unique=True,
            )
        )
    elif num_parts <= seq_length - min_value:
        retval = draw(
            lists(
                ints_st,
                unique=True,
                min_size=num_parts,
                max_size=num_parts,
            )
        )
    else:
        # Not enough indices to choose num_parts of them
        reject()
    retval.sort()
    return retval


def coords_2D_list(
    min_size: int = 1,
    max_size: int | None = None,
) -> SearchStrategy[list[tuple[float, float]]]:
    return lists(
        tuples(xs, ys),
        min_size=min_size,
        max_size=max_size,
    )


@pytest.mark.hypothesis
@given(expected=point_2D, i=integers(min_value=1))
def test_Point_2D_roundtrips(
    expected: shp.Point,
    i: int,
) -> None:
    stream = io.BytesIO()
    n = shp.Point.write_to_byte_stream(b_io=stream, s=expected, i=i)
    assert n == stream.tell()
    stream.seek(0)
    actual = shp.Point.from_byte_stream(
        shapeType=shp.POINT,
        b_io=stream,
        next_shape_pos=n,
        oid=expected.oid,
        bbox=None,
    )
    assert isinstance(actual, shp.Point)
    assert actual.points_2D == expected.points_2D

    assert actual.oid == expected.oid


@pytest.mark.hypothesis
@given(expected=pointm, i=integers(min_value=1))
def test_PointM_roundtrips(
    expected: shp.Point,
    i: int,
) -> None:
    stream = io.BytesIO()
    n = shp.PointM.write_to_byte_stream(b_io=stream, s=expected, i=i)
    assert n == stream.tell()
    stream.seek(0)
    actual = shp.PointM.from_byte_stream(
        shapeType=shp.POINTM,
        b_io=stream,
        next_shape_pos=n,
        oid=expected.oid,
        bbox=None,
    )
    assert isinstance(actual, shp.PointM)
    assert actual.points_2D == expected.points_2D

    assert actual.m == expected.m
    assert actual.oid == expected.oid


@pytest.mark.hypothesis
@given(expected=pointz, i=integers(min_value=1))
def test_PointZ_roundtrips(
    expected: shp.Point,
    i: int,
) -> None:
    stream = io.BytesIO()
    n = shp.PointZ.write_to_byte_stream(b_io=stream, s=expected, i=i)
    assert n == stream.tell()
    stream.seek(0)
    actual = shp.PointZ.from_byte_stream(
        shapeType=shp.POINTZ,
        b_io=stream,
        next_shape_pos=n,
        oid=expected.oid,
        bbox=None,
    )
    assert isinstance(actual, shp.PointM)
    assert actual.points_3D == expected.points_3D

    assert actual.z == expected.z
    assert actual.m == expected.m
    assert actual.oid == expected.oid


multipoint = builds(shp.MultiPoint, points=coords_2D_list())


@pytest.mark.hypothesis
@given(expected=multipoint, i=integers(min_value=1))
def test_MultiPoint_roundtrips(
    expected: shp.MultiPoint,
    i: int,
) -> None:
    stream = io.BytesIO()
    n = shp.MultiPoint.write_to_byte_stream(b_io=stream, s=expected, i=i)
    assert n == stream.tell()
    stream.seek(0)
    actual = shp.MultiPoint.from_byte_stream(
        shapeType=shp.MULTIPOINT,
        b_io=stream,
        next_shape_pos=n,
        oid=expected.oid,
        bbox=None,
    )
    assert isinstance(actual, shp.MultiPoint)
    assert actual.points_2D == expected.points_2D

    assert actual.oid == expected.oid


def multipointM_from_xyms(
    point_ms: tuple[float, float, float | None], oid_: int
) -> shp.MultiPointM:
    x_vals, y_vals, m_vals = zip(*point_ms)  # type: ignore[call-overload]
    xy_vals = zip(x_vals, y_vals)
    return shp.MultiPointM(points=list(xy_vals), m=list(m_vals), oid=oid_)


multipointm = builds(multipointM_from_xyms, lists(tuples(xs, ys, ms), min_size=1), oid)


@pytest.mark.hypothesis
@given(expected=multipointm, i=integers(min_value=1))
def test_MultiPointM_roundtrips(
    expected: shp.MultiPointM,
    i: int,
) -> None:
    stream = io.BytesIO()
    n = shp.MultiPointM.write_to_byte_stream(b_io=stream, s=expected, i=i)
    assert n == stream.tell()
    stream.seek(0)
    actual = shp.MultiPointM.from_byte_stream(
        shapeType=shp.MULTIPOINTM,
        b_io=stream,
        next_shape_pos=n,
        oid=expected.oid,
        bbox=None,
    )
    assert isinstance(actual, shp.MultiPointM)
    assert actual.points_2D == expected.points_2D

    assert actual.m == expected.m
    assert actual.oid == expected.oid


def multipointZ_from_xyzms(
    pointz_ms: tuple[float, float, float, float | None], oid_: int
) -> shp.MultiPointZ:
    x_vals, y_vals, z_vals, m_vals = zip(*pointz_ms)  # type: ignore[call-overload]
    xy_vals = zip(x_vals, y_vals)
    return shp.MultiPointZ(
        points=list(xy_vals), z=list(z_vals), m=list(m_vals), oid=oid_
    )


multipointz = builds(
    multipointZ_from_xyzms, lists(tuples(xs, ys, zs, ms), min_size=1), oid
)


@pytest.mark.hypothesis
@given(expected=multipointz, i=integers(min_value=1))
def test_MultiPointZ_roundtrips(
    expected: shp.MultiPointZ,
    i: int,
) -> None:
    stream = io.BytesIO()
    n = shp.MultiPointZ.write_to_byte_stream(b_io=stream, s=expected, i=i)
    assert n == stream.tell()
    stream.seek(0)
    actual = shp.MultiPointZ.from_byte_stream(
        shapeType=shp.MULTIPOINTZ,
        b_io=stream,
        next_shape_pos=n,
        oid=expected.oid,
        bbox=None,
    )
    assert isinstance(actual, shp.MultiPointZ)
    assert actual.points_3D == expected.points_3D

    assert actual.m == expected.m, f"{type(actual.m)=}, {type(expected.m)=}"
    assert actual.z == expected.z, f"{type(actual.z)=}, {type(expected.z)=}"
    assert actual.oid == expected.oid


polyline = builds(
    shp.Polyline, lines=lists(lists(tuples(xs, ys), min_size=1), min_size=1), oid=oid
)
polylinem = builds(
    shp.PolylineM,
    lines=lists(lists(tuples(xs, ys, ms), min_size=1), min_size=1),
    oid=oid,
)
polylinez = builds(
    shp.PolylineZ,
    lines=lists(lists(tuples(xs, ys, zs, ms), min_size=1), min_size=1),
    oid=oid,
)


@pytest.mark.hypothesis
@given(expected=polyline, i=integers(min_value=1))
def test_Polyline_roundtrips(
    expected: shp.Polyline,
    i: int,
) -> None:
    stream = io.BytesIO()
    n = shp.Polyline.write_to_byte_stream(b_io=stream, s=expected, i=i)
    assert n == stream.tell()
    stream.seek(0)
    actual = shp.Polyline.from_byte_stream(
        shapeType=shp.POLYLINE,
        b_io=stream,
        next_shape_pos=n,
        oid=expected.oid,
        bbox=None,
    )
    assert isinstance(actual, shp.Polyline)
    assert actual.points_2D == expected.points_2D

    assert actual.parts == expected.parts, (
        f"{type(actual.parts)=}, {type(expected.parts)=}"
    )
    assert actual.oid == expected.oid


@pytest.mark.hypothesis
@given(expected=polylinem, i=integers(min_value=1))
def test_PolylineM_roundtrips(
    expected: shp.PolylineM,
    i: int,
) -> None:
    stream = io.BytesIO()
    n = shp.PolylineM.write_to_byte_stream(b_io=stream, s=expected, i=i)
    assert n == stream.tell()
    stream.seek(0)
    actual = shp.PolylineM.from_byte_stream(
        shapeType=shp.POLYLINEM,
        b_io=stream,
        next_shape_pos=n,
        oid=expected.oid,
        bbox=None,
    )
    assert isinstance(actual, shp.PolylineM)
    assert actual.points_2D == expected.points_2D

    assert actual.parts == expected.parts, (
        f"{type(actual.parts)=}, {type(expected.parts)=}"
    )
    assert actual.m == expected.m, f"{type(actual.m)=}, {type(expected.m)=}"
    assert actual.oid == expected.oid


@pytest.mark.hypothesis
@given(expected=polylinez, i=integers(min_value=1))
def test_PolylineZ_roundtrips(
    expected: shp.PolylineZ,
    i: int,
) -> None:
    stream = io.BytesIO()
    n = shp.PolylineZ.write_to_byte_stream(b_io=stream, s=expected, i=i)
    assert n == stream.tell()
    stream.seek(0)
    actual = shp.PolylineZ.from_byte_stream(
        shapeType=shp.POLYLINEZ,
        b_io=stream,
        next_shape_pos=n,
        oid=expected.oid,
        bbox=None,
    )
    assert isinstance(actual, shp.PolylineZ)
    assert actual.points_3D == expected.points_3D

    assert actual.parts == expected.parts, (
        f"{type(actual.parts)=}, {type(expected.parts)=}"
    )
    assert actual.m == expected.m, f"{type(actual.m)=}, {type(expected.m)=}"
    assert actual.z == expected.z, f"{type(actual.z)=}, {type(expected.z)=}"
    assert actual.oid == expected.oid


# Relies on Shape._ensure_polygon_rings_closed to close the Polygons
polygon = builds(
    shp.Polygon, lines=lists(lists(tuples(xs, ys), min_size=3), min_size=1), oid=oid
)
polygonm = builds(
    shp.PolygonM,
    lines=lists(lists(tuples(xs, ys, ms), min_size=3), min_size=1),
    oid=oid,
)
polygonz = builds(
    shp.PolygonZ,
    lines=lists(lists(tuples(xs, ys, zs, ms), min_size=3), min_size=1),
    oid=oid,
)


@pytest.mark.hypothesis
@given(expected=polygon, i=integers(min_value=1))
def test_Polygon_roundtrips(
    expected: shp.Polygon,
    i: int,
) -> None:
    stream = io.BytesIO()
    n = shp.Polygon.write_to_byte_stream(b_io=stream, s=expected, i=i)
    assert n == stream.tell()
    stream.seek(0)
    actual = shp.Polygon.from_byte_stream(
        shapeType=shp.POLYGON,
        b_io=stream,
        next_shape_pos=n,
        oid=expected.oid,
        bbox=None,
    )
    assert isinstance(actual, shp.Polygon)
    assert actual.points_2D == expected.points_2D

    assert actual.parts == expected.parts, (
        f"{type(actual.parts)=}, {type(expected.parts)=}"
    )
    assert actual.oid == expected.oid


@pytest.mark.hypothesis
@given(expected=polygonm, i=integers(min_value=1))
def test_PolygonM_roundtrips(
    expected: shp.PolygonM,
    i: int,
) -> None:
    stream = io.BytesIO()
    n = shp.PolygonM.write_to_byte_stream(b_io=stream, s=expected, i=i)
    assert n == stream.tell()
    stream.seek(0)
    actual = shp.PolygonM.from_byte_stream(
        shapeType=shp.POLYGONM,
        b_io=stream,
        next_shape_pos=n,
        oid=expected.oid,
        bbox=None,
    )
    assert isinstance(actual, shp.PolygonM)
    assert actual.points_2D == expected.points_2D

    assert actual.parts == expected.parts, (
        f"{type(actual.parts)=}, {type(expected.parts)=}"
    )
    assert actual.m == expected.m, f"{type(actual.m)=}, {type(expected.m)=}"
    assert actual.oid == expected.oid


@pytest.mark.hypothesis
@given(expected=polygonz, i=integers(min_value=1))
def test_PolygonZ_roundtrips(
    expected: shp.PolygonZ,
    i: int,
) -> None:
    stream = io.BytesIO()
    n = shp.PolygonZ.write_to_byte_stream(b_io=stream, s=expected, i=i)
    assert n == stream.tell()
    stream.seek(0)
    actual = shp.PolygonZ.from_byte_stream(
        shapeType=shp.POLYGONZ,
        b_io=stream,
        next_shape_pos=n,
        oid=expected.oid,
        bbox=None,
    )
    assert isinstance(actual, shp.PolygonZ)
    assert actual.points_3D == expected.points_3D

    assert actual.parts == expected.parts, (
        f"{type(actual.parts)=}, {type(expected.parts)=}"
    )
    assert actual.m == expected.m, f"{type(actual.m)=}, {type(expected.m)=}"
    assert actual.z == expected.z, f"{type(actual.z)=}, {type(expected.z)=}"
    assert actual.oid == expected.oid


part_types = sampled_from(range(6))  # 0: Triangle Strip, ..., 5: Ring


def multipatch_from_xyzms_and_types(
    xyzms_and_types: list[tuple[list[tuple[float, float, float, float | None]], int]],
    oid: int,
) -> shp.MultiPatch:
    xyzm_vals, p_types = zip(*xyzms_and_types)
    return shp.MultiPatch(lines=xyzm_vals, partTypes=p_types, oid=oid)  # type: ignore[arg-type]


multipatch = builds(
    multipatch_from_xyzms_and_types,
    lists(tuples(lists(tuples(xs, ys, zs, ms), min_size=3), part_types), min_size=1),
    oid,
)


@pytest.mark.hypothesis
@given(expected=multipatch, i=integers(min_value=1))
def test_MultiPatch_roundtrips(
    expected: shp.MultiPatch,
    i: int,
) -> None:
    stream = io.BytesIO()
    n = shp.MultiPatch.write_to_byte_stream(b_io=stream, s=expected, i=i)
    assert n == stream.tell()
    stream.seek(0)
    actual = shp.MultiPatch.from_byte_stream(
        shapeType=shp.MULTIPATCH,
        b_io=stream,
        next_shape_pos=n,
        oid=expected.oid,
        bbox=None,
    )
    assert isinstance(actual, shp.MultiPatch)
    assert actual.points_3D == expected.points_3D

    assert actual.parts == expected.parts, (
        f"{type(actual.parts)=}, {type(expected.parts)=}"
    )
    assert actual.m == expected.m, f"{type(actual.m)=}, {type(expected.m)=}"
    assert actual.z == expected.z, f"{type(actual.z)=}, {type(expected.z)=}"
    assert actual.oid == expected.oid
    assert actual.partTypes == expected.partTypes, (
        f"{type(actual.partTypes)=}, {type(expected.partTypes)=}"
    )


MAX_FILE_SIZE_16bw = (1 << 31) - 1  # This bound comes from encoding the
# actual file size (in 16 bit words)
# as a 4 byte signed integer.
MAX_NUM_SHAPES = (MAX_FILE_SIZE_16bw - 50) // 6  # Minus 100B header, 12 bytes
# per record (the minimum for
# a Null shape).

shape_codes_names_and_strategies = {
    0: ("Null Shape", null_shapes),
    1: ("Point", point_2D),
    3: ("PolyLine", polyline),
    5: ("Polygon", polygon),
    8: ("MultiPoint", multipoint),
    11: ("PointZ", pointz),
    13: ("PolyLineZ", polylinez),
    15: ("PolygonZ", polygonz),
    18: ("MultiPointZ", multipointz),
    21: ("PointM", pointm),
    23: ("PolyLineM", polylinem),
    25: ("PolygonM", polygonm),
    28: ("MultiPointM", multipointm),
    31: ("MultiPatch", multipatch),
}


ShapeT = TypeVar("ShapeT", bound=shp.Shape)
ShapeSubClassT = shp.NullShape | shp.Point | shp._CanHaveBBox

shapes = one_of(
    [shape_strat for _name, shape_strat in shape_codes_names_and_strategies.values()]
)


@pytest.mark.hypothesis
@given(shape=shapes)
def test_shape_size_calculation(
    shape: ShapeSubClassT,
) -> None:
    stream = io.BytesIO()
    header_plus_content_length_B = shape.write_to_byte_stream(
        b_io=stream,
        s=shape,
        i=0,
        include_header=False,
    )
    assert header_plus_content_length_B == shape.content_length_B


def code_and_shape_strategy_from_item(
    item: tuple[int, tuple[str, SearchStrategy[ShapeT]]],
) -> SearchStrategy[tuple[int, list[ShapeT]]]:
    x, (_name, shapes) = item
    return tuples(
        just(x),
        lists(
            one_of(shapes, null_shapes),
            min_size=0,  # Empty shp files are in the ESRI spec.
            max_size=MAX_NUM_SHAPES,
        ),
    )


codes_and_shapes_strategies = [
    code_and_shape_strategy_from_item(t)
    for t in shape_codes_names_and_strategies.items()
]


codes_and_shapes = one_of(codes_and_shapes_strategies)


def _scramble(
    draw: Any, shape: ShapeT, oid: int, code: int, point_strat: SearchStrategy[Any]
) -> shp.Shape:

    num_points, num_parts = len(shape.points), len(shape.parts)
    points = [draw(point_strat) for _ in range(num_points)]

    if code in shp.Point_shapeTypes | shp.MultiPoint_shapeTypes:
        max_part_index = -1
    elif code in shp.Polyline_shapeTypes:
        max_part_index = num_points - 2
    else:  # Polygon or Multipatch.  Parts need at least 3 points.
        max_part_index = num_points - 3

    parts: None | list[int]
    if max_part_index <= -1:
        parts = None
    else:
        parts = draw(
            indices(
                seq_length=max_part_index + 1,
                num_parts=num_parts,
            )
        )

    if code == shp.MULTIPATCH:
        partTypes = [draw(integers(min_value=0, max_value=5)) for _ in range(num_parts)]
    else:
        partTypes = None

    return shp.Shape(shapeType=code, points=points, parts=parts, partTypes=partTypes)


@composite
def code_shapes_and_index(
    draw: Any,
) -> tuple[int, list[ShapeT], list[int]]:
    code, expected = draw(codes_and_shapes)
    N = len(expected)
    if N == 0:
        reject()
    i = draw(integers(min_value=0, max_value=N - 1))
    return code, expected, i


@composite
def code_shapes_and_indices(draw: Any) -> tuple[int, list[ShapeT], list[int]]:
    code, shapes = draw(codes_and_shapes)
    N = len(shapes)
    return code, shapes, draw(indices(seq_length=N))


def insertions_st(
    N: int, shape_strat: Any
) -> SearchStrategy[tuple[int, list[ShapeT] | ShapeT]]:
    return tuples(
        integers(min_value=0, max_value=N - 1),
        one_of(
            null_shapes,
            shape_strat,
            lists(one_of(null_shapes, shape_strat)),
        ),
    )


@composite
def code_shapes_and_insertion(
    draw: Any,
) -> tuple[int, list[ShapeT], tuple[int, list[ShapeT] | ShapeT]]:

    code, shapes = draw(codes_and_shapes)
    if not shapes:
        reject()
    _name, shape_strat = shape_codes_names_and_strategies[code]
    insertion = draw(insertions_st(len(shapes), shape_strat))
    return code, shapes, insertion


@composite
def code_shapes_insertions_and_deletions(
    draw: Any,
) -> tuple[int, list[ShapeT], list[tuple[int, list[ShapeT] | ShapeT]], set[int]]:
    code, shapes, deletions = draw(code_shapes_and_indices())
    if not shapes:
        return (
            code,
            shapes,
            [],
            set(deletions),
        )  # could support this, but might as well append
    _name, shape_strat = shape_codes_names_and_strategies[code]
    insertions = draw(lists(insertions_st(len(shapes), shape_strat)))
    return code, shapes, insertions, set(deletions)


@composite
def expected_shapes_indices_replacements_and_originals(
    draw: Any,
) -> tuple[int, list[ShapeT], list[int], list[ShapeT], list[ShapeT]]:
    code, originals, indices = draw(code_shapes_and_indices())
    expected = list(originals)
    replacements = []
    _name, shape_strat = shape_codes_names_and_strategies[code]
    for i in indices:
        shape = draw(one_of(null_shapes, shape_strat))
        expected[i] = shape
        replacements.append(shape)

    return code, expected, indices, replacements, originals


@composite
def expected_shapes_scrambled_and_indices(
    draw: Any,
) -> tuple[int, list[ShapeT], list[ShapeT], list[int]]:
    code, expected, indices_of_scrambled = draw(code_shapes_and_indices())
    scrambled = list(expected)
    point_strat: SearchStrategy[Any]
    if code in shp._HasZ_shapeTypes | shp.PointZ_shapeTypes:
        point_strat = tuples(xs, ys)
    elif code in shp._HasM_shapeTypes | shp.PointM_shapeTypes:
        point_strat = tuples(xs, ys, ms)
    else:
        point_strat = tuples(xs, ys, zs, ms)

    for i in indices_of_scrambled:
        shape = scrambled[i]
        oid_ = draw(oid)
        if shape.shapeType == shp.NULL:
            scrambled[i] = shp.NullShape(oid=oid_)
            continue
        scrambled[i] = _scramble(
            draw, shape, oid=oid_, code=code, point_strat=point_strat
        )

    return code, expected, scrambled, indices_of_scrambled


@pytest.mark.hypothesis
@given(expected_shapes_scrambled_and_indices=expected_shapes_scrambled_and_indices())
def _test_shapes_scrambler(
    expected_shapes_scrambled_and_indices: tuple[
        int, list[ShapeT], list[ShapeT], list[int]
    ],
) -> None:
    code, ex, scr, indices = expected_shapes_scrambled_and_indices
    if not indices:
        return
    for i in indices:
        s1, s2 = ex[i], scr[i]
        assert len(s1.points) == len(s2.points)
        assert len(s1.parts) == len(s2.parts)
        if s1.shapeType == 0:
            continue
        if s1.shapeType == 31:
            assert len(s1.partTypes) == len(s2.partTypes)
        assert s1.content_length_B == s2.content_length_B


def _assert_actual_matches_expected_shapes(
    actual_shapes: Iterable[ShapeT | None],
    expected_shapes: Iterable[ShapeT],
    code_ex: int,
) -> None:
    fill_val = "Different lengths!"
    for actual, expected in itertools.zip_longest(
        actual_shapes, expected_shapes, fillvalue=fill_val
    ):
        if isinstance(actual, str) or isinstance(expected, str):
            assert False, f"Different numbers of shapes. Last: {actual=}, {expected=}"
        if actual is None:
            assert expected is None
        expected_shape_type_name = shape_codes_names_and_strategies[code_ex][0]
        assert actual.shapeTypeName in (
            "NULL",
            expected_shape_type_name.upper(),
        )
        assert (
            repr(actual)
            .lower()
            .startswith(
                (expected_shape_type_name.replace(" ", "").lower(), "nullshape")
            )
        )
        assert isinstance(
            actual, (shp.SHAPE_CLASS_FROM_SHAPETYPE[code_ex], shp.NullShape)
        )
        assert actual.points_3D == expected.points_3D
        # Don't assert actual.oid == expected.oid it's defined by
        # actual.oid indicates the order actual was written in, expected.oid
        # is not currently encoded (as we'd have to resort the entire Shapefile after each shape)
        assert actual.parts == expected.parts, (
            f"{type(actual.parts)=}, {type(expected.parts)=}"
        )

        if m := getattr(expected, "m", None):
            assert actual.m == m, f"{type(actual.m)=}, expected {type(m)=}"
        else:
            assert not hasattr(actual, "m")

        if z := getattr(expected, "z", None):
            assert actual.z == z, f"{type(actual.z)=}, expected {type(z)=}"
        else:
            assert not hasattr(actual, "z")

        if partTypes := getattr(expected, "partTypes", None):
            assert actual.partTypes == partTypes, (
                f"{type(actual.partTypes)=}, expected {type(partTypes)=}"
            )
        else:
            assert not hasattr(actual, "partTypes")


def _assert_reader_matches_expected_shapes(
    r: shp.Reader | shp.ShpReader,
    code_ex: int,
    expected_shapes: Iterable[ShapeT],
) -> None:
    assert r.shapeType in (code_ex, shp.NULL)
    _assert_actual_matches_expected_shapes(r.shapes(), expected_shapes, code_ex)


@pytest.mark.hypothesis
@given(codes_and_shapes=codes_and_shapes)
def test_shp_reader_writer_roundtrip(
    codes_and_shapes: tuple[int, list[ShapeT]],
) -> None:

    code_ex, expected_shapes = codes_and_shapes
    stream = io.BytesIO()

    with shp.ShpWriter(shp=stream, shapeType=code_ex, strict=True) as w:
        for shape in expected_shapes:
            w.shape(shape)

    with shp.ShpReader(shp=stream, strict=True) as r:
        _assert_reader_matches_expected_shapes(r, code_ex, expected_shapes)


@pytest.mark.hypothesis
@given(expected_shapes_scrambled_and_indices=expected_shapes_scrambled_and_indices())
def test_shp_writer_overwriting_records_roundtrip(
    expected_shapes_scrambled_and_indices: tuple[
        int, list[ShapeT], list[ShapeT], list[int]
    ],
) -> None:

    code, expected, scrambled, overwrite_indices = expected_shapes_scrambled_and_indices

    stream = io.BytesIO()
    offsets_and_content_lengths = []

    w = shp.ShpWriter(shp=stream, strict=True)
    for shape in scrambled:
        offsets_and_content_length = w.shape(shape)
        offsets_and_content_lengths.append(offsets_and_content_length)

    for i in overwrite_indices:
        offset, content_length = offsets_and_content_lengths[i]
        new_shape = expected[i]
        w.overwrite_same_sized_shape(
            new_shape, index=i, offset=offset, existing_content_length=content_length
        )
    w.close()

    with shp.ShpReader(shp=stream, strict=True) as r:
        _assert_reader_matches_expected_shapes(r, code, expected)


@pytest.mark.hypothesis
@given(expected_shapes_scrambled_and_indices=expected_shapes_scrambled_and_indices())
def test_shp_editor_overwriting_same_sized_records_roundtrip(
    expected_shapes_scrambled_and_indices: tuple[
        int, list[ShapeT], list[ShapeT], list[int]
    ],
) -> None:

    code, expected, scrambled, overwrite_indices = expected_shapes_scrambled_and_indices

    stream = io.BytesIO()

    w = shp.ShpEditor(shp=stream, strict=True)
    for shape in scrambled:
        w.append_shape(shape)

    for i in overwrite_indices:
        w.overwrite_same_sized_shape(expected[i], index=i)

    _assert_reader_matches_expected_shapes(w.shp_reader, code, expected)

    w.close()


@pytest.mark.hypothesis
@given(code_shapes_and_index=code_shapes_and_index())
def test_shp_editor_truncating(
    code_shapes_and_index: tuple[int, list[ShapeT], int],
) -> None:

    code, shapes, i = code_shapes_and_index
    expected = shapes[:i]

    stream = io.BytesIO()

    with shp.ShpWriter(shp=stream, strict=True) as w:
        for shape in shapes:
            w.shape(shape)

    with shp.ShpEditor(shp=stream, strict=True) as e:
        e.truncate(index=i, offset=None, _update_b_z_and_mboxes=False)

    with shp.ShpReader(shp=stream, strict=True) as r:
        _assert_reader_matches_expected_shapes(r, code, expected)


def _calculate_expected(
    original_shapes: list[ShapeT],
    insertions: list[tuple[int, list[ShapeT]]],
    deletions: set[int],
) -> Iterator[ShapeT]:

    # insertions might contain repeated indices
    collated_insertions: dict[int, list[ShapeT]] = collections.defaultdict(list)
    for i, shapes in insertions:
        if isinstance(shapes, shp.Shape):
            collated_insertions[i].append(cast(ShapeT, shapes))
        else:
            collated_insertions[i].extend(shapes)

    for i, shape in enumerate(original_shapes):
        yield from collated_insertions[i]
        if i in deletions:
            continue
        yield shape


@pytest.mark.hypothesis
@given(code_shapes_insertions_and_deletions=code_shapes_insertions_and_deletions())
def test_shp_editor_iter_modified_shapes(
    code_shapes_insertions_and_deletions: tuple[
        int, list[ShapeT], list[tuple[int, list[ShapeT]]], set[int]
    ],
) -> None:

    code, original_shapes, insertions, deletions = code_shapes_insertions_and_deletions

    expected = _calculate_expected(original_shapes, insertions, deletions)

    original_stream = io.BytesIO()

    with shp.ShpWriter(shp=original_stream, strict=True) as w:
        for shape in original_shapes:
            w.shape(shape)

    with shp.ShpEditor(shp=original_stream, strict=True) as e:
        actual = list(
            e._iter_modified_shapes(insertions=insertions, deletions=deletions)
        )

    _assert_actual_matches_expected_shapes(actual, expected, code)


@pytest.mark.hypothesis
@given(code_shapes_insertions_and_deletions=code_shapes_insertions_and_deletions())
def test_shp_editor_copy_shapes_with_modifications_to(
    code_shapes_insertions_and_deletions: tuple[
        int, list[ShapeT], list[tuple[int, list[ShapeT]]], set[int]
    ],
) -> None:

    code, original_shapes, insertions, deletions = code_shapes_insertions_and_deletions

    expected = _calculate_expected(original_shapes, insertions, deletions)

    original_stream = io.BytesIO()

    with shp.ShpWriter(shp=original_stream, strict=True) as w:
        for shape in original_shapes:
            w.shape(shape)

    new_stream = io.BytesIO()

    with shp.ShpEditor(shp=original_stream, strict=True) as e:
        e._copy_shapes_with_modifications_to(
            new_stream, insertions=insertions, deletions=deletions
        )

    with shp.ShpReader(shp=new_stream, strict=True) as r:
        _assert_reader_matches_expected_shapes(r, code, expected)


@pytest.mark.hypothesis
@given(code_shapes_insertions_and_deletions=code_shapes_insertions_and_deletions())
def test_shp_editor_update(
    code_shapes_insertions_and_deletions: tuple[
        int, list[ShapeT], list[tuple[int, list[ShapeT]]], set[int]
    ],
) -> None:

    code, original_shapes, insertions, deletions = code_shapes_insertions_and_deletions

    expected = _calculate_expected(original_shapes, insertions, deletions)

    original_stream = io.BytesIO()

    with shp.ShpWriter(shp=original_stream, strict=True) as w:
        for shape in original_shapes:
            w.shape(shape)

    with shp.ShpEditor(shp=original_stream, strict=True) as e:
        e.update(insertions=insertions, deletions=deletions)

        _assert_reader_matches_expected_shapes(e.shp_reader, code, expected)


@pytest.mark.hypothesis
@given(code_shapes_and_indices=code_shapes_and_indices())
def test_shp_editor_delete(
    code_shapes_and_indices: tuple[int, list[ShapeT], set[int]],
) -> None:

    code, original_shapes, deletions = code_shapes_and_indices

    expected = (s for i, s in enumerate(original_shapes) if i not in deletions)

    original_stream = io.BytesIO()

    with shp.ShpWriter(shp=original_stream, strict=True) as w:
        for shape in original_shapes:
            w.shape(shape)

    with shp.ShpEditor(shp=original_stream, strict=True) as e:
        e.delete(indices=deletions)

        _assert_reader_matches_expected_shapes(e.shp_reader, code, expected)


@pytest.mark.hypothesis
@given(code_shapes_and_insertion=code_shapes_and_insertion())
def test_shp_editor_insert(
    code_shapes_and_insertion: tuple[int, list[ShapeT], tuple[int, list[ShapeT]]],
) -> None:

    code, original_shapes, insertion = code_shapes_and_insertion

    expected = list(_calculate_expected(original_shapes, [insertion], set()))

    original_stream = io.BytesIO()

    with shp.ShpWriter(shp=original_stream, strict=True) as w:
        for shape in original_shapes:
            w.shape(shape)

    with shp.ShpEditor(shp=original_stream, strict=True) as e:
        i, shapes = insertion
        e.insert(index=i, shapes=shapes)

        _assert_reader_matches_expected_shapes(e.shp_reader, code, expected)


@pytest.mark.hypothesis
@given(
    expected_shapes_indices_replacements_and_originals=expected_shapes_indices_replacements_and_originals()
)
def test_shp_editor_overwrite(
    expected_shapes_indices_replacements_and_originals: tuple[
        int, list[ShapeT], list[int], list[ShapeT], list[ShapeT]
    ],
) -> None:

    code, expected, indices, replacements, originals = (
        expected_shapes_indices_replacements_and_originals
    )

    stream = io.BytesIO()

    with shp.ShpWriter(shp=stream, strict=True) as w:
        for shape in originals:
            w.shape(shape)

    with shp.ShpEditor(shp=stream, strict=True) as e:
        e.overwrite(replacements=zip(indices, replacements))

        _assert_reader_matches_expected_shapes(e.shp_reader, code, expected)


@pytest.mark.hypothesis
@given(expected_shapes_scrambled_and_indices=expected_shapes_scrambled_and_indices())
def test_shp_editor_overwrite_fast_shapes_same_size(
    expected_shapes_scrambled_and_indices: tuple[
        int, list[ShapeT], list[ShapeT], list[int]
    ],
) -> None:
    code, expected, scrambled, overwrite_indices = expected_shapes_scrambled_and_indices

    stream = io.BytesIO()

    with shp.ShpEditor(shp=stream, strict=True) as e:
        for shape in scrambled:
            e.append_shape(shape)

        e.overwrite(replacements=((i, expected[i]) for i in overwrite_indices))

        _assert_reader_matches_expected_shapes(e.shp_reader, code, expected)


@pytest.mark.hypothesis
@given(codes_and_shapes=codes_and_shapes)
def test_shx_reader_writer_roundtrip(
    codes_and_shapes: tuple[int, list[ShapeT]],
) -> None:
    code_ex, expected_shapes = codes_and_shapes

    sizes_B = []
    offsets_B = []
    offset_B = 100  # "Thus, the offset for the first record in the
    #  main file is 50 (16bw), given the 100-byte header. "
    shp_stream = io.BytesIO()
    shx_stream = io.BytesIO()
    with shp.ShpWriter(shp=shp_stream, shapeType=code_ex, strict=True) as shp_w:
        with shp.ShxWriter(shx=shx_stream, shp_writer=shp_w, strict=True) as shx_w:
            for shape in expected_shapes:
                offset_B, size_B = shp_w.shape(shape)
                sizes_B.append(size_B)
                offsets_B.append(offset_B)
                shx_w._shx_record(offset_B, size_B)

    with shp.ShxReader(shx=shx_stream, suppress_lazy_deletion_warning=False) as r:
        assert r.numShapes == len(expected_shapes)
        assert r.offsets == offsets_B
        assert r.shape_lengths_B == sizes_B


DBF_FIELD_TYPES = {
    "C": {},
    "N": {
        "max_decimal": 20,
        "max_length": 22,
    },  # max length=23 to avoid error due to precision limit, e.g.:
    "F": {
        "max_decimal": 20,
        "max_length": 22,
    },  # hypothesis.errors.InvalidArgument: max_value=100000000000000000000000
    # cannot be exactly represented as a float of
    # width 64 - use max_value=1e+23 instead.
    "L": {"max_length": 1},
    "D": {"min_length": 8, "max_length": 8},
}


ENCODINGS = [
    "ascii",
    "latin1",
    "utf-8",
    "utf-16-be",
    "utf-16-le",
    "utf-32-le",
    "cp1140",
]
POSSIBLY_NONINJECTIVE_CODECS = frozenset(
    {
        "big5",
        "big5hkscs",
        "cp932",
        "cp949",
        "cp950",
        "euc_jp",
        "euc_jis_2004",
        "euc_kr",
        "gb2312",
        "gbk",
        "gb18030",
        "hz",
        "iso2022_jp",
        "iso2022_jp_ext",
        "iso2022_jp_1",
        "iso2022_jp_2",
        "iso2022_jp_3",
        "iso2022_jp_2004",
        "iso2022_kr",
        "shift_jis",
        "shift_jis_2004",
    }
)


@functools.cache
def _exclude_chars() -> dict[str, list[str]]:

    exclude_chars: dict[str, list[str]] = {}  # "iso2022" : ["\x1b"]}
    """
    Not sure if bug in hypothesis generation, in core library, or just the way it is:

    Python taking a short cut with Control characters in ISO_2022 stateful codecs
    Python 3.13.14 (main, Jul 18 2026, 17:02:37) [Clang 22.1.3 ] on linux
    Type "help", "copyright", "credits" or "license" for more information.
    >>> enc="iso2022_jp_1"
    >>> s="\x1b"
    >>> b=s.encode(enc)
    >>> b
    b'\x1b'
    >>> b.decode(enc)
    Traceback (most recent call last):
    File "<python-input-4>", line 1, in <module>
        b.decode(enc)
        ~~~~~~~~^^^^^
    UnicodeDecodeError: 'iso2022_jp_1' codec can't decode byte 0x1b in position 0: incomplete multibyte sequence
    decoding with 'iso2022_jp_1' codec failed

    Non injective encodings (dealt with below)
    >>> enc="cp950"
    >>> "•".encode(enc)
    b'\xa1E'
    >>> b=_
    >>> b.decode(enc)
    '‧'
    >>> s = _
    >>> s.encode(enc)
    b'\xa1E'

    """

    from encodings.aliases import aliases

    for enc in aliases.values():
        if enc in exclude_chars:
            continue

        # Weed out: base64_codec, bz2_codec, hex_codec,
        # quopri_codec, rot_13, uu_codec & zlib_codec
        try:
            "".encode(enc)
        except (UnicodeEncodeError, LookupError):
            continue

        exclude_chars[enc] = []

        if enc not in POSSIBLY_NONINJECTIVE_CODECS:
            continue

        # find collisions of non-injective codecs
        # Iterate over BMP
        for code_point in range(0x10000):
            char = chr(code_point)
            try:
                b = char.encode(enc)
            except (UnicodeEncodeError, LookupError):
                exclude_chars[enc].append(char)
                continue

            decoded = None
            try:
                decoded = b.decode(enc)
            except (UnicodeDecodeError, LookupError):
                exclude_chars[enc].append(char)
                continue

            if decoded != char:
                exclude_chars[enc].append(char)

    return exclude_chars


# assert set(_encodings()) == {'utf_16_le', 'iso8859_7', 'cp437', 'iso2022_jp_3', 'shift_jis', 'cp775', 'cp1140',
# 'cp861', 'iso8859_11', 'iso8859_9', 'euc_jp', 'utf_16', 'cp950', 'mac_cyrillic', 'mac_turkish', 'iso2022_jp_1', 'iso8859_10',
# 'iso2022_jp_2004', 'cp866', 'mac_greek', 'hz', 'cp1257', 'cp037', 'cp863', 'iso8859_4', 'utf_16_be', 'gb18030', 'cp1250',
# 'cp850', 'iso8859_5', 'shift_jisx0213', 'iso8859_8', 'cp273', 'euc_jisx0213', 'cp932', 'cp862', 'tis_620', 'cp1125', 'koi8_r',
# 'cp874', 'cp1026', 'cp1252', 'cp858', 'cp865', 'gb2312', 'iso8859_15', 'cp857', 'cp860', 'iso2022_jp', 'iso2022_jp_ext',
# 'ascii', 'cp1254', 'cp424', 'cp855', 'hp_roman8', 'mac_latin2', 'euc_jis_2004', 'euc_kr', 'cp1256', 'shift_jis_2004',
# 'utf_32_le', 'gbk', 'cp869', 'iso8859_13', 'iso8859_3', 'big5', 'cp1258', 'cp1253', 'latin_1', 'cp864', 'utf_8',
# 'iso2022_kr', 'cp1251', 'cp1255', 'mac_iceland', 'kz1048', 'iso8859_14', 'utf_32_be', 'ptcp154', 'iso8859_6', 'mac_roman',
# 'utf_32', 'iso2022_jp_2', 'iso8859_16', 'mbcs', 'cp500', 'iso8859_2', 'cp949', 'cp852', 'utf_7', 'big5hkscs', 'johab'}


def strings_of_supported_code_points(
    encoding: str, min_size: int = 1, max_size: int = 10
) -> SearchStrategy[str]:

    return text(
        alphabet=characters(
            codec=encoding,
            # https://en.wikipedia.org/wiki/Unicode_character_property#General_Category
            exclude_categories=["Cs", "Co", "Cn"],  # Cs - surrogates
            exclude_characters=_exclude_chars().get(encoding, []),
        ),
        min_size=min_size,
        max_size=max_size,
    )


encodings = sampled_from(list(_exclude_chars()))  # if IN_CI else ENCODINGS)

T = TypeVar("T")


class FieldsKwargs(TypedDict):
    name: str
    field_type: Literal["C", "D", "F", "L", "M", "N"]
    size: int
    decimal: int


@composite
def _dbf_fields_strategy(draw: Any, encoding: str) -> FieldsKwargs:
    field_type, bounds_dict = draw(sampled_from(list(DBF_FIELD_TYPES.items())))

    name = draw(strings_of_supported_code_points(encoding))

    max_length = bounds_dict.get("max_length", 254)
    min_length = bounds_dict.get("min_length", 1)
    if field_type in {"C", "M"}:
        # Make sure field is big enough to store any BOM
        # used by non-endianness specified codecs
        # (e.g. utf-16 and utf-32)
        min_length = max(min_length, len("".encode(encoding)))
        max_length = max(max_length, min_length)
    max_decimal = bounds_dict.get("max_decimal", 0)
    size = draw(integers(min_value=min_length, max_value=max_length))
    decimal = draw(integers(min_value=0, max_value=max(0, min(size - 3, max_decimal))))

    return {"name": name, "field_type": field_type, "size": size, "decimal": decimal}


@composite
def encodings_and_dbf_fields(draw: Any) -> tuple[str, FieldsKwargs]:
    encoding = draw(encodings)
    fields_strategy = _dbf_fields_strategy(encoding)
    field = draw(fields_strategy)
    return encoding, field


def _get_fields_w_context(
    fields: list[FieldsKwargs], codec: str, strict: bool = False
) -> tuple[contextlib.AbstractContextManager[Any], bool]:
    for field_dict in fields:
        name = field_dict["name"]
        if (
            len(name.encode(codec)) > 10
            or "\x00" in name
            or (" " in name and not strict)
        ):
            if strict:
                return pytest.raises(shp.DbfStringDataLoss), True
            return pytest.warns(shp.PossibleDataLoss), False
    return contextlib.nullcontext(), False


def _get_fields_r_context(codec: str) -> contextlib.AbstractContextManager[Any]:
    # In utf-16-le and utf-32-le, many low code points encode
    # to code units ending in null bytes, causing warnings in field
    # names (which use trailing null bytes for padding).
    normalised = codec.lower().replace("-", "").replace("_", "")
    if any(
        normalised.startswith(prefix) for prefix in ["utf16", "utf32"]
    ) and not codec.lower().endswith("-be"):
        return ignore_warnings(shp.PossibleDataLoss)
    return contextlib.nullcontext()


@pytest.mark.hypothesis
@pytest.mark.hypothesis_dbf
@settings(suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
@given(encoding_and_dbf_field=encodings_and_dbf_fields())
def test_dbf_Field_roundtrips(encoding_and_dbf_field: tuple[str, FieldsKwargs]) -> None:

    encoding, field_kwargs = encoding_and_dbf_field

    w_context, error_expected = _get_fields_w_context(
        [field_kwargs], encoding, strict=True
    )

    with w_context:
        expected = shp.Field.from_unchecked(
            encoding=encoding,
            strict=True,
            **field_kwargs,
        )
        encoded = expected.encode_field_descriptor(encoding=encoding, strict=True)
    if error_expected:
        return
    stream = io.BytesIO()
    stream.write(encoded)
    stream.seek(0)

    with _get_fields_r_context(encoding):
        actual = shp.Field.from_byte_stream(
            stream,
            encoding=encoding,
        )

    assert isinstance(actual, shp.Field)
    assert actual.name == expected.name
    assert actual[1:] == expected[1:]


ascii_printable = string.ascii_letters + string.digits + string.punctuation + " "


def date_to_str(d: date) -> str:
    return d.strftime("%Y%m%d").zfill(8)


RecordSearchStrategy = (
    SearchStrategy[str]
    | SearchStrategy[int]
    | SearchStrategy[float]
    | SearchStrategy[bool | None]
    | SearchStrategy[str | date]
)


def record_value_strat_for_field(
    name: str, field_type: str, size: int, decimal: int, encoding: str
) -> RecordSearchStrategy:

    if field_type == "C":
        return strings_of_supported_code_points(encoding, 0, size)
    if field_type in {"N", "F"}:
        int_digits = size if decimal == 0 else size - decimal - 1
        min_int = -(10 ** (int_digits - 1) - 1)
        max_int = 10**int_digits - 1

        if decimal == 0:
            return integers(min_value=min_int, max_value=max_int)

        # Max finite float (f64): 2**1023 * (2 - 2**(-52))
        return floats(
            min_value=min_int - 1,
            max_value=max_int + 1,
            exclude_min=True,
            exclude_max=True,
        )
    if field_type == "L":
        return sampled_from([True, False, None])
    if field_type == "D":
        return one_of(dates(), dates().map(date_to_str))

    raise ValueError(f"Unsupported: {field_type=}")


def _dbf_encoding_fields_and_record_strategy(
    draw: Any,
    max_fields: int = 10,  # In DbfWriter.__init__, max_num_fields: int = 2046,
) -> tuple[str, list[FieldsKwargs], SearchStrategy[tuple[RecordSearchStrategy, ...]]]:

    encoding = draw(encodings)

    fields = draw(
        lists(_dbf_fields_strategy(encoding), min_size=1, max_size=max_fields)
    )

    record_strategy = tuples(
        *(record_value_strat_for_field(encoding=encoding, **field) for field in fields)
    )

    return encoding, fields, record_strategy


RecVal = int | float | date | bool | str
Rec = tuple[RecVal, ...]


@composite
def dbf_encoding_fields_and_records(
    draw: Any,
    max_fields: int = 10,  # In DbfWriter.__init__, max_num_fields: int = 2046,
    max_records: int = 20,
) -> tuple[str, list[FieldsKwargs], list[Rec], list[bool]]:

    encoding, fields, record_strategy = _dbf_encoding_fields_and_record_strategy(
        draw, max_fields
    )
    N = draw(integers(min_value=0, max_value=max_records))
    records = draw(lists(record_strategy, min_size=N, max_size=N))
    del_flags = draw(lists(booleans(), min_size=N, max_size=N))

    return encoding, fields, records, del_flags


def _assert_reader_matches_expected_fields(
    r: Any,
    expected_fields: list[FieldsKwargs],
    writer_strict: bool,
) -> None:
    assert len(expected_fields) == len(r.data_fields), (
        f"{expected_fields=}, {r.data_fields=}"
    )

    for f_r, f_w in zip(r.data_fields, expected_fields):
        expected_name = f_w["name"]
        if not writer_strict:
            expected_name = expected_name.replace(" ", "_")
        expected_name = expected_name.rstrip("\x00")
        assert expected_name.startswith(f_r.name), f"{expected_name=}, {f_r.name=}"
        actual_field_dict = f_r._asdict()
        for k in ("field_type", "size", "decimal"):
            assert actual_field_dict[k] == f_w[k], (
                f"{k=}, {actual_field_dict[k]=}, {f_w[k]=}"
            )


def _assert_actual_matches_expected_records(
    actual_records: Iterable[shp._Record | None],
    expected_records: Iterable[tuple[bool, Rec]],
    actual_fields: Iterable[FieldsKwargs],
) -> None:
    for (del_flag, exp_rec), actual_rec in zip(expected_records, actual_records):
        if del_flag:
            if actual_rec is None:
                continue
            assert actual_rec.deletion_flag == b"*"
        else:
            assert actual_rec is not None
            assert actual_rec.deletion_flag == b" "
        for expected, actual, field in itertools.zip_longest(
            exp_rec, actual_rec, actual_fields
        ):
            field_type = field["field_type"]
            decimal = field["decimal"]
            if field_type == "D":
                if isinstance(expected, date):
                    expected = date_to_str(expected)
                if isinstance(actual, date):
                    actual = date_to_str(actual)
            elif field_type in ("N", "F") and decimal >= 1:
                expected = float(format(expected, f".{decimal}f"))
            assert actual == expected, (
                f"{actual=}, {expected=}, {field_type=}, {type(actual)=}, {type(expected)=}"
            )


def _assert_reader_matches_expected_records(
    r: Any,
    actual_fields: list[FieldsKwargs],
    written_records: list[tuple[bool, Rec]],
) -> None:
    actual_records = r.records(include_deleted=True)
    assert len(written_records) == len(actual_records), (
        f"{written_records=}, {actual_records=}"
    )
    _assert_actual_matches_expected_records(
        actual_records, written_records, actual_fields
    )


def _write_records_to_strict(
    w: Any,
    field_indices: Container[int],
    records: Iterable[Rec],
    del_flags: Iterable[bool],
) -> Iterator[Rec | None]:

    for del_flag, record in zip(del_flags, records):
        rec = tuple(val for i, val in enumerate(record) if i in field_indices)
        try:
            w._record(rec, set_deletion_flag=del_flag)
        except shp.DbfStringDataLoss:
            yield None
        else:
            yield rec


def _write_fields_and_records_to_strict(
    w: Any,
    fields: list[FieldsKwargs],
    records: list[Rec],
    del_flags: list[bool],
) -> tuple[list[FieldsKwargs], list[tuple[bool, Rec]]] | tuple[None, None]:

    field_indices, written_fields = set(), []

    for i, field in enumerate(fields):
        try:
            w.field(**field)
        except shp.DbfStringDataLoss:
            pass
        else:
            field_indices.add(i)
            written_fields.append(field)

    if not field_indices:
        return None, None

    written_records = [
        (del_flag, result)
        for del_flag, result in zip(
            del_flags, _write_records_to_strict(w, field_indices, records, del_flags)
        )
        if result is not None
    ]

    return written_fields, written_records


@pytest.mark.hypothesis
@pytest.mark.hypothesis_dbf
@settings(suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
@given(
    codec_fields_and_records=dbf_encoding_fields_and_records(),
    version=integers(min_value=0, max_value=255),
    # Num years from 1900 must pack into one uint 8
    last_updated=dates(min_value=date(1900, 1, 1), max_value=date(2155, 12, 31)),
)
def test_dbf_reader_writer_roundtrip(
    codec_fields_and_records: tuple[str, list[FieldsKwargs], list[Rec], list[bool]],
    version: int,
    last_updated: date,
) -> None:
    codec, fields, records, del_flags = codec_fields_and_records
    stream = io.BytesIO()

    # pytest.raises and pytest.warns can obscure other
    # exceptions inside them, when iterating on the test code
    w = shp.DbfWriter(
        dbf=stream,
        encoding=codec,
        strict=True,
        version=version,
        last_updated=last_updated,
    )

    written_fields, written_records = _write_fields_and_records_to_strict(
        w,
        fields,
        records,
        del_flags,
    )

    if not written_fields or written_records is None:
        return

    w.close()

    with (
        _get_fields_r_context(codec),
        shp.DbfReader(dbf=stream, encoding=codec, strict=True) as r,
    ):
        assert r.version == version
        assert r.last_updated == last_updated
        _assert_reader_matches_expected_fields(r, written_fields, True)
        _assert_reader_matches_expected_records(r, written_fields, written_records)

        expected_undeleted_records = [
            (del_flag, rec) for (del_flag, rec) in written_records if not del_flag
        ]

        actual_undeleted_records = []
        for n in range(len(written_records)):
            rec = r.undeleted_record(n)
            if rec is None:
                break
            actual_undeleted_records.append(rec)

        assert len(expected_undeleted_records) == len(actual_undeleted_records), (
            f"{expected_undeleted_records=}, {actual_undeleted_records=}"
        )
        _assert_actual_matches_expected_records(
            actual_undeleted_records, expected_undeleted_records, written_fields
        )


@composite
def codes_codecs_fields_shapes_and_records(
    draw: Any,
) -> tuple[int, str, list[FieldsKwargs], list[ShapeT], list[Rec], list[bool]]:
    code, shapes = draw(codes_and_shapes)
    encoding, fields, records_strategy = _dbf_encoding_fields_and_record_strategy(
        draw, max_fields=10
    )
    N = len(shapes)
    records = draw(lists(records_strategy, min_size=N, max_size=N))
    del_flags = draw(lists(booleans(), min_size=N, max_size=N))

    return code, encoding, fields, shapes, records, del_flags


@pytest.mark.hypothesis
@pytest.mark.hypothesis_dbf
@settings(suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
@given(codes_codecs_fields_shapes_and_records=codes_codecs_fields_shapes_and_records())
def test_shapefile_writer_reader_iterShapeRecords(
    codes_codecs_fields_shapes_and_records: tuple[
        int, str, list[FieldsKwargs], list[ShapeT], list[Rec], list[bool]
    ],
) -> None:

    code_ex, encoding, fields, shapes, records, del_flags = (
        codes_codecs_fields_shapes_and_records
    )
    streams = {
        "shp": io.BytesIO(),
        "shx": io.BytesIO(),
        "dbf": io.BytesIO(),
    }
    w = shp.Writer(shapeType=code_ex, encoding=encoding, strict=True, **streams)  # type: ignore[arg-type]

    written_shapes = []
    # expected = excluding shapes whose record's del_flag is marked
    expected_shapes = []
    expected_records = []

    written_fields, written_records = _write_fields_and_records_to_strict(
        w.dbf_writer,  # Until we implement Writer._record with set_deletion_flag
        fields,
        records,
        del_flags,
    )

    if not written_fields or written_records is None:
        try:
            w.close()
        except shp.dbfFileException:
            pass
        return

    for shape, (del_flag, written_record) in zip(shapes, written_records):
        w.shape(shape)  # Always write the shape, so we can test if they're skipped
        written_shapes.append(shape)
        if not del_flag:
            expected_shapes.append(shape)
            expected_records.append((del_flag, written_record))

    w.close()

    with (
        _get_fields_r_context(encoding),
        shp.Reader(encoding=encoding, strict=True, **streams) as r,  # type: ignore[arg-type]
    ):
        _assert_reader_matches_expected_fields(r, written_fields, True)

        _assert_reader_matches_expected_records(r, written_fields, written_records)
        _assert_reader_matches_expected_shapes(r, code_ex, written_shapes)

        actual_shapes = []
        actual_records = []
        for shape_rec in r.iterShapeRecords(skip_shaperecs_with_del_flag_marked=True):
            actual_shapes.append(shape_rec.shape)
            actual_records.append(shape_rec.record)

        _assert_actual_matches_expected_shapes(actual_shapes, expected_shapes, code_ex)
        _assert_actual_matches_expected_records(
            actual_records, expected_records, written_fields
        )


@composite
def string_and_length_to_truncate_encoding_to(
    draw: Any,
    encoding: str = "utf8",
    min_size: int = 0,
    max_size: int = 70,
) -> tuple[str, int]:
    s = draw(
        text(alphabet=characters(codec="utf8"), min_size=min_size, max_size=max_size)
    )
    i = draw(integers(min_value=0, max_value=len(s)))
    return s, i


@pytest.mark.hypothesis
@pytest.mark.hypothesis_dbf
@given(s_and_size=string_and_length_to_truncate_encoding_to())
def test_truncate_utf8_str_encoding(s_and_size: tuple[str, int]) -> None:
    s, size = s_and_size
    encoded = s.encode("utf8")
    truncated_bytes, truncated_str = shp._truncate_utf8_str_encoding(s, encoded, size)
    assert len(truncated_bytes) <= size
    assert encoded.startswith(truncated_bytes)
    assert s.startswith(truncated_str)


@composite
def codes_codecs_fields_shapes_and_records_plus_splits(
    draw: Any,
) -> tuple[
    int,
    str,
    list[FieldsKwargs],
    list[ShapeT],
    list[Rec],
    list[bool],
    list[int],
    list[int],
]:
    code, encoding, fields, shapes, records, del_flags = draw(
        codes_codecs_fields_shapes_and_records()
    )
    num_fields = len(fields)
    N = len(shapes)
    field_splits = draw(indices(seq_length=num_fields))
    shape_rec_splits = draw(indices(min_value=1, seq_length=N))

    return (
        code,
        encoding,
        fields,
        shapes,
        records,
        del_flags,
        field_splits,
        shape_rec_splits,
    )


@pytest.mark.hypothesis
@pytest.mark.hypothesis_dbf
@settings(suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
@given(
    codes_codecs_fields_shapes_and_records_and_splits=codes_codecs_fields_shapes_and_records_plus_splits()
)
def test_shapefile_multiple_writers_reader_iterShapeRecords(
    codes_codecs_fields_shapes_and_records_and_splits: tuple[
        int,
        str,
        list[FieldsKwargs],
        list[ShapeT],
        list[Rec],
        list[bool],
        list[int],
        list[int],
    ],
) -> None:
    (
        code_ex,
        encoding,
        fields,
        shapes,
        records,
        del_flags,
        field_splits,
        shape_rec_splits,
    ) = codes_codecs_fields_shapes_and_records_and_splits

    streams = {
        "shp": io.BytesIO(),
        "shx": io.BytesIO(),
        "dbf": io.BytesIO(),
    }

    w = None

    written_shapes = []
    written_records = []
    # expected = excluding shapes whose record's del_flag is marked
    expected_shapes = []
    expected_records = []
    written_fields = []
    written_field_indices = set()

    w = shp.Writer(
        shapeType=code_ex,
        encoding=encoding,
        strict=True,
        require_fields=False,
        **streams,  # type: ignore[arg-type]
    )

    with ignore_warnings(shp.PossibleDataLoss):
        for i, field in enumerate(fields):
            try:
                w.field(**field)
            except shp.DbfStringDataLoss:
                pass
            else:
                written_fields.append(field)
                written_field_indices.add(i)
            if i in field_splits:
                w.close()
                w = shp.Writer(
                    shapeType=code_ex,
                    encoding=encoding,
                    strict=True,
                    require_fields=False,
                    **streams,  # type: ignore[arg-type]
                )
        #

        if not written_fields:
            try:
                w.close()
            except shp.dbfFileException:
                pass
            return
        shapes_it, recs_it = iter(shapes), iter(records)
        N = len(shapes)

        for start, end in itertools.pairwise(
            itertools.chain([0], shape_rec_splits, [N])
        ):
            if start in shape_rec_splits:
                w.close()
                w = shp.Writer(
                    shapeType=code_ex,
                    encoding=encoding,
                    strict=True,
                    **streams,  # type: ignore[arg-type]
                )

            flags = del_flags[start:end]
            n = end - start
            for shape, del_flag, rec_result in itertools.islice(
                zip(
                    shapes_it,
                    flags,
                    _write_records_to_strict(
                        w.dbf_writer,
                        written_field_indices,
                        recs_it,
                        flags,
                    ),
                ),
                n,
            ):
                if rec_result is None:
                    continue
                written_records.append((del_flag, rec_result))

                w.shape(shape)  # Always write shapes, so we can test if they're skipped
                written_shapes.append(shape)
                if not del_flag:
                    expected_shapes.append(shape)
                    expected_records.append((del_flag, rec_result))
            #
        #
    #
    w.close()

    with (
        _get_fields_r_context(encoding),
        shp.Reader(encoding=encoding, strict=True, **streams) as r,  # type: ignore[arg-type]
    ):
        _assert_reader_matches_expected_fields(r, written_fields, True)

        _assert_reader_matches_expected_records(r, written_fields, written_records)
        _assert_reader_matches_expected_shapes(r, code_ex, written_shapes)

        actual_shapes = []
        actual_records = []
        for shape_rec in r.iterShapeRecords(skip_shaperecs_with_del_flag_marked=True):
            actual_shapes.append(shape_rec.shape)
            actual_records.append(shape_rec.record)

        _assert_actual_matches_expected_shapes(actual_shapes, expected_shapes, code_ex)
        _assert_actual_matches_expected_records(
            actual_records, expected_records, written_fields
        )
