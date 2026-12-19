# Copyright (c) 2026 Woody McLendon
# SPDX-License-Identifier: MIT
"""Polygon -> H3 cells at a resolution that fits the request: the Python reference for the
rule web/static.js implements in the browser (scripts/browser_parity.py checks the two agree)."""

from __future__ import annotations

from dataclasses import dataclass

import h3

from ingest import edges
from ingest.config import MIN_RESOLUTION

# What the automatic pick aims for. "Normal" detail lands here; it is a target, not a
# limit, so the resolution it chooses does not depend on the caller's ceiling.
AUTO_TARGET_CELLS = 4000
# Hard ceiling on one response. A continent at res 4 is ~33,000 cells and about 1.7 MB,
# which is the largest thing worth drawing; beyond that we refuse rather than ship
# tens of megabytes to a phone.
MAX_CELLS_LIMIT = 40000
MAX_CELLS_DEFAULT = MAX_CELLS_LIMIT
# How many levels finer than the automatic pick a caller may ask for.
MAX_DETAIL = 2
# The level a shape's edge is counted at (F-52). Counting every hexagon by its center took in
# villages outside a big shape and left out some inside it (Normal was over 5% off for 7% of
# 18,375 real areas; now 0.1%). Full detail for a shape Normal shows at res 6 or finer, up to
# about 144,000 km2; res 7 beyond, where full detail would take tens of megabytes.
EDGE_FULL_FROM = 6
EDGE_COARSE = 7


class TooManyCells(ValueError):
    pass


@dataclass(frozen=True)
class Resolved:
    resolution: int
    cells: list[str]  # H3 indexes as hex strings: the cells whose centers are inside
    approx_area_km2: float
    geometry: dict
    edge_resolution: int

    def split(self) -> tuple[list[str], dict[str, list[str]]]:
        """What is counted: the cells wholly inside, and each edge cell with the finer cells
        under it that are inside. scripts/packstore.py count_shape adds up the people."""
        if self.edge_resolution <= self.resolution or edges.goes_round_a_pole(self.geometry):
            return self.cells, {}
        whole, edge = edges.split(self.geometry, self.resolution, self.edge_resolution)
        # An edge with no one's center inside it is a shape smaller than a cell: its one cell.
        return (whole, edge) if whole or any(edge.values()) else (self.cells, {})


def edge_resolution(normal: int, base_resolution: int) -> int:
    """The level a shape's edge is counted at, from the level Normal shows it at: the same for
    Fine, so both give one total, whatever is drawn."""
    return min(base_resolution, 9 if normal >= EDGE_FULL_FROM else EDGE_COARSE)


def _wrap_longitudes(coords: list) -> list:
    """Coordinates with every longitude back in [-180, 180], in a new list.

    A polygon fill leaves out whatever lies past 180 with no error, and a circle or a shape
    drawn across the 180th meridian runs past it (F-39: a 50 km circle on Taveuni lost 39%
    of its people). Wrapped, the ring jumps from +179 to -179, which H3 reads as crossing.
    """
    if isinstance(coords[0], (int, float)):
        lng = coords[0]
        return [(lng + 180) % 360 - 180 if abs(lng) > 180 else lng, *coords[1:]]
    return [_wrap_longitudes(c) for c in coords]


def _geometry(geojson: dict) -> dict:
    """Unwrap Feature/FeatureCollection to a single Polygon or MultiPolygon."""
    t = geojson.get("type")
    if t == "Feature":
        return _geometry(geojson["geometry"])
    if t == "FeatureCollection":
        feats = geojson.get("features", [])
        if len(feats) != 1:
            raise ValueError("FeatureCollection must contain exactly one feature")
        return _geometry(feats[0]["geometry"])
    if t not in ("Polygon", "MultiPolygon"):
        raise ValueError(f"geometry must be a Polygon or MultiPolygon, got {t!r}")
    polys = [geojson["coordinates"]] if t == "Polygon" else geojson["coordinates"]
    polys = [_wrap_longitudes([edges.open_ring(ring) for ring in rings]) for rings in polys]
    return {"type": t, "coordinates": polys[0] if t == "Polygon" else polys}


def cover(geometry: dict, res: int) -> list[str]:
    """Cells whose centers lie inside the shape, each once.

    h3 fills a MultiPolygon part by part and lists a cell once per part that holds it, so
    where parts overlap (a file's "nested shells": one part drawn inside another) the cell
    would be counted twice. static.js's cover() never lists one twice either.

    Across the 180th meridian h3 leaves out some cells of thin or self-crossing shapes (of
    2,969 random ones 519, by an independent test, where the walk in edges.py was right every
    time), and it fails on some wide shapes in the far north, so the walk does every shape but
    one round a pole, as in static.js.
    """
    if not edges.goes_round_a_pole(geometry):
        return edges.split(geometry, res, res)[0]
    try:
        return list(dict.fromkeys(h3.geo_to_cells(geometry, res)))
    except h3.H3FailedError as exc:
        raise ValueError("the shape reaches too close to the North or South Pole") from exc


def polygon_area_km2(geometry: dict) -> float:
    """Rough area from a coarse H3 cover; only used to pick a resolution."""
    # Res 3 cells (~12,000 km^2) on the polygon, plus its boundary cells, over-estimate
    # small polygons badly, so refine: take the finest res whose cover stays small.
    for res in range(MIN_RESOLUTION, 10):
        cells = cover(geometry, res)
        n = len(cells)
        if n >= 20 or res == 9:
            return sum(h3.cell_area(c, "km^2") for c in cells) if n else 0.0
    return 0.0


def choose_resolution(area_km2: float, base_resolution: int, max_cells: int) -> int:
    """Finest resolution in [MIN_RESOLUTION, base] whose expected cell count fits."""
    for res in range(base_resolution, MIN_RESOLUTION - 1, -1):
        if area_km2 / h3.average_hexagon_area(res, "km^2") <= max_cells:
            return res
    return MIN_RESOLUTION


def auto_resolution(geometry: dict, base_resolution: int, area_km2: float) -> int:
    """The resolution "Normal" detail uses: finest whose real cover stays near the target.

    choose_resolution works from an estimated area, which undershoots on thin shapes, so
    the estimate is verified against an actual cover and stepped coarser if it was wrong.
    """
    resolution = choose_resolution(area_km2, base_resolution, AUTO_TARGET_CELLS)
    while resolution > MIN_RESOLUTION and len(cover(geometry, resolution)) > AUTO_TARGET_CELLS:
        resolution -= 1
    return resolution


def drawn_cells(geometry: dict, resolution: int, normal: int, base_resolution: int) -> int:
    """How many hexagons the map would draw: those wholly inside and every one the edge
    crosses, which for a long thin shape is many times those whose centers are inside."""
    finest = edge_resolution(normal, base_resolution)
    if finest <= resolution or edges.goes_round_a_pole(geometry):
        return len(cover(geometry, resolution))
    whole, edge = edges.split(geometry, resolution, finest, deep=False)
    return len(whole) + len(edge)


def resolve(
    geojson: dict,
    base_resolution: int,
    *,
    resolution: int | None = None,
    detail: int = 0,
    max_cells: int = MAX_CELLS_DEFAULT,
) -> Resolved:
    """Cells whose centers lie inside the polygon, at an explicit or auto-chosen resolution.

    `detail` steps that many levels finer than the automatic pick, so "Fine" is always one
    level above "Normal" rather than a side effect of a larger cell budget. It stops at the
    source's base resolution: the pyramid only rolls coarser, so there is nothing below it
    and asking anyway would return no rows at all rather than more detail.

    Detail changes what is drawn, not the count: see Resolved.split and edge_resolution.
    """
    geometry = _geometry(geojson)
    max_cells = min(max_cells, MAX_CELLS_LIMIT)
    # Costs a polyfill per level, so it is measured once and shared with auto_resolution.
    area = polygon_area_km2(geometry)
    explicit = resolution is not None
    if explicit:
        if not MIN_RESOLUTION <= resolution <= base_resolution:
            raise ValueError(f"resolution must be between {MIN_RESOLUTION} and {base_resolution}")
        normal = resolution
    else:
        if not 0 <= detail <= MAX_DETAIL:
            raise ValueError(f"detail must be between 0 and {MAX_DETAIL}")
        normal = auto_resolution(geometry, base_resolution, area)
        resolution = min(normal + detail, base_resolution)
    cells = cover(geometry, resolution)
    needs = len(cells)
    if needs <= max_cells:
        needs = drawn_cells(geometry, resolution, normal, base_resolution)
        if needs > MAX_CELLS_LIMIT and not explicit:
            # Normal picks its own level, so it may go coarser for the edge; Fine stays one finer.
            while (
                normal > MIN_RESOLUTION
                and drawn_cells(geometry, normal, normal, base_resolution) > MAX_CELLS_LIMIT
            ):
                normal -= 1
            if min(normal + detail, base_resolution) != resolution:
                resolution = min(normal + detail, base_resolution)
                cells = cover(geometry, resolution)
                needs = drawn_cells(geometry, resolution, normal, base_resolution)
    if needs > max_cells:
        # Never quietly answer at a different resolution than the one asked for: the caller
        # would get a coarser number with no way to tell, and "Fine" would silently become
        # "Normal" again. Say what happened and what would work instead.
        hint = (
            "Try a smaller area."
            if resolution <= MIN_RESOLUTION
            else "Try less detail, or a smaller area."
        )
        raise TooManyCells(
            f"That area needs {needs:,} cells at H3 resolution {resolution}, "
            f"over the {max_cells:,} cell limit. {hint}"
        )
    if not cells:
        # Tiny polygon with no cell center inside: use the cell containing its first vertex.
        ring = (
            geometry["coordinates"][0]
            if geometry["type"] == "Polygon"
            else geometry["coordinates"][0][0]
        )
        lng, lat = ring[0][:2]
        cells = [h3.latlng_to_cell(lat, lng, resolution)]
    finest = max(resolution, edge_resolution(normal, base_resolution))
    return Resolved(resolution, sorted(cells), area, geometry, finest)
