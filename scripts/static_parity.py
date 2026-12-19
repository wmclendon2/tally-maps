# Copyright (c) 2026 Woody McLendon
# SPDX-License-Identifier: MIT
"""Expected answers for the static demo, computed the API's way, to check web/static.js against.

    uv run python scripts/static_parity.py [--packs dist/packs] > expected.json

Resolves a fixed set of polygons with api/resolve.py (the API's own resolver, no database)
and sums the cells from the packs decoded in Python. web/static.js must give the same
resolution, cell counts and totals for each: run `TallyStatic.query` on the same polygons
in the demo page and compare (scripts/browser_parity.py does that in headless Chrome).
Covers one-part and multi-part countries, cross-border boxes, islands, open ocean, a
sub-cell polygon, the Fine step and longitudes past 180; and, since F-28, real areas with
ragged outlines (reference/parity_shapes.geojson) and drawn shapes that are not boxes, on
every continent with people. Nothing here is a stored answer: every total is worked out from the
packs at run time, so a data or counting change needs no edit. A case whose countries are not in the pack directory
is skipped, so the same list works for a three-country demo and for the full set.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Annotated

import typer

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from packstore import PackStore

from ingest.config import ROOT
from ingest.resolve import TooManyCells, resolve

# Real areas, by the "case" in their properties: speaker areas from Glottography (CC BY
# 4.0, credited in the file and in NOTICE.md), their outlines as published.
SHAPES = ROOT / "reference" / "parity_shapes.geojson"


def ring(lng, lat, radius_km, corners=48):
    """A circle as the app draws one: longitudes run on past 180."""
    dlat = radius_km / 111.195
    dlng = dlat / math.cos(math.radians(lat))
    turns = [2 * math.pi * i / corners for i in range(corners)]
    pts = [[lng + dlng * math.cos(a), lat + dlat * math.sin(a)] for a in turns]
    return [*pts, pts[0]]


def square(w, s, e, n):
    return [[w, s], [e, s], [e, n], [w, n], [w, s]]


# Drawn shapes a box cannot stand for.
DRAWN = {
    "taveuni-circle": {"type": "Polygon", "coordinates": [ring(179.95, -16.85, 50)]},
    # One part half over the other: the people in both are counted once (fccc220).
    "yaounde-overlapping-parts": {
        "type": "MultiPolygon",
        "coordinates": [[square(11.42, 3.78, 11.56, 3.98)], [square(11.49, 3.78, 11.63, 3.98)]],
    },
    # The middle of the city cut out.
    "yaounde-hole": {
        "type": "Polygon",
        "coordinates": [square(11.42, 3.78, 11.62, 3.98), ring(11.52, 3.87, 4)],
    },
}
# Strips about 170 m wide, as a file of road or pipeline buffers holds: few hexagon centers
# inside and a very long edge. At Fine the edge alone passes the limit, so both must refuse.
STRIPS = {
    "type": "MultiPolygon",
    "coordinates": [[square(9.0, s, 15.0, s + 0.0015)] for s in (3 + i * 0.03 for i in range(105))],
}

# name: (west, south, east, north) or the name of a shape above, detail
CASES = {
    "yaounde": ((11.42, 3.78, 11.62, 3.98), 0),
    "yaounde-fine": ((11.42, 3.78, 11.62, 3.98), 1),
    "cameroon": ((8.5, 2.0, 16.0, 13.0), 0),
    "garoua-boulai-border": ((14.3, 5.6, 14.8, 6.1), 0),
    "bangui": ((18.45, 4.3, 18.65, 4.45), 0),
    "sao-paulo": ((-46.83, -23.75, -46.37, -23.4), 0),
    "rio-fine": ((-43.8, -23.1, -43.1, -22.75), 1),
    "brazil-southeast": ((-50.0, -25.0, -40.0, -18.0), 0),
    "brazil": ((-74.0, -34.0, -34.0, 5.3), 0),
    "ocean": ((-30.0, -10.0, -29.0, -9.0), 0),
    "brasilia-tiny": ((-47.88, -15.795, -47.879, -15.794), 0),
    # Added 2026-10-13, for the countries packed beyond CMR/CAF/BRA.
    "lagos": ((3.2, 6.35, 3.6, 6.7), 0),  # NGA is two parts
    "nigeria": ((2.6, 4.2, 14.7, 13.9), 0),  # needs both NGA parts and its neighbors
    "addis-ababa-fine": ((38.65, 8.9, 38.9, 9.1), 1),  # ETH is two parts
    "mauritius": ((57.3, -20.55, 57.82, -19.95), 0),  # an island: most cells are sea
    "mahe-fine": ((55.35, -4.8, 55.55, -4.55), 1),  # SYC, the smallest pack
    "kinshasa-brazzaville": ((15.1, -4.5, 15.5, -4.15), 0),  # COD/COG across the river
    "busia-border": ((34.0, 0.35, 34.25, 0.55), 0),  # KEN/UGA
    # Added 2026-11-05 (F-39): longitudes past 180, as a circle or a drawn shape gives them.
    "taveuni-across-180": ((179.7, -17.1, 180.3, -16.5), 0),  # FJI on both sides of the line
    "lau-past-180": ((181.0, -18.4, 181.4, -18.0), 0),  # FJI, every corner past the line
    # Added 2026-12-15 (F-28): beyond Africa and Brazil, and beyond boxes.
    "barbareno": ("barbareno", 0),  # Santa Barbara's coast, 108 corners
    "barbareno-fine": ("barbareno", 1),
    "nooksack-fine": ("nooksack", 1),  # Surrey, Abbotsford and Bellingham
    "western-abenaki": ("western-abenaki", 0),  # Vermont and southern Quebec
    "basque": ("basque", 0),  # across the Pyrenees
    "basque-fine": ("basque", 1),
    "gagauz-fine": ("gagauz", 1),  # Moldova and Ukraine
    "laghuu": ("laghuu", 0),  # two parts on the border of Vietnam and China, few people
    "bundeli": ("bundeli", 0),  # central India
    "bhojpuri-fine": ("bhojpuri", 1),  # crowded land on the border of India and Nepal
    "nuuk": ((-52.2, 64.0, -51.0, 64.5), 0),  # fjords and islands
    "detroit-windsor": ((-83.3, 42.15, -82.8, 42.5), 0),  # both files hold people here
    "taveuni-circle-fine": ("taveuni-circle", 1),
    "yaounde-overlapping-parts": ("yaounde-overlapping-parts", 0),
    "yaounde-hole": ("yaounde-hole", 0),
    # Added 2026-12-18 (F-53): sides of exactly 180 degrees, right round the world, and wide in
    # the far north, where H3's own fill fails.
    "half-the-world": ((-60.0, 0.0, 120.0, 2.0), 0),
    "half-the-world-fine": ((-60.0, 0.0, 120.0, 2.0), 1),
    "round-the-world": ((-180.0, -60.0, 180.0, 75.0), 0),
    "wide-north": ((-60.0, 60.0, 60.0, 85.0), 0),
    "strips": ("cameroon-strips", 0),
    "strips-fine": ("cameroon-strips", 1),
}
# The countries each case needs; a case runs only when all of them are packed.
NEEDS = {
    "yaounde": {"CMR"},
    "yaounde-fine": {"CMR"},
    "cameroon": {"CMR"},
    "garoua-boulai-border": {"CMR", "CAF"},
    "bangui": {"CAF"},
    "sao-paulo": {"BRA"},
    "rio-fine": {"BRA"},
    "brazil-southeast": {"BRA"},
    "brazil": {"BRA"},
    "ocean": set(),
    "brasilia-tiny": {"BRA"},
    "lagos": {"NGA"},
    "nigeria": {"NGA"},
    "addis-ababa-fine": {"ETH"},
    "mauritius": {"MUS"},
    "mahe-fine": {"SYC"},
    "kinshasa-brazzaville": {"COD", "COG"},
    "busia-border": {"KEN", "UGA"},
    "taveuni-across-180": {"FJI"},
    "lau-past-180": {"FJI"},
    "barbareno": {"USA"},
    "barbareno-fine": {"USA"},
    "nooksack-fine": {"CAN", "USA"},
    "western-abenaki": {"CAN", "USA"},
    "basque": {"ESP", "FRA"},
    "basque-fine": {"ESP", "FRA"},
    "gagauz-fine": {"MDA", "UKR"},
    "laghuu": {"CHN", "VNM"},
    "bundeli": {"IND"},
    "bhojpuri-fine": {"IND", "NPL"},
    "nuuk": {"GRL"},
    "detroit-windsor": {"CAN", "USA"},
    "taveuni-circle-fine": {"FJI"},
    "yaounde-overlapping-parts": {"CMR"},
    "yaounde-hole": {"CMR"},
    "half-the-world": set(),
    "half-the-world-fine": set(),
    "round-the-world": set(),
    "wide-north": set(),
    "strips": {"CMR"},
    "strips-fine": {"CMR"},
}


def box(w, s, e, n):
    return {"type": "Polygon", "coordinates": [square(w, s, e, n)]}


def shapes() -> dict:
    """{name: geometry} of every case that is not a box."""
    features = json.loads(SHAPES.read_text())["features"]
    return {
        **{f["properties"]["case"]: f["geometry"] for f in features},
        **DRAWN,
        "cameroon-strips": STRIPS,
    }


def expected(store: PackStore) -> dict:
    """{case: the API's answer from these packs} for every case whose countries are packed."""
    base = max(e["max_resolution"] for e in store.entries.values())
    named = shapes()
    out = {}
    for name, (area, detail) in CASES.items():
        if not NEEDS[name] <= set(store.entries):
            continue
        geo = named[area] if isinstance(area, str) else box(*area)
        try:
            r = resolve(geo, base, detail=detail)
        except TooManyCells as exc:
            out[name] = {"geometry": geo, "detail": detail, "refused": str(exc)}
            continue
        people = store.count_shape(r)
        out[name] = {
            "geometry": geo,
            "detail": detail,
            "resolution": r.resolution,
            "cell_count": len(r.cells),
            "populated_cells": len(people),
            "total": sum(people.values()),
        }
    return out


def main(
    packs: Annotated[Path, typer.Option(help="Pack directory with catalog.json")] = ROOT
    / "dist"
    / "packs",
) -> None:
    json.dump(expected(PackStore(packs)), sys.stdout, indent=1)


if __name__ == "__main__":
    typer.run(main)
