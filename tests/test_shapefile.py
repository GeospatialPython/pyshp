"""
This module tests the functionality of shapefile.py.
"""

import codecs
import collections
import contextlib
import datetime
import io
import json
import logging
import math
import os.path
import shutil
import struct
from collections.abc import Sequence
from encodings.aliases import aliases
from pathlib import Path
from typing import Any, TypeVar
from unittest.mock import patch

# third party deps
import pytest

# The code under test
import shapefile

# helper functions
from .run_doctests import (
    REPLACE_REMOTE_URLS_WITH_LOCALHOST,
    _replace_remote_url_with_localhost,
)

shapefiles_dir = Path(__file__).parent / "shapefiles"

# define various test shape tuples of (type, points, parts indexes, and expected geo interface output)
geo_interface_tests = [
    (
        shapefile.POINT,  # point
        [(1, 1)],
        [],
        {"type": "Point", "coordinates": (1, 1)},
    ),
    (
        shapefile.MULTIPOINT,  # multipoint
        [(1, 1), (2, 1), (2, 2)],
        [],
        {"type": "MultiPoint", "coordinates": [(1, 1), (2, 1), (2, 2)]},
    ),
    (
        shapefile.POLYLINE,  # single linestring
        [(1, 1), (2, 1)],
        [0],
        {"type": "LineString", "coordinates": [(1, 1), (2, 1)]},
    ),
    (
        shapefile.POLYLINE,  # multi linestring
        [
            (1, 1),
            (2, 1),  # line 1
            (10, 10),
            (20, 10),
        ],  # line 2
        [0, 2],
        {
            "type": "MultiLineString",
            "coordinates": [
                [(1, 1), (2, 1)],  # line 1
                [(10, 10), (20, 10)],  # line 2
            ],
        },
    ),
    (
        shapefile.POLYGON,  # single polygon, no holes
        [
            (1, 1),
            (1, 9),
            (9, 9),
            (9, 1),
            (1, 1),  # exterior
        ],
        [0],
        {
            "type": "Polygon",
            "coordinates": [
                [(1, 1), (1, 9), (9, 9), (9, 1), (1, 1)],
            ],
        },
    ),
    (
        shapefile.POLYGON,  # single polygon, holes (ordered)
        [
            (1, 1),
            (1, 9),
            (9, 9),
            (9, 1),
            (1, 1),  # exterior
            (2, 2),
            (4, 2),
            (4, 4),
            (2, 4),
            (2, 2),  # hole 1
            (5, 5),
            (7, 5),
            (7, 7),
            (5, 7),
            (5, 5),  # hole 2
        ],
        [0, 5, 5 + 5],
        {
            "type": "Polygon",
            "coordinates": [
                [(1, 1), (1, 9), (9, 9), (9, 1), (1, 1)],  # exterior
                [(2, 2), (4, 2), (4, 4), (2, 4), (2, 2)],  # hole 1
                [(5, 5), (7, 5), (7, 7), (5, 7), (5, 5)],  # hole 2
            ],
        },
    ),
    (
        shapefile.POLYGON,  # single polygon, holes (unordered)
        [
            (2, 2),
            (4, 2),
            (4, 4),
            (2, 4),
            (2, 2),  # hole 1
            (1, 1),
            (1, 9),
            (9, 9),
            (9, 1),
            (1, 1),  # exterior
            (5, 5),
            (7, 5),
            (7, 7),
            (5, 7),
            (5, 5),  # hole 2
        ],
        [0, 5, 5 + 5],
        {
            "type": "Polygon",
            "coordinates": [
                [(1, 1), (1, 9), (9, 9), (9, 1), (1, 1)],  # exterior
                [(2, 2), (4, 2), (4, 4), (2, 4), (2, 2)],  # hole 1
                [(5, 5), (7, 5), (7, 7), (5, 7), (5, 5)],  # hole 2
            ],
        },
    ),
    (
        shapefile.POLYGON,  # multi polygon, no holes
        [
            (1, 1),
            (1, 9),
            (9, 9),
            (9, 1),
            (1, 1),  # exterior
            (11, 11),
            (11, 19),
            (19, 19),
            (19, 11),
            (11, 11),  # exterior
        ],
        [0, 5],
        {
            "type": "MultiPolygon",
            "coordinates": [
                [  # poly 1
                    [(1, 1), (1, 9), (9, 9), (9, 1), (1, 1)],
                ],
                [  # poly 2
                    [(11, 11), (11, 19), (19, 19), (19, 11), (11, 11)],
                ],
            ],
        },
    ),
    (
        shapefile.POLYGON,  # multi polygon, holes (unordered)
        [
            (1, 1),
            (1, 9),
            (9, 9),
            (9, 1),
            (1, 1),  # exterior 1
            (11, 11),
            (11, 19),
            (19, 19),
            (19, 11),
            (11, 11),  # exterior 2
            (12, 12),
            (14, 12),
            (14, 14),
            (12, 14),
            (12, 12),  # hole 2.1
            (15, 15),
            (17, 15),
            (17, 17),
            (15, 17),
            (15, 15),  # hole 2.2
            (2, 2),
            (4, 2),
            (4, 4),
            (2, 4),
            (2, 2),  # hole 1.1
            (5, 5),
            (7, 5),
            (7, 7),
            (5, 7),
            (5, 5),  # hole 1.2
        ],
        [0, 5, 10, 15, 20, 25],
        {
            "type": "MultiPolygon",
            "coordinates": [
                [  # poly 1
                    [(1, 1), (1, 9), (9, 9), (9, 1), (1, 1)],  # exterior
                    [(2, 2), (4, 2), (4, 4), (2, 4), (2, 2)],  # hole 1
                    [(5, 5), (7, 5), (7, 7), (5, 7), (5, 5)],  # hole 2
                ],
                [  # poly 2
                    [(11, 11), (11, 19), (19, 19), (19, 11), (11, 11)],  # exterior
                    [(12, 12), (14, 12), (14, 14), (12, 14), (12, 12)],  # hole 1
                    [(15, 15), (17, 15), (17, 17), (15, 17), (15, 15)],  # hole 2
                ],
            ],
        },
    ),
    (
        shapefile.POLYGON,  # multi polygon, nested exteriors with holes (unordered)
        [
            (1, 1),
            (1, 9),
            (9, 9),
            (9, 1),
            (1, 1),  # exterior 1
            (3, 3),
            (3, 7),
            (7, 7),
            (7, 3),
            (3, 3),  # exterior 2
            (4.5, 4.5),
            (4.5, 5.5),
            (5.5, 5.5),
            (5.5, 4.5),
            (4.5, 4.5),  # exterior 3
            (4, 4),
            (6, 4),
            (6, 6),
            (4, 6),
            (4, 4),  # hole 2.1
            (2, 2),
            (8, 2),
            (8, 8),
            (2, 8),
            (2, 2),  # hole 1.1
        ],
        [0, 5, 10, 15, 20],
        {
            "type": "MultiPolygon",
            "coordinates": [
                [  # poly 1
                    [(1, 1), (1, 9), (9, 9), (9, 1), (1, 1)],  # exterior 1
                    [(2, 2), (8, 2), (8, 8), (2, 8), (2, 2)],  # hole 1.1
                ],
                [  # poly 2
                    [(3, 3), (3, 7), (7, 7), (7, 3), (3, 3)],  # exterior 2
                    [(4, 4), (6, 4), (6, 6), (4, 6), (4, 4)],  # hole 2.1
                ],
                [  # poly 3
                    [
                        (4.5, 4.5),
                        (4.5, 5.5),
                        (5.5, 5.5),
                        (5.5, 4.5),
                        (4.5, 4.5),
                    ],  # exterior 3
                ],
            ],
        },
    ),
    (
        shapefile.POLYGON,  # multi polygon, nested exteriors with holes (unordered and tricky holes designed to throw off ring_sample() test)
        [
            (1, 1),
            (1, 9),
            (9, 9),
            (9, 1),
            (1, 1),  # exterior 1
            (3, 3),
            (3, 7),
            (7, 7),
            (7, 3),
            (3, 3),  # exterior 2
            (4.5, 4.5),
            (4.5, 5.5),
            (5.5, 5.5),
            (5.5, 4.5),
            (4.5, 4.5),  # exterior 3
            (4, 4),
            (4, 4),
            (6, 4),
            (6, 4),
            (6, 4),
            (6, 6),
            (4, 6),
            (4, 4),  # hole 2.1 (hole has duplicate coords)
            (2, 2),
            (3, 3),
            (4, 2),
            (8, 2),
            (8, 8),
            (4, 8),
            (2, 8),
            (2, 4),
            (
                2,
                2,
            ),  # hole 1.1 (hole coords form straight line and starts in concave orientation)
        ],
        [0, 5, 10, 15, 20 + 3],
        {
            "type": "MultiPolygon",
            "coordinates": [
                [  # poly 1
                    [(1, 1), (1, 9), (9, 9), (9, 1), (1, 1)],  # exterior 1
                    [
                        (2, 2),
                        (3, 3),
                        (4, 2),
                        (8, 2),
                        (8, 8),
                        (4, 8),
                        (2, 8),
                        (2, 4),
                        (2, 2),
                    ],  # hole 1.1
                ],
                [  # poly 2
                    [(3, 3), (3, 7), (7, 7), (7, 3), (3, 3)],  # exterior 2
                    [
                        (4, 4),
                        (4, 4),
                        (6, 4),
                        (6, 4),
                        (6, 4),
                        (6, 6),
                        (4, 6),
                        (4, 4),
                    ],  # hole 2.1
                ],
                [  # poly 3
                    [
                        (4.5, 4.5),
                        (4.5, 5.5),
                        (5.5, 5.5),
                        (5.5, 4.5),
                        (4.5, 4.5),
                    ],  # exterior 3
                ],
            ],
        },
    ),
    (
        shapefile.POLYGON,  # multi polygon, holes incl orphaned holes (unordered), should raise warning
        [
            (1, 1),
            (1, 9),
            (9, 9),
            (9, 1),
            (1, 1),  # exterior 1
            (11, 11),
            (11, 19),
            (19, 19),
            (19, 11),
            (11, 11),  # exterior 2
            (12, 12),
            (14, 12),
            (14, 14),
            (12, 14),
            (12, 12),  # hole 2.1
            (15, 15),
            (17, 15),
            (17, 17),
            (15, 17),
            (15, 15),  # hole 2.2
            (95, 95),
            (97, 95),
            (97, 97),
            (95, 97),
            (95, 95),  # hole x.1 (orphaned hole, should be interpreted as exterior)
            (2, 2),
            (4, 2),
            (4, 4),
            (2, 4),
            (2, 2),  # hole 1.1
            (5, 5),
            (7, 5),
            (7, 7),
            (5, 7),
            (5, 5),  # hole 1.2
        ],
        [0, 5, 10, 15, 20, 25, 30],
        {
            "type": "MultiPolygon",
            "coordinates": [
                [  # poly 1
                    [(1, 1), (1, 9), (9, 9), (9, 1), (1, 1)],  # exterior
                    [(2, 2), (4, 2), (4, 4), (2, 4), (2, 2)],  # hole 1
                    [(5, 5), (7, 5), (7, 7), (5, 7), (5, 5)],  # hole 2
                ],
                [  # poly 2
                    [(11, 11), (11, 19), (19, 19), (19, 11), (11, 11)],  # exterior
                    [(12, 12), (14, 12), (14, 14), (12, 14), (12, 12)],  # hole 1
                    [(15, 15), (17, 15), (17, 17), (15, 17), (15, 15)],  # hole 2
                ],
                [  # poly 3 (orphaned hole)
                    [(95, 95), (97, 95), (97, 97), (95, 97), (95, 95)],  # exterior
                ],
            ],
        },
    ),
    (
        shapefile.POLYGON,  # multi polygon, exteriors with wrong orientation (be nice and interpret as such), should raise warning
        [
            (1, 1),
            (9, 1),
            (9, 9),
            (1, 9),
            (1, 1),  # exterior with hole-orientation
            (11, 11),
            (19, 11),
            (19, 19),
            (11, 19),
            (11, 11),  # exterior with hole-orientation
        ],
        [0, 5],
        {
            "type": "MultiPolygon",
            "coordinates": [
                [  # poly 1
                    [(1, 1), (9, 1), (9, 9), (1, 9), (1, 1)],
                ],
                [  # poly 2
                    [(11, 11), (19, 11), (19, 19), (11, 19), (11, 11)],
                ],
            ],
        },
    ),
]

geojson_misorientation_tests = [
    (
        shapefile.POLYGON,  # single polygon with hole, points in wrong order
        [
            (2, 2),
            (2, 4),
            (4, 4),
            (4, 2),
            (2, 2),  # hole 1
            (1, 1),
            (9, 1),
            (9, 9),
            (1, 9),
            (1, 1),  # exterior
        ],
        [0, 5],
        {
            "type": "Polygon",
            "coordinates": [
                [(1, 1), (1, 9), (9, 9), (9, 1), (1, 1)],  # exterior
                [(2, 2), (2, 4), (4, 4), (4, 2), (2, 2)],  # hole 1
            ],
        },
    ),
    (
        shapefile.POLYGON,  # Just an orphaned hole.  Should get reversed in _from_geojson
        [
            (95, 95),
            (97, 95),
            (97, 97),
            (95, 97),
            (95, 95),
        ],
        [0],
        {
            "type": "Polygon",
            "coordinates": [
                [(95, 95), (97, 95), (97, 97), (95, 97), (95, 95)],  # exterior
            ],
        },
    ),
    (
        shapefile.POLYGON,  # multi polygon, exterior and hole with wrong orientation (be nice and interpret as such), should raise warning
        [
            (1, 1),
            (9, 1),
            (9, 9),
            (1, 9),
            (1, 1),  # exterior with hole-orientation
            (2, 2),
            (2, 4),
            (4, 4),
            (4, 2),
            (2, 2),  # hole with exterior-orientation
            (11, 11),
            (11, 19),
            (19, 19),
            (19, 11),
            (11, 11),  # exterior
        ],
        [0, 5, 5 + 5],
        {
            "type": "MultiPolygon",
            "coordinates": [
                [  # poly 1
                    [(1, 1), (9, 1), (9, 9), (1, 9), (1, 1)],  # ext
                    [(2, 2), (2, 4), (4, 4), (4, 2), (2, 2)],  # hole 1
                ],
                [  # poly 2
                    [(11, 11), (11, 19), (19, 19), (19, 11), (11, 11)],
                ],
            ],
        },
    ),
]


def test_empty_shape_geo_interface() -> None:
    """
    Assert that calling __geo_interface__
    on a Shape with no points or parts
    raises an Exception.
    """
    shape = shapefile.Shape()
    with pytest.raises(shapefile.GeoJSON_Error):
        getattr(shape, "__geo_interface__")


T = TypeVar("T")


def _clear(seq: Sequence[T]) -> None:
    pop = getattr(seq, "pop", None)
    if pop is None:
        return
    while seq:
        try:
            pop()
        except IndexError:
            return


def test_empty_point_geo_interface() -> None:
    for Shape in [shapefile.Point, shapefile.PointM, shapefile.PointZ]:
        point = Shape(x=0, y=0)
        # Using this method to test this will not be
        # possible if Shape becomes frozen and Point.points
        # becomes immutable in future
        _clear(point.points)
        assert point.__geo_interface__ == shapefile.GeoJSONPoint(
            type="Point", coordinates=()
        )


def test_empty_multipoint_geo_interface() -> None:
    for Shape in [shapefile.MultiPoint, shapefile.MultiPointM, shapefile.MultiPointZ]:
        multipoint = Shape(points=[(0, 0)])
        _clear(multipoint.points)
        assert multipoint.__geo_interface__ == shapefile.GeoJSONMultiPoint(
            type="MultiPoint", coordinates=[]
        )


def test_empty_polyline_geo_interface() -> None:
    for Shape in [shapefile.Polyline, shapefile.PolylineM, shapefile.PolylineZ]:
        polyline = Shape(lines=[[(0, 0), (1, 1)]])
        _clear(polyline.parts)
        assert polyline.__geo_interface__ == shapefile.GeoJSONLineString(
            type="LineString", coordinates=[]
        )


def test_empty_polygon_geo_interface() -> None:
    for Shape in [shapefile.Polygon, shapefile.PolygonM, shapefile.PolygonZ]:
        polygon = Shape(lines=[[(0, 0), (1, 1), (1, 0), (0, 0)]])
        _clear(polygon.parts)
        assert polygon.__geo_interface__ == shapefile.GeoJSONPolygon(
            type="Polygon", coordinates=[]
        )


@pytest.mark.parametrize("typ,points,parts,expected", geo_interface_tests)
def test_expected_shape_geo_interface(
    typ: int,
    points: list[tuple[float, float]],
    parts: list[int],
    expected: shapefile.GeoJSONHomogeneousGeometryObject,
) -> None:
    """
    Assert that calling __geo_interface__
    on arbitrary input Shape works as expected.
    """
    shape = shapefile.Shape(typ, points, parts)
    geoj = shape.__geo_interface__
    assert geoj == expected


@pytest.mark.parametrize(
    "typ,points,parts,geoj",
    geo_interface_tests + geojson_misorientation_tests,  # type: ignore[operator]
)
def test_shapes_from_geojson_equals_normal(
    typ: int,
    points: list[tuple[float, float]],
    parts: list[int],
    geoj: shapefile.GeoJSONHomogeneousGeometryObject,
) -> None:

    normal = shapefile.Shape(typ, points, parts)
    actual = shapefile.Shape._from_geojson(geoj)
    assert actual.shapeType == normal.shapeType
    assert actual.oid == normal.oid
    for attr_name in ["m", "z", "bbox", "zbox", "mbox"]:
        attr = getattr(normal, attr_name, None)
        if attr is not None:
            assert getattr(actual, attr_name, None) == attr, (
                f"{actual}'s .{attr_name} != {attr}"
            )
    if typ == shapefile.POLYGON:
        # Use a Counter, as unlike for GeoJSON, for Shapefile Polygons:
        # "The order of rings in the points array is not significant." (p9)
        # Note: _from_geojson calls rewind(ext_or_hole) e.g. on orphan_holes
        actual_lines_counts = collections.Counter(
            tuple(ring) for ring in actual.lines_2D
        )
        normal_lines_counts = collections.Counter(
            tuple(ring) for ring in normal.lines_2D
        )
        d_1 = actual_lines_counts - normal_lines_counts
        d_2 = normal_lines_counts - actual_lines_counts
        for diff_1, diff_2 in [(d_1, d_2), (d_2, d_1)]:
            for line, freq in diff_1.items():
                reversed_ = tuple(reversed(line))
                # This could fail if a ring and
                # its reverse are both in the test data
                # with different multiplicities
                assert diff_2[reversed_] == freq
        return
    assert actual.points_3D == normal.points_3D
    assert actual.parts == normal.parts


def test_Shapes_from_geojson_raises_on_junk() -> None:
    with pytest.raises(shapefile.GeoJSON_Error):
        shapefile.Shape._from_geojson({"type": "not a valid type"})  # type: ignore[arg-type]


def test_Null_Shape_from_geojson() -> None:
    actuals = [
        shapefile.Shape._from_geojson({"type": "Null"}),  # type: ignore[arg-type]
        shapefile.Shape._from_geojson({"type": "Point", "coordinates": ()}),
    ]
    for actual in actuals:
        assert isinstance(actual, shapefile.NullShape)


def test_reader_geo_interface() -> None:
    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups") as r:
        geoj = r.__geo_interface__
        assert geoj["type"] == "FeatureCollection"
        assert "bbox" in geoj
        assert json.dumps(geoj)


def test_shapes_geo_interface() -> None:
    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups") as r:
        geoj = r.shapes().__geo_interface__
        assert geoj["type"] == "GeometryCollection"
        assert json.dumps(geoj)


def test_shaperecords_geo_interface() -> None:
    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups") as r:
        geoj = r.shapeRecords().__geo_interface__
        assert geoj["type"] == "FeatureCollection"
        assert json.dumps(geoj)


def test_shaperecord_geo_interface() -> None:
    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups") as r:
        for shaperec in r:
            assert json.dumps(shaperec.__geo_interface__)


@pytest.mark.skipif(
    not REPLACE_REMOTE_URLS_WITH_LOCALHOST,
    reason="Flakey test, fails due to Github rate limit",
)
@pytest.mark.network
def test_reader_nvkelso_files_from_localhost_url() -> None:
    """
    Assert that Reader can open shapefiles from a url.
    """

    # Only test these shapefiles from localhost,
    # https://github.com/nvkelso/natural-earth-vector urls throws 426 errors ("too many downloads").
    # A suitable repo of test files, and a localhost server setup is
    # defined in ./.github/actions/test/actions.yml

    def Reader(url: str) -> shapefile.Reader:
        new_url = _replace_remote_url_with_localhost(url)
        print(f"repr(new_url): {repr(new_url)}")
        return shapefile.Reader(new_url)

    # test with extension
    url = "https://github.com/nvkelso/natural-earth-vector/blob/master/110m_cultural/ne_110m_admin_0_tiny_countries.shp?raw=true"
    with Reader(url) as sf:
        for __recShape in sf.iterShapeRecords():
            pass
    assert sf.shp.closed
    assert sf._shx is None or sf.shx.closed
    assert sf.dbf.closed

    # test without extension
    url = "https://github.com/nvkelso/natural-earth-vector/blob/master/110m_cultural/ne_110m_admin_0_tiny_countries?raw=true"
    with Reader(url) as sf:
        for __recShape in sf.iterShapeRecords():
            pass
        assert len(sf) > 0
    assert sf.shp.closed
    assert sf._shx is None or sf.shx.closed
    assert sf.dbf.closed


@pytest.mark.network
def test_reader_urls() -> None:
    """
    Assert that Reader can open shapefiles from a few different urls.
    """

    # Allow testing loading of shapefiles from a url on localhost (to avoid
    # overloading external servers, and associated spurious test failures).
    # A suitable repo of test files, and a localhost server setup is
    # defined in ./.github/actions/test/actions.yml
    if REPLACE_REMOTE_URLS_WITH_LOCALHOST:

        def Reader(url: str) -> shapefile.Reader:
            new_url = _replace_remote_url_with_localhost(url)
            print(f"repr(new_url): {repr(new_url)}")
            return shapefile.Reader(new_url)
    else:
        print("Using plain Reader")
        Reader = shapefile.Reader

    # test no files found
    url = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/README.md"
    with pytest.raises(shapefile.ShapefileException):
        with Reader(url) as sf:
            pass

    # test reading zipfile from url
    urls = [
        "https://github.com/JamesParrott/PyShp_test_shapefile/raw/main/gis_osm_natural_a_free_1.zip",
        "http://www.naturalearthdata.com/http//www.naturalearthdata.com/download/10m/cultural/ne_10m_admin_0_boundary_lines_land.zip",
    ]
    for url in urls:
        try:
            with Reader(url) as sf:
                for __recShape in sf.iterShapeRecords():
                    pass
                assert len(sf) > 0
        except shapefile.HTTPError:
            pass
        else:
            assert sf.shp.closed is sf.shx.closed is sf.dbf.closed is True
            break
    else:
        raise shapefile.HTTPError(
            "\n".join(urls),
            404,
            "Could not download .zipped shapefiles from any of the test urls",
            {},  # type: ignore[arg-type]
            None,
        )


def test_reader_shz(tmp_path: Path) -> None:
    shz = shutil.copyfile(shapefiles_dir / "blockgroups.zip", tmp_path / "test.shz")
    with shapefile.Reader(shz) as sf:
        assert len(sf) == 663


def test_reader_zip() -> None:
    """
    Assert that Reader can open shapefiles inside a zipfile.
    """
    # test reading zipfile only
    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups.zip") as sf:
        for __recShape in sf.iterShapeRecords():
            pass
        assert len(sf) > 0
    assert sf.shp.closed is sf.shx.closed is sf.dbf.closed is True

    # test require specific path when reading multi-shapefile zipfile
    with pytest.raises(shapefile.ShapefileException):
        with shapefile.Reader(
            f"{shapefiles_dir.as_posix()}/blockgroups_multishapefile.zip"
        ) as sf:
            pass

    # test specifying the path when reading multi-shapefile zipfile (with extension)
    with shapefile.Reader(
        f"{shapefiles_dir.as_posix()}/blockgroups_multishapefile.zip/blockgroups2.shp"
    ) as sf:
        for __recShape in sf.iterShapeRecords():
            pass
        assert len(sf) > 0
    assert sf.shp.closed is sf.shx.closed is sf.dbf.closed is True

    # test specifying the path when reading multi-shapefile zipfile (without extension)
    with shapefile.Reader(
        f"{shapefiles_dir.as_posix()}/blockgroups_multishapefile.zip/blockgroups2"
    ) as sf:
        for __recShape in sf.iterShapeRecords():
            pass
        assert len(sf) > 0
    assert sf.shp.closed is sf.shx.closed is sf.dbf.closed is True

    # test raising error when can't find shapefile inside zipfile
    with pytest.raises(shapefile.ShapefileException):
        with shapefile.Reader(f"{shapefiles_dir.as_posix()}/empty_zipfile.zip") as sf:
            pass


def test_reader_close_path() -> None:
    """
    Assert that manually calling Reader.close()
    closes the shp, shx, and dbf files
    on exit, if given paths.
    """
    # note uses an actual shapefile from
    # the projects "shapefiles" directory
    sf = shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups.shp")
    sf.close()

    assert sf.shp.closed is True
    assert sf.dbf.closed is True
    assert sf.shx.closed is True

    # check that can read again
    sf = shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups.shp")
    sf.close()


def test_reader_close_filelike() -> None:
    """
    Assert that manually calling Reader.close()
    leaves the shp, shx, and dbf files open
    on exit, if given filelike objects.
    """
    # note uses an actual shapefile from
    # the projects "shapefiles" directory
    shp = open(f"{shapefiles_dir.as_posix()}/blockgroups.shp", mode="rb")
    shx = open(f"{shapefiles_dir.as_posix()}/blockgroups.shx", mode="rb")
    dbf = open(f"{shapefiles_dir.as_posix()}/blockgroups.dbf", mode="rb")
    sf = shapefile.Reader(shp=shp, shx=shx, dbf=dbf)
    sf.close()

    assert sf.shp.closed is False
    assert sf.dbf.closed is False
    assert sf.shx.closed is False

    # check that can read again
    sf = shapefile.Reader(shp=shp, shx=shx, dbf=dbf)
    sf.close()


def test_reader_context_path() -> None:
    """
    Assert that using the context manager
    closes the shp, shx, and dbf files
    on exit, if given paths.
    """
    # note uses an actual shapefile from
    # the projects "shapefiles" directory
    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups") as sf:
        pass

    assert sf.shp.closed is True
    assert sf.dbf.closed is True
    assert sf.shx.closed is True

    # check that can read again
    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups") as sf:
        pass


def test_reader_context_filelike() -> None:
    """
    Assert that using the context manager
    leaves the shp, shx, and dbf files open
    on exit, if given filelike objects.
    """
    # note uses an actual shapefile from
    # the projects "shapefiles" directory
    shp = open(f"{shapefiles_dir.as_posix()}/blockgroups.shp", mode="rb")
    shx = open(f"{shapefiles_dir.as_posix()}/blockgroups.shx", mode="rb")
    dbf = open(f"{shapefiles_dir.as_posix()}/blockgroups.dbf", mode="rb")
    with shapefile.Reader(shp=shp, shx=shx, dbf=dbf) as sf:
        pass

    assert sf.shp.closed is False
    assert sf.dbf.closed is False
    assert sf.shx.closed is False

    # check that can read again
    with shapefile.Reader(shp=shp, shx=shx, dbf=dbf) as sf:
        pass


def test_reader_shapefile_type() -> None:
    """
    Assert that the type of the shapefile
    is returned correctly.
    """
    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups") as sf:
        assert sf.shapeType == 5  # 5 means Polygon
        assert sf.shapeType == shapefile.POLYGON
        assert sf.shapeTypeName == "POLYGON"


def test_reader_shapefile_length() -> None:
    """
    Assert that the length the reader gives us
    matches up with the number of records
    in the file.
    """
    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups") as sf:
        assert len(sf) == len(sf.shapes())


def test_shape_metadata() -> None:
    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups") as sf:
        shape = sf.shape(0)
        assert shape is not None
        assert shape is not None
        assert shape.shapeType == 5  # Polygon
        assert shape.shapeType == shapefile.POLYGON
        assert sf.shapeTypeName == "POLYGON"


def test_reader_fields() -> None:
    """
    Assert that the reader's fields attribute
    gives the shapefile's fields as a list.
    Assert that each field has a name,
    type, field length, and decimal length.
    """
    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups") as sf:
        fields = sf.fields
        assert isinstance(fields, list)

        field = fields[0]
        assert isinstance(field[0], str)  # field name
        assert field[1] in ["C", "N", "F", "L", "D", "M"]  # field type
        assert isinstance(field[2], int)  # field length
        assert isinstance(field[3], int)  # decimal length


def test_reader_shapefile_extension_ignored() -> None:
    """
    Assert that the filename's extension is
    ignored when reading a shapefile.
    """
    base = f"{shapefiles_dir.as_posix()}/blockgroups"
    ext = ".abc"
    filename = base + ext
    with shapefile.Reader(filename) as sf:
        assert len(sf) == 663

    # assert test.abc does not exist
    assert not os.path.exists(filename)


def test_reader_pathlike() -> None:
    """
    Assert that path-like objects can be read.
    """
    with shapefile.Reader(shapefiles_dir / "blockgroups") as sf:
        assert len(sf) == 663


def test_reader_dbf_only() -> None:
    """
    Assert that specifying just the
    dbf argument to the shapefile reader
    reads just the dbf file.
    """
    with shapefile.Reader(dbf=f"{shapefiles_dir.as_posix()}/blockgroups.dbf") as sf:
        assert len(sf) == 663
        record = sf.record(3)
        assert record is not None
        assert record[1:3] == ["060750601001", 4715]


def test_reader_dbf_only_from_Path() -> None:
    """
    Assert that specifying just the
    dbf argument to the shapefile reader as a Path
    reads just the dbf file.
    """
    with shapefile.Reader(dbf=shapefiles_dir / "blockgroups.dbf") as sf:
        assert len(sf) == 663
        record = sf.record(3)
        assert record is not None
        assert record[1:3] == ["060750601001", 4715]


def test_reader_shp_shx_only() -> None:
    """
    Assert that specifying just the
    shp and shx argument to the shapefile reader
    reads just the shp and shx file.
    """
    with shapefile.Reader(
        shp=f"{shapefiles_dir.as_posix()}/blockgroups.shp",
        shx=f"{shapefiles_dir.as_posix()}/blockgroups.shx",
    ) as sf:
        assert len(sf) == 663
        shape = sf.shape(3)
        assert shape is not None
        assert len(shape.points) == 173


def test_reader_shp_shx_only_from_Paths() -> None:
    """
    Assert that specifying just the
    shp and shx arguments to the shapefile reader as Paths
    reads just the shp and shx file.
    """
    with shapefile.Reader(
        shp=shapefiles_dir / "blockgroups.shp", shx=shapefiles_dir / "blockgroups.shx"
    ) as sf:
        assert len(sf) == 663
        shape = sf.shape(3)
        assert shape is not None
        assert len(shape.points) == 173


def test_reader_shp_dbf_only() -> None:
    """
    Assert that specifying just the
    shp and dbf arguments to the shapefile reader
    reads just the shp and dbf file.
    """
    with shapefile.Reader(
        shp=f"{shapefiles_dir.as_posix()}/blockgroups.shp",
        dbf=f"{shapefiles_dir.as_posix()}/blockgroups.dbf",
    ) as sf:
        assert len(sf) == 663
        shape = sf.shape(3)
        assert shape is not None
        assert len(shape.points) == 173
        record = sf.record(3)
        assert record is not None
        assert record[1:3] == ["060750601001", 4715]


def test_reader_shp_dbf_only_from_Paths() -> None:
    """
    Assert that specifying just the
    shp and dbf arguments to the shapefile reader as Paths
    reads just the shp and dbf file.
    """
    with shapefile.Reader(
        shp=shapefiles_dir / "blockgroups.shp", dbf=shapefiles_dir / "blockgroups.dbf"
    ) as sf:
        assert len(sf) == 663
        shape = sf.shape(3)
        assert shape is not None
        assert len(shape.points) == 173
        record = sf.record(3)
        assert record is not None
        assert record[1:3] == ["060750601001", 4715]


def test_reader_shp_only() -> None:
    """
    Assert that specifying just the
    shp argument to the shapefile reader
    reads just the shp file (shx optional).
    """
    with shapefile.Reader(shp=f"{shapefiles_dir.as_posix()}/blockgroups.shp") as sf:
        assert len(sf) == 663
        shape = sf.shape(3)
        assert shape is not None
        assert len(shape.points) == 173


def test_reader_shp_only_from_Path() -> None:
    """
    Assert that specifying just the
    shp argument to the shapefile reader as a Path
    reads just the shp file (shx optional).
    """
    with shapefile.Reader(shp=shapefiles_dir / "blockgroups.shp") as sf:
        assert len(sf) == 663
        shape = sf.shape(3)
        assert shape is not None
        assert len(shape.points) == 173


def test_reader_filelike_dbf_only() -> None:
    """
    Assert that specifying just the
    dbf argument to the shapefile reader
    reads just the dbf file.
    """
    with shapefile.Reader(
        dbf=open(f"{shapefiles_dir.as_posix()}/blockgroups.dbf", "rb")
    ) as sf:
        assert len(sf) == 663
        record = sf.record(3)
        assert record is not None
        assert record[1:3] == ["060750601001", 4715]


def test_reader_filelike_shp_shx_only() -> None:
    """
    Assert that specifying just the
    shp and shx argument to the shapefile reader
    reads just the shp and shx file.
    """
    with shapefile.Reader(
        shp=open(f"{shapefiles_dir.as_posix()}/blockgroups.shp", "rb"),
        shx=open(f"{shapefiles_dir.as_posix()}/blockgroups.shx", "rb"),
    ) as sf:
        assert len(sf) == 663
        shape = sf.shape(3)
        assert shape is not None
        assert len(shape.points) == 173


def test_reader_filelike_shp_dbf_only() -> None:
    """
    Assert that specifying just the
    shp and shx argument to the shapefile reader
    reads just the shp and dbf file.
    """
    with shapefile.Reader(
        shp=open(f"{shapefiles_dir.as_posix()}/blockgroups.shp", "rb"),
        dbf=open(f"{shapefiles_dir.as_posix()}/blockgroups.dbf", "rb"),
    ) as sf:
        assert len(sf) == 663
        shape = sf.shape(3)
        assert shape is not None
        assert len(shape.points) == 173
        record = sf.record(3)
        assert record is not None
        assert record[1:3] == ["060750601001", 4715]


def test_reader_filelike_shp_only() -> None:
    """
    Assert that specifying just the
    shp argument to the shapefile reader
    reads just the shp file (shx optional).
    """
    with shapefile.Reader(
        shp=open(f"{shapefiles_dir.as_posix()}/blockgroups.shp", "rb")
    ) as sf:
        assert len(sf) == 663
        shape = sf.shape(3)
        assert shape is not None
        assert len(shape.points) == 173


def test_reader_shapefile_delayed_load() -> None:
    """
    Assert that both:
      i) reading a shape from an uninitialised Reader() raises ShapefileException and,
      ii) it can still load a shapefile for reading afterwards, via .load(...).
    """
    with shapefile.Reader() as sf:
        # assert that data request raises exception, since no file has been provided yet
        with pytest.raises(shapefile.ShapefileException):
            sf.shape(0)
        # assert that works after loading file manually
        sf.load(f"{shapefiles_dir.as_posix()}/blockgroups")
        assert len(sf) == 663


def test_records_match_shapes() -> None:
    """
    Assert that the number of records matches
    the number of shapes in the shapefile.
    """
    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups") as sf:
        records = sf.records()
        shapes = sf.shapes()
        assert len(records) == len(shapes)


def test_record_attributes(fields: list[str] | None = None) -> None:
    """
    Assert that record retrieves all relevant values and can
    be accessed as attributes and dictionary items.
    """
    # note
    # second element in fields matches first element
    # in record because records dont have DeletionFlag
    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups") as sf:
        for i in range(len(sf)):
            # full record
            full_record = sf.record(i)
            # user-fetched record
            if fields is not None:
                # only a subset of fields
                record = sf.record(i, fields=fields)
            else:
                # default all fields
                record = full_record
                fields = [
                    field[0] for field in sf.fields[1:]
                ]  # fieldnames, sans del flag
            assert record is not None
            # check correct length
            assert len(record) == len(set(fields))
            # check record values (should be in same order as shapefile fields)
            i = 0
            for field in sf.fields:
                field_name = field[0]
                if field_name in fields:
                    assert (
                        record[i] == record[field_name] == getattr(record, field_name)
                    )
                    i += 1


def test_record_subfields() -> None:
    """
    Assert that reader correctly retrieves only a subset
    of fields when specified.
    """
    fields = ["AREA", "POP1990", "MALES", "FEMALES", "MOBILEHOME"]
    test_record_attributes(fields=fields)


def test_record_subfields_unordered() -> None:
    """
    Assert that reader correctly retrieves only a subset
    of fields when specified, given in random order but
    retrieved in the order of the shapefile fields.
    """
    fields = sorted(["AREA", "POP1990", "MALES", "FEMALES", "MOBILEHOME"])
    test_record_attributes(fields=fields)


def test_record_subfields_duplicates() -> None:
    """
    Assert that reader correctly retrieves only a subset
    of fields when specified, handling duplicate input fields.
    """
    fields = ["AREA", "AREA", "AREA", "MALES", "MALES", "MOBILEHOME"]
    test_record_attributes(fields=fields)
    # check that only 3 values
    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups") as sf:
        rec = sf.record(0, fields=fields)
        assert rec is not None
        assert len(rec) == len(set(fields))


def test_record_subfields_empty() -> None:
    """
    Assert that reader does not retrieve any fields when given
    an empty list.
    """
    fields: list[str] = []
    test_record_attributes(fields=fields)
    # check that only 0 values
    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups") as sf:
        rec = sf.record(0, fields=fields)
        assert rec is not None
        assert len(rec) == 0


def test_record_as_dict() -> None:
    """
    Assert that a record object can be converted
    into a dictionary and data remains correct.
    """
    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups") as sf:
        record = sf.record(0)
        assert record is not None
        as_dict = record.as_dict()

        assert len(record) == len(as_dict)
        for key, value in as_dict.items():
            assert record[key] == value


def test_record_oid() -> None:
    """
    Assert that the record's oid attribute returns
    its index in the shapefile.
    """
    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups") as sf:
        for i in range(len(sf)):
            record = sf.record(i)
            assert record is not None
            assert record.oid == i

        for i, record in enumerate(sf.records()):
            assert record is not None
            assert record.oid == i

        for i, record in enumerate(sf.iterRecords()):
            assert record is not None
            assert record.oid == i

        for i, shaperec in enumerate(sf.iterShapeRecords()):
            assert shaperec.record is not None
            assert shaperec.record.oid == i


@pytest.mark.slow
def test_iterRecords_start_stop() -> None:
    """
    Assert that Reader.iterRecords(start, stop)
    returns the correct records, as if searched for
    by index with Reader.record
    """

    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups") as sf:
        N = len(sf)

        # Arbitrary selection of record indices
        # (there are 663 records in blockgroups.dbf).
        indices = [
            0,
            1,
            2,
            5,
            11,
            41,
            310,
            513,
            N - 3,
            N - 1,
        ]
        for i, index in enumerate(indices):
            for record in sf.iterRecords(start=index):
                assert record is not None
                assert record == sf.record(record.oid)

            for record in sf.iterRecords(stop=index):
                assert record is not None
                assert record == sf.record(record.oid)

            for j in range(i + 1, len(indices)):
                stop = indices[j]
                # test negative indexing from end, as well as
                # positive values of stop, and its default
                for stop_arg in (stop, stop - N):
                    for record in sf.iterRecords(start=index, stop=stop_arg):
                        assert record is not None
                        assert record == sf.record(record.oid)


def test_shape_oid() -> None:
    """
    Assert that the shape's oid attribute returns
    its index in the shapefile.
    """
    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups") as sf:
        for i in range(len(sf)):
            shape = sf.shape(i)
            assert shape is not None
            assert shape.oid == i

        for i, shape in enumerate(sf.shapes()):
            assert shape is not None
            assert shape.oid == i

        for i, shape in enumerate(sf.iterShapes()):
            assert shape is not None
            assert shape.oid == i

        for i, shaperec in enumerate(sf.iterShapeRecords()):
            assert shaperec.shape is not None
            assert shaperec.shape.oid == i


def test_shape_oid_no_shx() -> None:
    """
    Assert that the shape's oid attribute returns
    its index in the shapefile, when shx file is missing.
    """
    basename = f"{shapefiles_dir.as_posix()}/blockgroups"
    shp = open(basename + ".shp", "rb")
    dbf = open(basename + ".dbf", "rb")
    with shapefile.Reader(shp=shp, dbf=dbf) as sf:
        with shapefile.Reader(basename) as sf_expected:
            for i in range(len(sf)):
                shape = sf.shape(i)
                assert shape is not None
                assert shape.oid == i
                shape_expected = sf_expected.shape(i)
                assert shape_expected is not None
                assert shape.__geo_interface__ == shape_expected.__geo_interface__, (
                    f"{i=}"
                )

            for i, shape in enumerate(sf.shapes()):
                assert shape is not None
                assert shape.oid == i
                shape_expected = sf_expected.shape(i)
                assert shape_expected is not None
                assert shape.__geo_interface__ == shape_expected.__geo_interface__

            for i, shape in enumerate(sf.iterShapes()):
                assert shape is not None
                assert shape.oid == i
                shape_expected = sf_expected.shape(i)
                assert shape_expected is not None
                assert shape.__geo_interface__ == shape_expected.__geo_interface__

            for i, shaperec in enumerate(sf.iterShapeRecords()):
                assert shaperec is not None
                assert shaperec.shape is not None
                assert shaperec.shape.oid == i
                shape_expected = sf_expected.shape(i)
                assert shape_expected is not None
                assert (
                    shaperec.shape.__geo_interface__ == shape_expected.__geo_interface__
                )


def test_reader_offsets() -> None:
    """
    Assert that reader will not read the shx offsets unless necessary,
    i.e. requesting a shape index.
    """
    basename = f"{shapefiles_dir.as_posix()}/blockgroups"
    with shapefile.Reader(basename) as sf:
        # shx offsets should not be read during loading
        assert sf.shx_reader._shxRecords_16bw is None
        # reading a shape index should trigger reading all offsets from shx file
        sf.shape(3)
        assert len(sf.shx_reader.offsets) == len(sf.shapes())


def test_reader_offsets_no_shx() -> None:
    """
    Assert that reading a shapefile without a shx file will not build
    the offsets unless necessary, i.e. reading all the shapes.
    """
    basename = f"{shapefiles_dir.as_posix()}/blockgroups"
    shp = open(basename + ".shp", "rb")
    dbf = open(basename + ".dbf", "rb")
    with shapefile.Reader(shp=shp, dbf=dbf) as sf:
        # offsets should not be built during loading
        with pytest.raises(shapefile.ShapefileException):
            sf.shx_reader
        # reading a shape index should iterate to the shape
        # but the list of offsets should remain empty
        sf.shape(3)
        with pytest.raises(shapefile.ShapefileException):
            sf.shx_reader
        # reading all the shapes should build the list of shape headers
        shapes = sf.shapes()
        assert len(sf.shp_reader.headers_cache) == len(shapes)


def test_reader_numshapes() -> None:
    """
    Assert that reader reads the numShapes attribute from the
    shx file header during loading.
    """
    basename = f"{shapefiles_dir.as_posix()}/blockgroups"
    with shapefile.Reader(basename) as sf:
        # numShapes should be set during loading
        assert sf.numShapes is not None
        # numShapes should equal the number of shapes
        assert sf.numShapes == len(sf.shapes())


def test_reader_numshapes_no_shx() -> None:
    """
    Assert that reading a shapefile without a shx file will have
    an unknown value for the numShapes attribute (None), and that
    reading all the shapes will set the numShapes attribute.
    """
    basename = f"{shapefiles_dir.as_posix()}/blockgroups"
    shp = open(basename + ".shp", "rb")
    dbf = open(basename + ".dbf", "rb")
    with shapefile.Reader(shp=shp, dbf=dbf) as sf:
        # numShapes should be unknown due to missing shx file
        assert not sf.numShapes
        # numShapes should be set after reading all the shapes
        shapes = sf.shapes()
        assert sf.numShapes == len(shapes)


def test_reader_len() -> None:
    """
    Assert that calling len() on reader is equal to length of
    all shapes and records.
    """
    basename = f"{shapefiles_dir.as_posix()}/blockgroups"
    with shapefile.Reader(basename) as sf:
        assert len(sf) == len(sf.records()) == len(sf.shapes())


def test_reader_len_not_loaded() -> None:
    """
    Assert that calling len() on reader that hasn't loaded a shapefile
    yet is equal to 0.
    """
    with shapefile.Reader() as sf:
        assert len(sf) == 0


def test_reader_len_dbf_only() -> None:
    """
    Assert that calling len() on reader when reading a dbf file only,
    is equal to length of all records.
    """
    basename = f"{shapefiles_dir.as_posix()}/blockgroups"
    dbf = open(basename + ".dbf", "rb")
    with shapefile.Reader(dbf=dbf) as sf:
        assert len(sf) == len(sf.records())


def test_reader_len_no_dbf() -> None:
    """
    Assert that calling len() on reader when dbf file is missing,
    is equal to length of all shapes.
    """
    basename = f"{shapefiles_dir.as_posix()}/blockgroups"
    shp = open(basename + ".shp", "rb")
    shx = open(basename + ".shx", "rb")
    with shapefile.Reader(shp=shp, shx=shx) as sf:
        assert len(sf) == len(sf.shapes())


def test_reader_len_no_dbf_shx() -> None:
    """
    Assert that calling len() on reader when dbf and shx file is missing,
    is equal to length of all shapes.
    """
    basename = f"{shapefiles_dir.as_posix()}/blockgroups"
    shp = open(basename + ".shp", "rb")
    with shapefile.Reader(shp=shp) as sf:
        assert len(sf) == len(sf.shapes())


def test_reader_corrupt_files(tmp_path: Path) -> None:
    """
    Assert that reader is able to handle corrupt files by
    strictly going off the header information.
    """
    basename = tmp_path / "corrupt_too_long"

    # write a shapefile
    with shapefile.Writer(basename) as w:
        w.field("test", "C", 50)
        # add 10 line geoms
        for _ in range(10):
            w.record("value")
            w.line([[(1, 1), (1, 2), (2, 2)]])

    # add junk byte data to end of dbf and shp files
    for path in [basename.with_suffix(".dbf"), basename.with_suffix(".shp")]:
        with path.open("ab") as f:
            f.write(b"12345")

    # read the corrupt shapefile and assert that it reads correctly
    with pytest.warns(shapefile.PossiblyCorruptFileHeader):
        with shapefile.Reader(basename) as sf:
            # assert correct shapefile length metadata
            assert len(sf) == 10
            assert sf.numRecords == 10
            assert sf.numShapes == 10
            # assert that records are read without error
            assert len(sf.records()) == 10
            # assert that didn't read the extra junk data
            stopped = sf.dbf.tell()
            sf.dbf.seek(0, 2)
            end = sf.dbf.tell()
            assert (
                end - stopped
            ) == 5 + 1  # length of byte string above, plus .dbf EOF byte
            # assert that shapes are read without error
            assert len(sf.shapes()) == 10
            # assert that didn't read the extra junk data
            stopped = sf.shp.tell()
            sf.shp.seek(0, 2)
            end = sf.shp.tell()
            assert (end - stopped) == 5


# Timeout is needed in case the code under test enters
# an infinite while loop for negative shape lengths.
@pytest.mark.timeout(10)
@pytest.mark.parametrize("corrupt_shape_length_16bw", [-4, -1])
def test_reader_corrupt_shape_record_header(corrupt_shape_length_16bw: int) -> None:
    """
    Assert that reader raises on invalid shape record metadata.
    """
    shp_file = shapefiles_dir / "blockgroups.shp"
    stream = io.BytesIO(shp_file.read_bytes())
    # Initial file header is 100B.
    # 4B more into Shape record header is its record length.
    stream.seek(0)
    stream.seek(104)
    stream.write(struct.pack(">i", corrupt_shape_length_16bw))
    stream.seek(0)
    with pytest.raises(shapefile.CorruptShpShapeRecord):
        with shapefile.Reader(shp=stream) as reader:
            reader.shape(i=-1)


def test_bboxfilter_shape() -> None:
    """
    Assert that applying the bbox filter to shape() correctly ignores the shape
    if it falls outside, and returns it if inside.
    """
    inside = [-122.4, 37.8, -122.35, 37.82]
    outside = list(inside)
    outside[0] *= 10
    outside[2] *= 10
    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups") as sf:
        assert sf.shape(0, bbox=inside) is not None
        assert sf.shape(0, bbox=outside) is None


def test_bboxfilter_shapes() -> None:
    """
    Assert that applying the bbox filter to shapes() correctly ignores shapes
    that fall outside, and returns those that fall inside.
    """
    bbox = [-122.4, 37.8, -122.35, 37.82]
    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups") as sf:
        # apply bbox filter
        shapes = sf.shapes(bbox=bbox)
        # manually check bboxes
        manual = shapefile.Shapes()
        for shape in sf.iterShapes():
            assert shape is not None
            if shapefile.bbox_overlap(shape.bbox, bbox):  # type: ignore[arg-type]
                manual.append(shape)
        # compare
        assert len(shapes) == len(manual)
        # check that they line up
        for shape, man in zip(shapes, manual):
            assert shape is not None
            assert man is not None
            assert shape.oid == man.oid
            assert shape.__geo_interface__ == man.__geo_interface__


def test_bboxfilter_shapes_outside() -> None:
    """
    Assert that applying the bbox filter to shapes() correctly returns
    no shapes when the bbox is outside the entire shapefile.
    """
    bbox = [-180, 89, -179, 90]
    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups") as sf:
        shapes = sf.shapes(bbox=bbox)  # type: ignore[arg-type]
        assert len(shapes) == 0


def test_bboxfilter_itershapes() -> None:
    """
    Assert that applying the bbox filter to iterShapes() correctly ignores shapes
    that fall outside, and returns those that fall inside.
    """
    bbox = [-122.4, 37.8, -122.35, 37.82]
    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups") as sf:
        # apply bbox filter
        shapes = list(sf.iterShapes(bbox=bbox))
        # manually check bboxes
        manual = shapefile.Shapes()
        for shape in sf.iterShapes():
            assert shape is not None
            if shapefile.bbox_overlap(shape.bbox, bbox):  # type: ignore[arg-type]
                manual.append(shape)
        # compare
        assert len(shapes) == len(manual)
        # check that they line up
        for shape, man in zip(shapes, manual):
            assert shape is not None
            assert man is not None
            assert shape.oid == man.oid
            assert shape.__geo_interface__ == man.__geo_interface__


def test_bboxfilter_shaperecord() -> None:
    """
    Assert that applying the bbox filter to shapeRecord() correctly ignores the shape
    if it falls outside, and returns it if inside.
    """
    inside = (-122.4, 37.8, -122.35, 37.82)
    outside = list(inside)
    outside[0] *= 10
    outside[2] *= 10
    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups") as sf:
        # inside
        shaperec = sf.shapeRecord(0, bbox=inside)
        assert shaperec is not None
        assert shaperec.shape is not None
        assert shaperec.record is not None
        assert shaperec.shape.oid == shaperec.record.oid
        # outside
        assert sf.shapeRecord(0, bbox=outside) is None


def test_bboxfilter_shaperecords() -> None:
    """
    Assert that applying the bbox filter to shapeRecords() correctly ignores shapes
    that fall outside, and returns those that fall inside.
    """
    bbox = shapefile.BBox(-122.4, 37.8, -122.35, 37.82)
    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups") as sf:
        # apply bbox filter
        shaperecs = sf.shapeRecords(bbox=bbox)
        # manually check bboxes
        manual = shapefile.ShapeRecords()
        for shaperec in sf.iterShapeRecords():
            assert shaperec is not None
            assert shaperec.shape is not None
            if shapefile.bbox_overlap(shaperec.shape.bbox, bbox):
                manual.append(shaperec)
        # compare
        assert len(shaperecs) == len(manual)
        # check that they line up
        for shaperec, man in zip(shaperecs, manual):
            # oids
            assert shaperec.shape is not None
            assert shaperec.record is not None
            assert shaperec.shape.oid == shaperec.record.oid
            # same shape as manual
            assert shaperec.shape is not None
            assert man.shape is not None
            assert shaperec.shape.oid == man.shape.oid
            assert shaperec.shape.__geo_interface__ == man.shape.__geo_interface__
            # same record as manual
            assert shaperec.record is not None
            assert man.record is not None
            assert shaperec.record.oid == man.record.oid
            assert shaperec.record == man.record


def test_bboxfilter_itershaperecords() -> None:
    """
    Assert that applying the bbox filter to iterShapeRecords() correctly ignores shapes
    that fall outside, and returns those that fall inside.
    """
    bbox = shapefile.BBox(-122.4, 37.8, -122.35, 37.82)
    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups") as sf:
        # apply bbox filter
        shaperecs = list(sf.iterShapeRecords(bbox=bbox))
        # manually check bboxes
        manual = shapefile.ShapeRecords()
        for shaperec in sf.iterShapeRecords():
            assert shaperec is not None
            assert shaperec.shape is not None
            if shapefile.bbox_overlap(shaperec.shape.bbox, bbox):
                manual.append(shaperec)
        # compare
        assert len(shaperecs) == len(manual)
        # check that they line up
        for shaperec, man in zip(shaperecs, manual):
            # oids
            assert shaperec.shape is not None
            assert shaperec.record is not None
            assert shaperec.shape.oid == shaperec.record.oid
            # same shape as manual
            assert shaperec.shape is not None
            assert man.shape is not None
            assert shaperec.shape.oid == man.shape.oid
            assert shaperec.shape.__geo_interface__ == man.shape.__geo_interface__
            # same record as manual
            assert shaperec.record is not None
            assert man.record is not None
            assert shaperec.record.oid == man.record.oid
            assert shaperec.record == man.record


def test_shaperecords_shaperecord() -> None:
    """
    Assert that shapeRecords returns a list of
    ShapeRecord objects.
    Assert that shapeRecord returns a single
    ShapeRecord at the given index.
    """
    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups") as sf:
        shaperecs = sf.shapeRecords()
        shaperec = sf.shapeRecord(0)
        assert shaperec is not None
        should_match = shaperecs[0]

        # assert record is equal
        assert shaperec.record == should_match.record

        # assert shape is equal
        assert shaperec.shape is not None
        assert should_match.shape is not None
        shaperec_json = shaperec.shape.__geo_interface__
        should_match_json = should_match.shape.__geo_interface__
        assert shaperec_json == should_match_json


def test_shaperecord_shape() -> None:
    """
    Assert that a ShapeRecord object has a shape
    attribute that contains shape data.
    """
    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups") as sf:
        shaperec = sf.shapeRecord(3)
        assert shaperec is not None
        shape = shaperec.shape
        assert shape is not None
        point = shape.points[0]
        assert len(point) == 2


def test_shaperecord_record() -> None:
    """
    Assert that a ShapeRecord object has a record
    attribute that contains record data.
    """
    with shapefile.Reader(f"{shapefiles_dir.as_posix()}/blockgroups") as sf:
        shaperec = sf.shapeRecord(3)
        assert shaperec is not None
        record = shaperec.record
        assert record is not None

        assert record[1:3] == ["060750601001", 4715]


def test_reader_zip_polyylinez_no_m_itershaperecords() -> None:
    """
    Make sure the M field is initialised to None (so the
    fix from the bug in 3.0.2 isn't regressed)!

    Test Polygonz Shapes can be read, even if the m field is missing
    (all the points in this file are 2D only, so this could also be
    saved as a Polygon / type 5 shapefile instead of the shape type
    15 one it currently is).

    REL.zip included with permission: https://github.com/OpenNHM/AvaFrame/issues/1203#issuecomment-4477589128
    Owner: Open Natural Hazard Modelling
    Original source:  https://github.com/OpenNHM/AvaFrameData/blob/main/avaPopeletzbach/
    License CC-BY-4.0
    """
    with shapefile.Reader(
        f"{shapefiles_dir.as_posix()}/REL.zip/REL/releaseArea20090407"
    ) as sf:
        for _shaperec in sf.iterShapeRecords():
            pass


def test_write_field_name_below_limit(tmp_path: Path) -> None:
    filename = str(tmp_path / "test.shp")
    with shapefile.Writer(filename, strict=True) as writer:
        writer.field("a" * 5, "C")  # many under length limit
        writer.field("a" * 9, "C")  # 1 under length limit

    with shapefile.Reader(filename) as reader:
        fields = reader.fields[1:]
        assert len(fields[0][0]) == 5
        assert len(fields[1][0]) == 9


def test_write_field_names_above_limit_non_strict(tmp_path: Path) -> None:
    filename = str(tmp_path / "test.shp")
    with shapefile.Writer(filename, strict=False) as w:
        w.field("a" * 10, "C")  # at length limit
        for length in [11, 20]:  # 1 over, and twice the limit
            with pytest.warns(shapefile.PossibleDataLoss):
                w.field("a" * length, "C")

    with shapefile.Reader(filename) as reader:
        fields = reader.fields[1:]
        assert len(fields[0][0]) == 10
        assert len(fields[1][0]) == 10
        assert len(fields[2][0]) == 10


def test_write_field_names_above_limit_strict(tmp_path: Path) -> None:
    filename = str(tmp_path / "test.shp")
    with shapefile.Writer(filename, strict=True) as writer:
        writer.field("a" * 10, "C")  # at length limit
        for length in [11, 20]:  # at 1 over length limitand twice the limit
            with pytest.raises(ValueError):
                writer.field("a" * length, "C")


def _test_writer_shp_only(shp: Any) -> shapefile.Writer:
    with shapefile.Writer(shp=shp) as writer:
        writer.point(1, 1)
    assert writer.shp and not writer._shx and not writer._dbf
    assert writer.shpNum == 1
    assert len(writer) == 1
    return writer


def _test_writer_shp_only_using_reader(shp: Any) -> None:
    # test that can read shapes
    with shapefile.Reader(shp=shp) as reader:
        assert reader._shp and not reader._shx and not reader._dbf
        assert (reader.numRecords, reader.numShapes) == (None, 0)
        # numShapes is unknown in the absence of shx file
        assert len(reader.shapes()) == 1
    return None


def test_write_shp_only(tmp_path: Path) -> None:
    """
    Assert that specifying just the
    shp argument to the shapefile writer
    creates just a shp file.
    """
    filename = str(tmp_path / "test")
    writer = _test_writer_shp_only(filename + ".shp")

    assert writer.shp.closed is True
    # assert test.shp exists
    assert os.path.exists(filename + ".shp")
    _test_writer_shp_only_using_reader(filename + ".shp")

    # assert test.shx does not exist
    assert not os.path.exists(filename + ".shx")

    # assert test.dbf does not exist
    assert not os.path.exists(filename + ".dbf")


def test_write_shp_only_to_write_only_file_obj(tmp_path: Path) -> None:

    file_path = tmp_path / "test.shp"
    assert not file_path.is_file()

    file_like_obj_wo = file_path.open("wb")
    _test_writer_shp_only(file_like_obj_wo)

    file_like_obj_ro = file_path.open("rb")
    _test_writer_shp_only_using_reader(file_like_obj_ro)


def test_write_shp_shx_only(tmp_path: Path) -> None:
    """
    Assert that specifying just the shp and
    shx argument to the shapefile writer
    creates just a shp and shx file.
    """
    filename = str(tmp_path / "test")
    with shapefile.Writer(shp=filename + ".shp", shx=filename + ".shx") as writer:
        writer.point(1, 1)
    assert writer.shp and writer.shx and not writer._dbf
    assert writer.shpNum == 1
    assert len(writer) == 1
    assert writer.shp.closed is writer.shx.closed is True

    # assert test.shp exists
    assert os.path.exists(filename + ".shp")

    # assert test.shx exists
    assert os.path.exists(filename + ".shx")

    # test that can read shapes and offsets
    with shapefile.Reader(shp=filename + ".shp", shx=filename + ".shx") as reader:
        assert reader.shp and reader.shx and not reader._dbf
        assert (reader.numRecords, reader.numShapes) == (None, 1)
        reader.shape(0)  # trigger reading of shx offsets
        assert len(reader.shx_reader.offsets) == 1
        assert len(reader.shapes()) == 1

    # assert test.dbf does not exist
    assert not os.path.exists(filename + ".dbf")


def test_write_shp_dbf_only(tmp_path: Path) -> None:
    """
    Assert that specifying just the
    shp and dbf argument to the shapefile writer
    creates just a shp and dbf file.
    """
    filename = str(tmp_path / "test")
    with shapefile.Writer(shp=filename + ".shp", dbf=filename + ".dbf") as writer:
        writer.field("field1", "C")  # required to create a valid dbf file
        writer.record("value")
        writer.point(1, 1)
    assert writer.shp and not writer._shx and writer.dbf
    assert writer.shpNum == writer.recNum == 1
    assert len(writer) == 1
    assert writer.shp.closed is writer.dbf.closed is True

    # assert test.shp exists
    assert os.path.exists(filename + ".shp")

    # assert test.dbf exists
    assert os.path.exists(filename + ".dbf")

    # test that can read records and shapes
    with shapefile.Reader(shp=filename + ".shp", dbf=filename + ".dbf") as reader:
        assert reader.shp and not reader._shx and reader.dbf
        assert (reader.numRecords, reader.numShapes) == (1, 0)
        # numShapes is unknown in the absence of shx file
        assert len(reader.records()) == 1
        assert len(reader.shapes()) == 1

    # assert test.shx does not exist
    assert not os.path.exists(filename + ".shx")


def test_write_dbf_only(tmp_path: Path) -> None:
    """
    Assert that specifying just the
    dbf argument to the shapefile writer
    creates just a dbf file.
    """
    filename = str(tmp_path / "test")
    with shapefile.Writer(dbf=filename + ".dbf") as writer:
        writer.field("field1", "C")  # required to create a valid dbf file
        writer.record("value")
    assert not writer._shp and not writer._shx and writer.dbf
    assert writer.recNum == 1
    assert len(writer) == 1
    assert writer.dbf.closed is True

    # assert test.dbf exists
    assert os.path.exists(filename + ".dbf")

    # test that can read records
    with shapefile.Reader(dbf=filename + ".dbf") as reader:
        assert not reader._shp and not reader._shx and reader.dbf
        assert (reader.numRecords, reader.numShapes) == (1, 0)
        assert len(reader.records()) == 1

    # assert test.shp does not exist
    assert not os.path.exists(filename + ".shp")

    # assert test.shx does not exist
    assert not os.path.exists(filename + ".shx")


def test_write_default_shp_shx_dbf(tmp_path: Path) -> None:
    """
    Assert that creating the shapefile writer without
    specifying the shp, shx, or dbf arguments
    creates a set of shp, shx, and dbf files.
    """
    filename = str(tmp_path / "test")
    with shapefile.Writer(filename) as writer:
        writer.field("field1", "C")  # required to create a valid dbf file
        writer.record("value")
        writer.null()

    # assert shp, shx, dbf files exist
    assert os.path.exists(filename + ".shp")
    assert os.path.exists(filename + ".shx")
    assert os.path.exists(filename + ".dbf")


def test_write_pathlike(tmp_path: Path) -> None:
    """
    Assert that path-like objects can be written.
    Similar to test_write_default_shp_shx_dbf.
    """
    filename = tmp_path / "test"
    assert not isinstance(filename, str)
    with shapefile.Writer(filename) as writer:
        writer.field("field1", "C")
        writer.record("value")
        writer.null()
    assert filename.with_suffix(".shp").is_file()
    assert filename.with_suffix(".shx").is_file()
    assert filename.with_suffix(".dbf").is_file()


def test_write_filelike(tmp_path: Path) -> None:
    """
    Assert that file-like objects are written correctly.
    """
    shp = open(str(tmp_path / "test.shp"), mode="wb+")
    shx = open(str(tmp_path / "test.shx"), mode="wb+")
    dbf = open(str(tmp_path / "test.dbf"), mode="wb+")
    with shapefile.Writer(shx=shx, dbf=dbf, shp=shp) as writer:
        writer.field("field1", "C")  # required to create a valid dbf file
        writer.record("value")
        writer.null()

    # test that filelike objects were written correctly
    with shapefile.Reader(shp=shp, shx=shx, dbf=dbf) as reader:
        assert len(reader) == 1
        shape = reader.shape(0)
        assert shape is not None
        assert shape.shapeType == shapefile.NULL


def test_write_close_path(tmp_path: Path) -> None:
    """
    Assert that the Writer close() method
    closes the shp, shx, and dbf files
    on exit, if given paths.
    """
    sf = shapefile.Writer(tmp_path / "test")
    sf.field("field1", "C")  # required to create a valid dbf file
    sf.record("value")
    sf.null()
    sf.close()

    assert sf.shp.closed is True
    assert sf.dbf.closed is True
    assert sf.shx.closed is True

    # test that opens and reads correctly after
    with shapefile.Reader(tmp_path / "test") as reader:
        assert len(reader) == 1
        shape = reader.shape(0)
        assert shape is not None
        assert shape.shapeType == shapefile.NULL


def test_write_close_filelike(tmp_path: Path) -> None:
    """
    Assert that the Writer close() method
    leaves the shp, shx, and dbf files open
    on exit, if given filelike objects.
    """
    shp = open(str(tmp_path / "test.shp"), mode="wb+")
    shx = open(str(tmp_path / "test.shx"), mode="wb+")
    dbf = open(str(tmp_path / "test.dbf"), mode="wb+")
    sf = shapefile.Writer(shx=shx, dbf=dbf, shp=shp)
    sf.field("field1", "C")  # required to create a valid dbf file
    sf.record("value")
    sf.null()
    sf.close()

    assert sf.shp.closed is False
    assert sf.dbf.closed is False
    assert sf.shx.closed is False

    # test that opens and reads correctly after
    with shapefile.Reader(shx=shx, dbf=dbf, shp=shp) as reader:
        assert len(reader) == 1
        shape = reader.shape(0)
        assert shape is not None
        assert shape.shapeType == shapefile.NULL


def test_write_context_path(tmp_path: Path) -> None:
    """
    Assert that the Writer context manager
    closes the shp, shx, and dbf files
    on exit, if given paths.
    """
    with shapefile.Writer(tmp_path / "test") as sf:
        sf.field("field1", "C")  # required to create a valid dbf file
        sf.record("value")
        sf.null()

    assert sf.shp.closed is True
    assert sf.dbf.closed is True
    assert sf.shx.closed is True

    # test that opens and reads correctly after
    with shapefile.Reader(tmp_path / "test") as reader:
        assert len(reader) == 1
        shape = reader.shape(0)
        assert shape is not None
        assert shape.shapeType == shapefile.NULL


def test_write_context_filelike(tmp_path: Path) -> None:
    """
    Assert that the Writer context manager
    leaves the shp, shx, and dbf files open
    on exit, if given filelike objects.
    """
    shp = open(str(tmp_path / "test.shp"), mode="wb+")
    shx = open(str(tmp_path / "test.shx"), mode="wb+")
    dbf = open(str(tmp_path / "test.dbf"), mode="wb+")
    with shapefile.Writer(shx=shx, dbf=dbf, shp=shp) as sf:
        sf.field("field1", "C")  # required to create a valid dbf file
        sf.record("value")
        sf.null()

    assert sf.shp.closed is False
    assert sf.dbf.closed is False
    assert sf.shx.closed is False

    # test that opens and reads correctly after
    with shapefile.Reader(shx=shx, dbf=dbf, shp=shp) as reader:
        assert len(reader) == 1
        shape = reader.shape(0)
        assert shape is not None
        assert shape.shapeType == shapefile.NULL


def test_write_shapefile_extension_ignored(tmp_path: Path) -> None:
    """
    Assert that the filename's extension is
    ignored when creating a shapefile.
    """
    base = "test"
    ext = ".abc"
    filename = str((tmp_path / base).with_suffix(ext))
    with shapefile.Writer(filename) as writer:
        writer.field("field1", "C")  # required to create a valid dbf file

    # assert shp, shx, dbf files exist
    basepath = str(tmp_path / base)
    assert os.path.exists(basepath + ".shp")
    assert os.path.exists(basepath + ".shx")
    assert os.path.exists(basepath + ".dbf")

    # assert test.abc does not exist
    assert not os.path.exists(basepath + ext)


def test_write_record(tmp_path: Path) -> None:
    """
    Test that .record() correctly writes a record using either a list of *args
    or a dict of **kwargs.
    """
    filename = str(tmp_path / "test.shp")
    with shapefile.Writer(filename) as writer:
        writer.autoBalance = True

        writer.field("one", "C")
        writer.field("two", "C")
        writer.field("three", "C")
        writer.field("four", "C")

        values = ["one", "two", "three", "four"]
        writer.record(*values)
        writer.record(*values)

        valuedict = dict(zip(values, values))
        writer.record(**valuedict)
        writer.record(**valuedict)

    with shapefile.Reader(filename) as reader:
        for record in reader.iterRecords():
            assert record == values


def test_write_partial_record(tmp_path: Path) -> None:
    """
    Test that .record() correctly writes a partial record (given only some of the values)
    using either a list of *args or a dict of **kwargs. Should fill in the gaps.
    """
    filename = str(tmp_path / "test.shp")
    with shapefile.Writer(filename) as writer:
        writer.autoBalance = True

        writer.field("one", "C")
        writer.field("two", "C")
        writer.field("three", "C")
        writer.field("four", "C")

        values = ["one", "two"]
        writer.record(*values)
        writer.record(*values)

        valuedict = dict(zip(values, values))
        writer.record(**valuedict)
        writer.record(**valuedict)

    with shapefile.Reader(filename) as reader:
        expected = list(values)
        expected.extend(["", ""])
        for record in reader.iterRecords():
            assert record == expected

        assert len(reader.records()) == 4


def test_write_geojson(tmp_path: Path) -> None:
    """
    Assert that the output of geo interface can be written to json.
    """
    filename = str(tmp_path / "test")
    with shapefile.Writer(filename) as w:
        w.field("TEXT", "C")
        w.field("NUMBER", "N")
        w.field("DATE", "D")
        w.record("text", 123, datetime.date(1898, 1, 30))
        w.record("text", 123, (1998, 1, 30))
        w.record("text", 123, "19980130")
        w.record("text", 123, "-9999999")  # faulty date
        w.record(None, None, None)
        w.null()
        w.null()
        w.null()
        w.null()
        w.null()

    with shapefile.Reader(filename) as r:
        for feat in r:
            assert json.dumps(feat.__geo_interface__)
        assert json.dumps(r.shapeRecords().__geo_interface__)
        assert json.dumps(r.__geo_interface__)


shape_types = [
    k for k in shapefile.SHAPETYPE_LOOKUP.keys() if k != 31
]  # exclude multipatch


@pytest.mark.parametrize("shape_type", shape_types)
def test_write_empty_shapefile(tmp_path: Path, shape_type: int) -> None:
    """
    Assert that can write an empty shapefile, for all different shape types.
    """
    filename = str(tmp_path / "test")
    with shapefile.Writer(filename, shapeType=shape_type) as w:
        w.field("field1", "C")  # required to create a valid dbf file

    with shapefile.Reader(filename) as r:
        # test correct shape type
        assert r.shapeType == shape_type
        # test length 0
        assert len(r) == r.numRecords == r.numShapes == 0
        # test records are empty
        for record in r.iterRecords():
            pass
        assert len(r.records()) == 0
        # test shapes are empty
        assert len(r.shapes()) == 0


def test_write_multipatch(tmp_path: Path) -> None:
    """Duplicates one of the doctests that gets filtered out"""
    w = shapefile.Writer(tmp_path / "multipatch")
    w.field("name", "C")

    w.multipatch(
        [
            [
                (0, 0, 0),
                (0, 0, 3),
                (5, 0, 0),
                (5, 0, 3),
                (5, 5, 0),
                (5, 5, 3),
                (0, 5, 0),
                (0, 5, 3),
                (0, 0, 0),
                (0, 0, 3),
            ],  # TRIANGLE_STRIP for house walls
            [
                (2.5, 2.5, 5),
                (0, 0, 3),
                (5, 0, 3),
                (5, 5, 3),
                (0, 5, 3),
                (0, 0, 3),
            ],  # TRIANGLE_FAN for pointed house roof
        ],
        partTypes=[shapefile.TRIANGLE_STRIP, shapefile.TRIANGLE_FAN],
    )  # one type for each part

    w.record("house1")

    w.close()


DATES = [
    datetime.date(*triple)
    for triple in [
        (2000, 1, 1),
    ]
]


@pytest.mark.parametrize("expected_date", DATES)
def test_round_trip_dbf_date_record(expected_date: datetime.date) -> None:
    stream = io.BytesIO()
    dbf_w = shapefile.DbfWriter(dbf=stream)
    dbf_w.field("Date", "D")
    dbf_w.record(expected_date)
    dbf_w.close()

    dbf_r = shapefile.DbfReader(dbf=stream)
    record = dbf_r.record(0)
    assert record is not None
    assert record[0] == expected_date
    dbf_r.close()


FIELD_VALUE_ERRORS = [
    (" ", 1, "utf-8", "strict"),
]


@pytest.mark.parametrize("value,encoded_len,codec,errors", FIELD_VALUE_ERRORS)
def test_encode_dbf_field_padding_bytes_errors(
    value: str,
    encoded_len: int,
    codec: str,
    errors: str,
) -> None:
    s = io.BytesIO()
    w = shapefile.DbfWriter(dbf=s, encoding=codec, encodingErrors=errors, strict=True)
    w.field("name", "C", size=len(value))
    with pytest.raises(shapefile.DbfStringDataLoss):
        w.record(value)
    w.close()


LONG_FIELD_NAMES = [
    (
        "ÀÀÀÀ०",
        8,
        "utf-8",
        "strict",
    ),  # Encoded bytes are corrupted if truncated to 10 bytes
]


@pytest.mark.parametrize("name,encoded_len,codec,errors", LONG_FIELD_NAMES)
def test_encode_dbf_field_name_truncation(
    name: str,
    encoded_len: int,
    codec: str,
    errors: str,
) -> None:
    stream = io.BytesIO()
    w = shapefile.DbfWriter(
        stream,
        encoding=codec,
        encodingErrors=errors,
        strict=False,
    )
    with pytest.warns(shapefile.PossibleDataLoss):
        w.field(name=name)
    field = w.fields[0]
    assert name.startswith(field.name)
    assert len(w.fields[0].name.encode(codec, errors)) == encoded_len
    w.close()

    r = shapefile.DbfReader(stream, encoding=codec, encodingErrors=errors, strict=False)
    assert r.fields[1].name == field.name
    r.close()


TEST_ENCODING_WARNINGS_FIELD_NAMES = [
    (
        "A",
        2,
        "utf-16-le",
        "strict",
    ),  # Encoded bytes end in null byte (second byte in low end UTF16 code unit)
    (
        "ABC",
        6,
        "utf-16-le",
        "strict",
    ),  # Encoded bytes end in null byte (second byte in low end UTF16 code unit)
    (
        "ABCDE",
        10,
        "utf-16-le",
        "strict",
    ),  # Encoded bytes end in null byte (second byte in low end UTF16 code unit)
]


@pytest.mark.parametrize(
    "name,encoded_len,codec,errors", TEST_ENCODING_WARNINGS_FIELD_NAMES
)
def test_encode_dbf_field_name_padding(
    name: str,
    encoded_len: int,
    codec: str,
    errors: str,
) -> None:
    stream = io.BytesIO()
    w = shapefile.DbfWriter(
        stream,
        encoding=codec,
        encodingErrors=errors,
        strict=True,
    )
    w.field(name=name)
    field = w.fields[0]
    assert name.startswith(field.name)
    assert len(w.fields[0].name.encode(codec, errors)) == encoded_len
    w.close()

    with pytest.warns(shapefile.PossibleDataLoss):
        r = shapefile.DbfReader(
            stream, encoding=codec, encodingErrors=errors, strict=False
        )
    assert r.fields[1].name == field.name
    r.close()


NON_ASCII_FIELD_NAMES = [
    (
        "囊萤映雪",
        8,
        "utf-16-be",
        "strict",
    ),  # Issue 421.  Encoded bytes contain an ascii space (0x20) so by applying
    # encoded.replace(b" ",b"_") the text is corrupted from
    # "囊萤映雪" ("Studying by the light of fireflies and snow")
    # to: "囊萤晟雪" ("Gathering Fireflies and Flourishing Snow")
    # (English translation from Google Translate).
]


@pytest.mark.parametrize("name,encoded_len,codec,errors", NON_ASCII_FIELD_NAMES)
def test_encode_dbf_field_name_corruption(
    name: str,
    encoded_len: int,
    codec: str,
    errors: str,
) -> None:
    stream = io.BytesIO()
    w = shapefile.DbfWriter(
        stream,
        encoding=codec,
        encodingErrors=errors,
        strict=True,
    )
    w.field(name=name)
    field = w.fields[0]
    assert name.startswith(field.name)
    assert len(w.fields[0].name.encode(codec, errors)) == encoded_len
    w.close()

    r = shapefile.DbfReader(stream, encoding=codec, encodingErrors=errors, strict=False)
    assert r.fields[1].name == field.name
    r.close()


TEST_STR_VALUES = (
    LONG_FIELD_NAMES + TEST_ENCODING_WARNINGS_FIELD_NAMES + NON_ASCII_FIELD_NAMES
)


@pytest.mark.parametrize("value,encoded_len,codec,errors", TEST_STR_VALUES)
def test_encode_dbf_field_values(
    value: str,
    encoded_len: int,
    codec: str,
    errors: str,
) -> None:
    stream = io.BytesIO()
    w = shapefile.DbfWriter(
        stream,
        encoding=codec,
        encodingErrors=errors,
        strict=False,
    )
    w.field("name", "C")
    w.record(value)
    w.close()
    WARNS = codec.lower() == "utf-16-le" and value.isascii()
    context = (
        pytest.warns(shapefile.PossibleDataLoss) if WARNS else contextlib.nullcontext()
    )
    with context:
        r = shapefile.DbfReader(
            stream, encoding=codec, encodingErrors=errors, strict=False
        )
        record = r.record(0)
        assert record is not None
        assert record[0] == value
    r.close()


@pytest.fixture
def tmp_latin1_shapefile_shp(tmp_path: Path) -> Path:
    name = "latin1"
    test_shapefile_dir = tmp_path / name
    test_shapefile_dir.mkdir()
    for file in shapefiles_dir.glob("latin1.*"):
        shutil.copy(file, test_shapefile_dir)
    test_shapefile = test_shapefile_dir / f"{name}.shp"
    return test_shapefile


ENCODINGS_AND_CONTEXTS = [
    ("latin1", contextlib.nullcontext()),
    ("utf8", pytest.raises(shapefile.dbfFileException)),
]


@pytest.mark.parametrize("encoding, context", ENCODINGS_AND_CONTEXTS)
def test_read_latin1_shapefile(
    encoding: str,
    context: contextlib.AbstractContextManager[Any],
    tmp_latin1_shapefile_shp: Path,
) -> None:
    """Extend the smoke test in README.md doctests"""

    assert tmp_latin1_shapefile_shp.is_file()

    r = shapefile.Reader(tmp_latin1_shapefile_shp, encoding=encoding)
    with context:
        rec = r.record(0)
    r.close()
    if encoding == "latin1":
        assert rec == [2, "Ñandú"]


@pytest.mark.parametrize("encoding, context", ENCODINGS_AND_CONTEXTS)
def test_read_latin1_shapefile_cpg_file(
    encoding: str,
    context: contextlib.AbstractContextManager[Any],
    tmp_latin1_shapefile_shp: Path,
) -> None:
    """Extend the smoke test in README.md doctests"""

    assert tmp_latin1_shapefile_shp.is_file()

    cpg_file = tmp_latin1_shapefile_shp.with_suffix(".cpg")
    cpg_file.write_text(encoding.upper().replace("_", "-"))

    r = shapefile.Reader(tmp_latin1_shapefile_shp)
    with context:
        rec = r.record(0)
    r.close()
    if encoding == "latin1":
        assert rec == [2, "Ñandú"]


def test_strict_DbfWriter_wont_write_corrupt_short_file() -> None:
    stream = io.BytesIO()

    with pytest.raises(shapefile.dbfFileException):
        w = shapefile.DbfWriter(dbf=stream, strict=True)
        w.field("n", "C", size=1)
        w.record("t")
        stream.write(b"9" * 100)
        w.close()


def test_strict_ShpWriter_wont_write_corrupt_short_file() -> None:
    stream = io.BytesIO()

    with pytest.raises(shapefile.ShapefileException):
        w = shapefile.ShpWriter(shp=stream, strict=True)
        stream.seek(0)
        stream.write(b"9" * 300)  # Header is 100 bytes, so need more than dbf.
        w.shape(
            shapefile.Polygon(lines=[[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 0.0)]])
        )
        w.close()


def test_strict_ShxWriter_wont_write_corrupt_short_file() -> None:
    stream = io.BytesIO()
    shp_writer = shapefile.ShpWriter(io.BytesIO())
    shp_writer.shape(shapefile.PointZ(0, 0, 0, 0, 0))

    with pytest.raises(shapefile.ShapefileException):
        w = shapefile.ShxWriter(shx=stream, shp_writer=shp_writer, strict=True)
        stream.write(b"9" * 200)  # Header is 100 bytes, so need more than dbf.
        w._shx_record(100, (8 + 4 + 4 * 8) // 2)  # Content length of a PointZ
        w.close()


def test_truncate_utf8_str_encoding_raises() -> None:
    s = "🍌"
    encoded = s.encode("utf8")  # Banana emoji utf8-encodes to 4 bytes
    for size in range(1, 4):
        with pytest.raises(ValueError):
            shapefile._truncate_utf8_str_encoding(
                s, encoded, size, allow_empty_str=False
            )


NON_BINARY_ENCODINGS = {
    "zlib_codec",
    "hex_codec",
    "uu_codec",
    "rot_13",
    "base64_codec",
    "bz2_codec",
    "quopri_codec",
}

BINARY_ENCODINGS = set()
for alias in aliases.values():
    alias = alias.lower()
    if alias in NON_BINARY_ENCODINGS:
        continue
    try:
        codecs.lookup(alias)
    except LookupError:
        continue
    BINARY_ENCODINGS.add(alias)


@pytest.mark.parametrize("enc", BINARY_ENCODINGS)
def test_BOM_and_dbf_decoded_pad_bytes(enc: str) -> None:
    BOM, _spaces, _mixed, _nulls = shapefile._BOM_and_dbf_decoded_pad_bytes(b" ", enc)


# The only two known encodings with BOMs (e.g. b'\xff\xfe' and b'\xff\xfe\x00\x00')
@pytest.mark.parametrize("enc", ["utf_16", "utf_32"])
def test_encode_dbf_string_truncating_BOMs(enc: str) -> None:
    with pytest.raises(ValueError):
        # Attempt to truncate encoded ascii space to
        # a shorter byte-string than enc's BOM
        shapefile._encode_dbf_string(" ", size=1, pad_byte=b" ", encoding=enc)


def test_encode_dbf_string_long_str_encodes_to_pad_bytes() -> None:
    with (
        patch(
            "shapefile._BOM_and_dbf_decoded_pad_bytes",
            side_effect=[(b"", {"abc": b" "}, {}, {})],
        ),
    ):
        with pytest.raises(ValueError):  # Multiple code points encode to pad bytes
            shapefile._encode_dbf_string(
                "__abc", size=5, pad_byte=b" ", encoding="ascii"
            )


@pytest.mark.parametrize(
    "args",
    [
        (
            "AB___",
            5,
            b" ",
            None,
            True,
            {},
            {},
            {"_": b" "},
            "Under the given encoding: ",
        ),
        (
            "AB___",
            5,
            b" ",
            None,
            False,
            {},
            {},
            {"_": b" "},
            "Under the given encoding: ",
        ),
        (
            "AB__-",
            5,
            b" ",
            None,
            False,
            {},
            {"_": b" "},
            {"-": b"\x00"},
            "Under the given encoding: ",
        ),
        (
            "AB___",
            5,
            b" ",
            None,
            False,
            {},
            {},
            {"_": b" \x00"},
            "Under the given encoding: ",
        ),
        (
            "ABCDE",
            5,
            b" ",
            lambda b, encoding, encodingErrors: "notAB",
            True,
            {},
            {},
            {},
            "Padded value: ",
        ),
        (
            "ABCDE",
            5,
            b" ",
            lambda b, encoding, encodingErrors: "notAB",
            False,
            {},
            {},
            {},
            "Padded value: ",
        ),
        (
            "AB___",
            5,
            b" ",
            lambda b, encoding, encodingErrors: "notAB",
            False,
            {},
            {},
            {"_": b" "},
            "",
        ),
    ],
)
def test_encode_dbf_string_trimmed_endswith_suffix(args: Any) -> None:
    s, size, pad_byte, decode, strict, first, mixed, last, msg_prefix = args
    ctx = (
        pytest.raises(shapefile.DbfStringDataLoss, match=msg_prefix)
        if strict
        else pytest.warns(shapefile.PossibleDataLoss, match=msg_prefix)
    )
    with (
        patch(
            "shapefile._BOM_and_dbf_decoded_pad_bytes",
            side_effect=[(b"", first, mixed, last)],
        ),
    ):
        with ctx as info:
            shapefile._encode_dbf_string(
                s,
                size=size,
                pad_byte=pad_byte,
                decode=decode,
                encoding="ascii",
                strict=strict,
            )
            if not strict:
                num_warnings = len(info)  # type: ignore[arg-type]
                if decode is None or msg_prefix:
                    assert num_warnings == 1
                else:
                    assert num_warnings == 2


def test_non_strict_decode_C_or_M_field() -> None:
    assert (
        shapefile._decode_C_or_M_field(b=b"abcdefghijklm", strict=False)
        == "abcdefghijklm"
    )


def test_Field_decode_name() -> None:
    b = b" \0 \0 \0 \0_\0"
    with pytest.warns(shapefile.PossibleDataLoss):
        assert shapefile.Field.decode_name(b, "utf_16_le", strict=False) == "_"


def test_Field_from_unchecked() -> None:
    s = "\0 \0 \0 \0 \0 "
    with pytest.warns(shapefile.PossibleDataLoss) as emitted_warnings:
        assert shapefile.Field.from_unchecked(s, strict=False) == shapefile.Field(
            s.replace(" ", "_"), shapefile.FieldType.C, 50, 0
        )
        # Test separate warnings for ascii spaces as well as null bytes
        assert len(emitted_warnings) == 2


def test_Field_from_unchecked_bad_field_type() -> None:
    with pytest.raises(shapefile.dbfFileException):
        shapefile.Field.from_unchecked("abc", field_type="Z")


def test_Field_repr() -> None:
    # Test null bytes visible in name
    s = "\0" * 10
    assert s in repr(shapefile.Field(s, "C", 1, 0))


def test_Array_repr() -> None:
    N = 5
    assert f"[{', '.join(str(i) for i in range(N))}]" == repr(
        shapefile._Array[int]("i", range(N))
    )


L = 3.456
L_SQUARE = [(0, 0), (0, L), (L, L), (L, 0), (0, 0)]


def test_signed_area() -> None:
    assert shapefile.signed_area(L_SQUARE) == -(L**2)


def test_rewind() -> None:
    assert shapefile.rewind([(0, 1), (0, 2), (0, 3)]) == [(0, 3), (0, 2), (0, 1)]


def _centroid(points: Sequence[tuple[float, float]]) -> tuple[float, float]:
    xs, ys = zip(*points)
    N = len(points)
    return sum(xs) / N, sum(ys) / N


def _triangle() -> list[tuple[float, float]]:
    triangle = []
    for theta_deg in [0, 120, 240]:
        theta_rad = 2 * math.pi * theta_deg / 360
        triangle.append((math.cos(theta_rad), math.sin(theta_rad)))
    triangle.append(triangle[0])
    return triangle


def test_triangle_ring_contains_point() -> None:

    triangle = _triangle()
    assert shapefile.ring_contains_point(triangle, _centroid(triangle))
    assert shapefile.ring_contains_point(list(reversed(triangle)), _centroid(triangle))


def test_square_ring_contains_point() -> None:
    assert shapefile.ring_contains_point(L_SQUARE, (L / 2, L / 2))


def _square_wave_topped_trapezium_containing_origin(
    N: int,
) -> list[tuple[float, float]]:
    """To visualise:
    pip install matplotlib, PyQt5

    import matplotlib
    matplotlib.use('QtAgg') #, 'MacOSX', 'WXAgg'
    import matplotlib.pyplot as plt

    x, y = zip(*ring)

    plt.plot(x, y, marker='o')
    plt.xlabel('X')
    plt.ylabel('Y')
    plt.title('Ring')
    plt.grid(True)
    plt.show()
    """
    ring: list[tuple[float, float]] = [(-2 * N - 5, -5)]
    for i in range(-N, N):
        ring.extend(
            [(2 * i - 0.5, -1), (2 * i - 0.5, 1), (2 * i + 0.5, 1), (2 * i + 0.5, -1)]
        )

    ring.append((2 * N + 5, -5))
    ring.append(ring[0])
    return ring


@pytest.mark.parametrize("N", range(1, 15))
def test_ring_contains_point_square_wave_topped_trapezium(N: int) -> None:
    origin = (0, 0)
    point_outside = (-2 * N - 5, 0.02)
    # Trapezium with a square wave top, containing the origin
    ring = _square_wave_topped_trapezium_containing_origin(N)

    assert shapefile.ring_contains_point(ring, origin)
    assert not shapefile.ring_contains_point(ring, point_outside)


def test_ring_sample_square_wrong_orientation() -> None:
    with pytest.raises(shapefile.RingSamplingError):
        shapefile.ring_sample(L_SQUARE, ccw=True)


CONCAVE_QUADRILATERAL = [(1.0, 0.5), (0, 2), (0, 0), (2, 0)]
LAST_TRIPLE = [
    CONCAVE_QUADRILATERAL[-1],
    *CONCAVE_QUADRILATERAL[:2],
    CONCAVE_QUADRILATERAL[-1],
]


def test_ring_sample_concave_quad() -> None:
    with pytest.raises(shapefile.RingSamplingError):
        shapefile.ring_sample(CONCAVE_QUADRILATERAL)
    shapefile.ring_sample(CONCAVE_QUADRILATERAL, ccw=True)


def test_ring_sample_concave_triple_in_quad() -> None:
    # assert sample point taken from the concave part,
    # the only triple with clockwise orientation
    last_triple_centroid = shapefile.ring_sample(LAST_TRIPLE, ccw=False)
    assert last_triple_centroid == _centroid(LAST_TRIPLE[:-1])

    assert not shapefile.ring_contains_point(
        CONCAVE_QUADRILATERAL, last_triple_centroid
    )


def test_ring_contains_ring() -> None:
    assert shapefile.ring_contains_ring(
        [(-10, -10), (-10, 10), (10, 10), (10, -10), (-10, -10)], _triangle()
    )
    assert not shapefile.ring_contains_ring(CONCAVE_QUADRILATERAL, L_SQUARE)


def test_organize_polygon_rings_raises_on_zero_area_ring() -> None:
    with pytest.raises(shapefile.ShapefileException):
        shapefile.organize_polygon_rings(
            [L_SQUARE, [*((i, i) for i in range(5)), (0, 0)]]
        )


def test_Shape_raises_if_given_partTypes_and_not_multipatch() -> None:
    with pytest.raises(shapefile.ShapefileException):
        shapefile.Shape(shapeType=shapefile.POLYGON, partTypes=list(range(8)))


def test_Shape_raises_if_given_points_and_lines() -> None:
    with pytest.raises(shapefile.ShapefileException):
        shapefile.Shape(
            shapeType=shapefile.MULTIPATCH,
            points=L_SQUARE,
            lines=[_triangle(), CONCAVE_QUADRILATERAL],
        )


def test_Shape_raises_if_not_given_points_or_lines() -> None:
    with pytest.raises(shapefile.ShapefileException):
        shapefile.Shape(
            shapeType=shapefile.MULTIPOINTM,
            points=[],
            lines=[],
        )


def test_Null_Shape_raises_if_given_points_or_lines() -> None:
    with pytest.raises(shapefile.ShapefileException):
        shapefile.Shape(shapeType=shapefile.NULL, points=L_SQUARE)

    with pytest.raises(shapefile.ShapefileException):
        shapefile.Shape(
            shapeType=shapefile.NULL, lines=[_triangle(), CONCAVE_QUADRILATERAL]
        )


@pytest.mark.parametrize(
    "shape_type", [shapefile.POINT, shapefile.POINTZ, shapefile.POINTM]
)
def test_single_Point_shapes_need_one_point_only(shape_type: int) -> None:

    with pytest.raises(shapefile.ShapefileException):
        shapefile.Shape(shapeType=shape_type, points=[(0, 0), (1, 1)])

    with pytest.raises(shapefile.ShapefileException):
        shapefile.Shape(
            shapeType=shape_type, lines=[_triangle(), CONCAVE_QUADRILATERAL]
        )


@pytest.mark.parametrize(
    "shape_type", [shapefile.MULTIPOINT, shapefile.MULTIPOINTZ, shapefile.MULTIPOINTM]
)
def test_MultiPoint_shapes_need_points_or_one_line_only(shape_type: int) -> None:

    shapefile.Shape(shapeType=shape_type, points=[(0, 0), (1, 1)])
    shapefile.Shape(shapeType=shape_type, lines=[L_SQUARE])

    with pytest.raises(shapefile.ShapefileException):
        shapefile.Shape(
            shapeType=shape_type, lines=[_triangle(), CONCAVE_QUADRILATERAL]
        )


def test_PointM_takes_m_from_points() -> None:
    point_m = shapefile.Shape(shapeType=shapefile.POINTM, points=[(0.0, 0, 123)])
    assert (123,) == point_m.m


def test_PointZ_takes_m_and_z_from_points() -> None:
    point_z = shapefile.Shape(shapeType=shapefile.POINTZ, points=[(0.0, 0, 123, 456)])
    assert (123,) == point_z.z
    assert (456,) == point_z.m


def test_basic_Shape_repr() -> None:
    polylinem = shapefile.Shape(
        shapeType=shapefile.POLYLINEM, lines=[L_SQUARE], oid=123
    )
    s = repr(polylinem)
    assert s.startswith("Shape")
    assert "123" in s
    assert s.endswith("POLYLINEM")


def test_Shape_lines_3D() -> None:
    polylinez = shapefile.PolylineZ(lines=[[point + (789.0,) for point in L_SQUARE]])
    lines = polylinez.lines_3D
    line = next(lines)
    for point, (x, y, z) in zip(L_SQUARE, line):
        assert (x, y) == point
        assert z == 789.0
    with pytest.raises(StopIteration):
        next(lines)


def _assert_returns_BytesIO(s: Any, tmp_dir: Path | None = None) -> None:
    new_stream, path = shapefile._new_replacement_file_obj(s, tmp_dir)
    assert isinstance(new_stream, io.BytesIO)
    assert path is None


def _assert_returns_NamedTemporaryFile(s: Any, tmp_dir: Path | None = None) -> None:
    assert Path(s.name).exists()
    # new_stream, path = shapefile._new_replacement_file_obj(s, tmp_dir)
    # assert isinstance(new_stream, tempfile._TemporaryFileWrapper)
    # assert path.is_file()


def test_new_replacement_file_obj(tmp_path: Path) -> None:
    s = io.BytesIO()
    for dir_ in (None, tmp_path):
        _assert_returns_BytesIO(s, dir_)
        s.name = ""
        _assert_returns_BytesIO(s, dir_)
        s.name = (tmp_path / "not_a_file_12r3owb3ophi").as_posix()
        _assert_returns_BytesIO(s, dir_)

    path = tmp_path / "some_file.txt"
    s.name = path
    path.touch()
    assert path.is_file()
    _assert_returns_NamedTemporaryFile(s)
    _assert_returns_NamedTemporaryFile(s, tmp_path)


def test_new_replacement_file_warns_and_errs(caplog: Any, tmp_path: Path) -> None:
    caplog.set_level(logging.ERROR)

    class NotABytesIO:
        name: str = ""

    for s in (io.BytesIO(), NotABytesIO()):
        s.name = ""
        caplog.clear()
        with caplog.at_level(logging.WARNING):
            new_stream, path = shapefile._new_replacement_file_obj(
                s,  # type: ignore[arg-type]
                tmp_path,
                _force_replace_file_obj=True,
            )
            assert len(caplog.records) == 1
        s.name = (tmp_path / "not_a_file_12r3owb3ophi").as_posix()
        caplog.clear()
        with caplog.at_level(logging.WARNING):
            new_stream, path = shapefile._new_replacement_file_obj(
                s,  # type: ignore[arg-type]
                tmp_path,
                _force_replace_file_obj=True,
            )
            assert len(caplog.records) == 1
    s = NotABytesIO()
    with pytest.raises(NotImplementedError):
        new_stream, path = shapefile._new_replacement_file_obj(s, tmp_path)  # type: ignore[arg-type]
        assert len(caplog.records) == 1
    s.name = (tmp_path / "not_a_file_12r3owb3ophi").as_posix()
    with pytest.raises(NotImplementedError):
        new_stream, path = shapefile._new_replacement_file_obj(s, tmp_path)  # type: ignore[arg-type]
        assert len(caplog.records) == 1
