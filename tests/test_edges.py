# Copyright (c) 2026 Woody McLendon
# SPDX-License-Identifier: MIT
"""The edge of a shape counted in finer cells (ingest/edges.py, F-52): the cells it gives are
exactly the ones whose centers are inside, whatever the shape."""

import h3
import pytest
from static_parity import DRAWN, box, ring, shapes

from ingest import edges
from ingest.resolve import EDGE_COARSE, edge_resolution, resolve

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


def test_the_level_an_edge_is_counted_at():
    assert [edge_resolution(r, 9) for r in range(3, 10)] == [EDGE_COARSE] * 3 + [9] * 4
    assert edge_resolution(8, 8) == 8, "never past the data"


def test_a_ring_round_a_pole_is_left_to_h3():
    cap = {"type": "Polygon", "coordinates": [[[x, 80] for x in range(-180, 180, 10)]]}
    cap["coordinates"][0].append([-180, 80])
    assert edges.goes_round_a_pole(cap)
    assert not any(edges.goes_round_a_pole(g) for g in TRICKY.values())
