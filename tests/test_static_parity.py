# Copyright (c) 2026 Woody McLendon
# SPDX-License-Identifier: MIT
"""The parity cases themselves (scripts/static_parity.py): each can run, and the borrowed
shapes are credited. browser_parity.py compares the answers, which needs built packs."""

import json

import h3
import pytest
from static_parity import CASES, NEEDS, SHAPES, box, shapes

from ingest.resolve import TooManyCells, resolve


def test_every_case_says_what_it_needs_and_resolves():
    assert set(CASES) == set(NEEDS)
    named = shapes()
    for name, (area, detail) in CASES.items():
        geo = named[area] if isinstance(area, str) else box(*area)
        if name == "strips-fine":  # its edge alone crosses more than the limit
            with pytest.raises(TooManyCells, match="less detail"):
                resolve(geo, 9, detail=detail)
            continue
        assert resolve(geo, 9, detail=detail).cells, name


def test_every_shape_is_used():
    assert set(shapes()) == {area for area, _ in CASES.values() if isinstance(area, str)}


def test_borrowed_shapes_are_small_and_credited():
    doc = json.loads(SHAPES.read_text())
    assert "Glottography" in doc["_source"] and "CC BY 4.0" in doc["_license"]
    assert "Glottography/asher2007world" in (SHAPES.parent.parent / "NOTICE.md").read_text()
    assert SHAPES.stat().st_size < 50_000


def test_overlapping_parts_do_overlap_and_the_hole_is_a_hole():
    named = shapes()
    parts = named["yaounde-overlapping-parts"]["coordinates"]
    a, b = (set(h3.geo_to_cells({"type": "Polygon", "coordinates": p}, 8)) for p in parts)
    assert a & b
    outer, hole = named["yaounde-hole"]["coordinates"]
    whole = h3.geo_to_cells({"type": "Polygon", "coordinates": [outer]}, 8)
    cut = h3.geo_to_cells({"type": "Polygon", "coordinates": [outer, hole]}, 8)
    assert 0 < len(cut) < len(whole)
