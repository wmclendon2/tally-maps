# Copyright (c) 2026 Woody McLendon
# SPDX-License-Identifier: MIT
"""Count a shape's edge in finer cells than it is drawn in (F-52): the Python reference for
the walk web/static.js does.

split(geometry, shown, finest) gives the cells at `shown` wholly inside (every center at
`finest` under them is inside) and the edge cells, each with the coarsest cells under it that
are wholly inside. Their descendants at `finest` together are exactly the cells whose centers
are inside (h3.geo_to_cells at `finest`), for a fraction of the cells.

How it decides. Every center at `finest` under a cell lies within reach() of the cell's
center. If no side of the shape meets the box round that cap, all those centers are on the same
side as the cell's own, so it counts in full or not at all. Otherwise its 7 children are tried,
each against only the sides their parent kept. Whether a child's center is inside comes from
its parent's: each side crossed on the straight way between the two flips its ring.

A ring that goes round a pole has no inside on a flat map: goes_round_a_pole() finds those.
"""

from __future__ import annotations

import math
from itertools import pairwise

import h3

# Largest distance from a cell's center to a child's center, per level, radians (radii.js), +2%.
STEP = [
    d * 1.02
    for d in (0.14338, 0.054513, 0.020622, 0.0077951, 0.0029464, 0.0011137, 0.00042091,
              0.00015909, 0.000060129)
]  # fmt: skip
LONG_SIDE = 120  # degrees of longitude between corners added to a longer side


def reach(res: int, finest: int) -> float:
    return sum(STEP[res:finest])


def open_ring(ring: list) -> list:
    """A ring drawn right round the world (a box from -180 to 180), with corners added along
    its long sides. A side of over 180 degrees is read as crossing the 180th meridian, as files
    write a shape across it (+179 to -179), so this one would fold to no width at all. The app
    adds corners to any long side as it is drawn (shortSides in web/static.js)."""
    x0 = ring[0][0]
    flat = all(abs((p[0] - x0 + 180) % 360 - 180) < 1e-6 for p in ring)
    if not flat or all(abs(p[0] - x0) < 180 for p in ring):
        return ring
    out = [ring[0]]
    for a, b in pairwise(ring):
        n = max(1, math.ceil(abs(b[0] - a[0]) / LONG_SIDE))
        out += [[a[k] + (b[k] - a[k]) * i / n for k in (0, 1)] for i in range(1, n)]
        out.append(b)
    return out


def _compile(geometry: dict):
    """The shape's sides with continuous longitudes, and each ring's part and role."""
    polys = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
    sides, rings = [], []  # (x1, y1, x2, y2, ring id); (part, is a hole)
    for part, poly in enumerate(polys):
        for k, ring in enumerate(poly):
            x, y = ring[0][:2]
            start = len(sides)
            for p in [*ring[1:], ring[0]]:
                nx = p[0]
                while nx - x > 180:
                    nx -= 360
                while nx - x < -180:
                    nx += 360
                if (nx, p[1]) != (x, y):
                    sides.append((x, y, nx, p[1], len(rings)))
                x, y = nx, p[1]
            xs = [x for s in sides[start:] for x in (s[0], s[2])]
            if xs and max(xs) - min(xs) > 360 + 1e-6:
                raise ValueError("the shape goes more than once round the world")
            rings.append((part, k > 0))
    return sides, rings


def goes_round_a_pole(geometry: dict) -> bool:
    """Whether a ring's longitudes run all the way round instead of coming back."""
    polys = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
    for ring in (r for poly in polys for r in poly):
        turned = 0.0
        for a, b in zip(ring, [*ring[1:], ring[0]], strict=True):
            step = b[0] - a[0]
            # A side of exactly 180 keeps its sign, or a box 180 wide would add up to a turn.
            turned += step if abs(step) <= 180 else (step + 540) % 360 - 180
        if abs(turned) > 180:
            return True
    return False


def crosses_180(geometry: dict) -> bool:
    """Whether a side runs across the 180th meridian (its longitudes step by over 180)."""
    polys = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
    return any(
        abs(b[0] - a[0]) > 180
        for poly in polys
        for ring in poly
        for a, b in zip(ring, [*ring[1:], ring[0]], strict=True)
    )


def _rings_around(sides, x, y) -> frozenset:
    odd: set[int] = set()
    for x1, y1, x2, y2, ring in sides:
        if (y1 > y) != (y2 > y):
            at = x1 + (y - y1) / (y2 - y1) * (x2 - x1)
            for k in (-720, -360, 0, 360, 720):
                if x + k < at:
                    odd ^= {ring}
    return frozenset(odd)


def _inside(rings, ids) -> bool:
    holes = {rings[i][0] for i in ids if rings[i][1]}
    return any(not rings[i][1] and rings[i][0] not in holes for i in ids)


def _half_width(lat, r) -> float:
    if abs(lat) + math.degrees(r) >= 90:
        return 180.0
    q = math.sin(r) / math.cos(math.radians(lat))
    return 180.0 if q >= 1 else math.degrees(math.asin(q))


def _near(sides, cx, cy, hx, hy):
    if hx >= 60:
        return sides
    out = []
    for side in sides:
        x1, y1, x2, y2, _ = side
        ay, by = y1 - cy, y2 - cy
        if (ay > hy and by > hy) or (ay < -hy and by < -hy):
            continue
        k = round(((x1 + x2) / 2 - cx) / 360) * 360
        ax, bx = x1 - cx - k, x2 - cx - k
        if (ax > hx and bx > hx) or (ax < -hx and bx < -hx):
            continue
        dx, dy = bx - ax, by - ay
        if abs(ax * dy - ay * dx) > abs(dy) * hx + abs(dx) * hy:
            continue
        out.append(side)
    return out


def _flip(ids, sides, px, py, x, y, wide) -> frozenset:
    dx, dy = x - px, y - py
    flips: set[int] = set()
    for x1, y1, x2, y2, ring in sides:
        base = round(((x1 + x2) / 2 - px) / 360) * 360
        for t in (-360, 0, 360) if wide else (0,):
            ax, ay, bx, by = x1 - px - base + t, y1 - py, x2 - px - base + t, y2 - py
            if (dx * ay - dy * ax >= 0) == (dx * by - dy * bx >= 0):
                continue
            ex, ey = bx - ax, by - ay
            if (ey * ax - ex * ay >= 0) == (ex * (dy - ay) - ey * (dx - ax) >= 0):
                continue
            flips ^= {ring}
    return ids ^ flips if flips else ids


def split(
    geometry: dict, shown: int, finest: int, *, deep: bool = True
) -> tuple[list[str], dict[str, list[str]]]:
    """([cells at `shown` wholly inside], {edge cell at `shown`: [cells under it, inside]}).

    Without `deep`, the edge cells are only found, not split: how many hexagons it would draw.
    """
    sides, rings = _compile(geometry)
    whole: list[str] = []
    edges: dict[str, list[str]] = {}

    def down(cell, res, x, y, ids, near, hx, under):
        if res == finest or not near:
            if _inside(rings, ids):
                if res > shown:
                    under.append(cell)
                elif res == shown:
                    whole.append(cell)
                else:
                    whole.extend(h3.cell_to_children(cell, shown))
            return
        if res == shown:
            under = edges.setdefault(cell, [])
            if not deep:
                return
        for kid in h3.cell_to_children(cell, res + 1):
            ky, kx = h3.cell_to_latlng(kid)
            kx -= 360 if kx - x > 180 else -360 if kx - x < -180 else 0
            inner = _flip(ids, near, x, y, kx, ky, hx >= 60)
            r = reach(res + 1, finest)
            w = _half_width(ky, r)
            kept = near
            if res + 1 < finest:
                kept = _near(near, kx, ky, w, math.degrees(r) * 1.0001)
            down(kid, res + 1, kx, ky, inner, kept, w, under)

    for cell in h3.get_res0_cells():
        y, x = h3.cell_to_latlng(cell)
        r = reach(0, finest)
        w = _half_width(y, r)
        near = _near(sides, x, y, w, math.degrees(r) * 1.0001)
        down(cell, 0, x, y, _rings_around(sides, x, y), near, w, None)
    return whole, edges
