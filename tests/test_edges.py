# Copyright (c) 2026 Woody McLendon
# SPDX-License-Identifier: MIT
"""The edge of a shape counted in finer cells (ingest/edges.py, F-52): the cells it gives are
exactly the ones whose centers are inside, whatever the shape."""

from itertools import pairwise

import h3
import pytest
from static_parity import DRAWN, box, ring, shapes

from ingest import edges
from ingest.resolve import EDGE_COARSE, cover, edge_resolution, resolve

TRICKY = {
    "box": box(11.42, 3.78, 11.62, 3.98),
    "sliver": {
        "type": "Polygon",
        "coordinates": [[[11.0, 3.0], [12.0, 4.0], [12.0, 4.004], [11.0, 3.0]]],
    },
    "high-north": {"type": "Polygon", "coordinates": [ring(15.6, 78.2, 60)]},
    "across-180": box(179.6, -17.2, 180.4, -16.4),
    "bowtie": {
        "type": "Polygon",
        "coordinates": [[[11.0, 3.0], [11.4, 3.4], [11.4, 3.0], [11.0, 3.4], [11.0, 3.0]]],
    },
    **DRAWN,
    **{k: g for k, g in shapes().items() if k in ("laghuu", "gagauz", "barbareno")},
}


def flat(whole, edge, res) -> list[str]:
    cells = [*whole, *(c for kids in edge.values() for c in kids)]
    return [k for c in cells for k in h3.cell_to_children(c, res)]


@pytest.mark.parametrize("name", TRICKY)
@pytest.mark.parametrize("shown", [5, 6, 7])
def test_the_cells_are_those_whose_centers_are_inside(name, shown):
    geometry = resolve(TRICKY[name], 9).geometry  # longitudes wrapped, as it is counted
    got = flat(*edges.split(geometry, shown, 8), 8)
    assert len(got) == len(set(got)), "no one is counted twice"
    assert set(got) == set(h3.geo_to_cells(geometry, 8))


def test_an_edge_cell_holds_only_cells_under_it():
    whole, edge = edges.split(TRICKY["box"], 6, 9)
    assert not set(whole) & set(edge)
    for cell, kids in edge.items():
        assert all(h3.cell_to_parent(k, 6) == cell for k in kids)


def test_normal_and_fine_count_the_same_people():
    for geometry in (TRICKY["box"], box(8.5, 2.0, 16.0, 13.0), box(9.0, 3.0, 12.0, 6.0)):
        normal, fine = resolve(geometry, 9), resolve(geometry, 9, detail=1)
        assert fine.resolution == normal.resolution + 1
        assert fine.edge_resolution == normal.edge_resolution
        finest = normal.edge_resolution
        assert set(flat(*normal.split(), finest)) == set(flat(*fine.split(), finest))


def _inside(geometry, cell) -> bool:
    """The even-odd rule on one ring, longitudes kept beside its first corner."""
    ring = geometry["coordinates"][0]
    near = lambda x: (x - ring[0][0] + 540) % 360 - 180
    lat, lng = h3.cell_to_latlng(cell)
    x, odd = near(lng), False
    for a, b in pairwise(ring):
        if (a[1] > lat) != (b[1] > lat):
            at = near(a[0]) + (lat - a[1]) / (b[1] - a[1]) * (near(b[0]) - near(a[0]))
            odd ^= x < at
    return odd


def test_a_thin_shape_across_180_keeps_the_cells_h3_leaves_out():
    sliver = {
        "type": "Polygon",
        "coordinates": [
            [[179.94, -11.3293], [-179.778, -11.1885], [-179.778, -11.1862], [179.94, -11.3293]]
        ],
    }
    assert edges.crosses_180(sliver)
    got = set(cover(sliver, 8))
    around = {n for c in got for n in h3.grid_disk(c, 2)}
    assert got == {c for c in around if _inside(sliver, c)}
    assert len(got) > len(h3.geo_to_cells(sliver, 8)), "h3 is fixed: cover() can use it again"


def test_the_level_an_edge_is_counted_at():
    assert [edge_resolution(r, 9) for r in range(3, 10)] == [EDGE_COARSE] * 3 + [9] * 4
    assert edge_resolution(8, 8) == 8, "never past the data"


def test_a_box_180_wide_is_not_taken_for_one_round_a_pole():
    for west in (-180, -90, -60, 0):
        half = box(west, 0, west + 180, 2)
        assert not edges.goes_round_a_pole(half)
    normal, fine = resolve(box(-60, 0, 120, 2), 9), resolve(box(-60, 0, 120, 2), 9, detail=1)
    assert set(flat(*normal.split(), 7)) == set(flat(*fine.split(), 7))


@pytest.mark.parametrize("west", [-180, 0, -360])
def test_a_box_round_the_world_is_the_whole_way_round(west):
    cells = set(cover(resolve(box(west, -60, west + 360, 75), 9).geometry, 3))
    around = h3.uncompact_cells(h3.get_res0_cells(), 3)
    assert cells == {c for c in around if -60 < h3.cell_to_latlng(c)[0] < 75}


def test_a_side_across_180_in_a_file_still_crosses_it():
    jump = {"type": "Polygon", "coordinates": [[[179, -17], [-179, -17], [-179, -16], [179, -16]]]}
    jump["coordinates"][0].append([179, -17])
    assert resolve(jump, 9).cells == resolve(box(179, -17, 181, -16), 9).cells


def test_more_than_once_round_the_world_is_refused():
    ring = [[x, 0] for x in range(0, 401, 100)] + [[x, 5] for x in range(400, -1, -100)] + [[0, 0]]
    with pytest.raises(ValueError, match="round the world"):
        resolve({"type": "Polygon", "coordinates": [ring]}, 9)


def test_finding_the_edge_without_splitting_it():
    whole, edge = edges.split(TRICKY["box"], 6, 9)
    found = edges.split(TRICKY["box"], 6, 9, deep=False)
    assert found == (whole, {c: [] for c in edge})


def test_a_ring_round_a_pole_is_left_to_h3():
    cap = {"type": "Polygon", "coordinates": [[[x, 80] for x in range(-180, 180, 10)]]}
    cap["coordinates"][0].append([-180, 80])
    assert edges.goes_round_a_pole(cap)
    assert not any(edges.goes_round_a_pole(g) for g in TRICKY.values())
