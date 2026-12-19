# Copyright (c) 2026 Woody McLendon
# SPDX-License-Identifier: MIT
"""Shareable links (F-05), in headless Chrome.

    uv run --group browser python scripts/browser_links.py [--dist DIR]

Counts the way a person does (a shape drawn with the mouse, a point picked for a circle, a
country, a continent), copies each count's link with Copy link, and opens it in a fresh tab
with nothing remembered: the same number, the same tab, the same detail level, and the
address bar left without the link. Fine travels in the link and is not remembered by the
tab that opens it. Links that are cut short or name a place with no data say so in words.
A row of a file offers no link. Needs CMR in the build; the continent case needs a build
with all of Africa.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Annotated

import typer
from browser_parity import chrome, serve
from rich.console import Console

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ingest.config import ROOT

console = Console()

READY_JS = "() => document.querySelector('#country-pick')?.options.length > 1"
IDLE_JS = "() => !inflight && lastResult && !document.querySelector('#result').hidden"
STATE_JS = """() => ({
    total: lastResult?.total ?? null,
    mode: ['shape', 'radius', 'country', 'file'].find(
        (m) => document.querySelector('#tab-' + m).getAttribute('aria-selected') === 'true'),
    detail,
    stored: localStorage.getItem('detail'),
    hash: location.hash,
    status: document.querySelector('#status').textContent,
    error: document.querySelector('#status').classList.contains('error'),
    share: !document.querySelector('#share').hidden,
    geometry: lastGeometry,
    center: radiusCenter,
    km: radiusKm,
    country: lastCountry,
})"""
# A millionth of a degree, as app.js keeps drawn corners and picked points.
ROUNDED_JS = """(g) => g.coordinates.flat().flat().every(
    (v) => Math.abs(v * 1e6 - Math.round(v * 1e6)) < 1e-6)"""


class Check:
    def __init__(self):
        self.failed = 0

    def __call__(self, name: str, ok: bool, detail="") -> None:
        self.failed += not ok
        mark = "[green]OK[/green]" if ok else f"[red]FAILED[/red] {detail}"
        console.print(f"  {name}: {mark}")


# A phone's share sheet, stood in for: it keeps what the page hands it.
SHEET_JS = """navigator.share = async (data) => { window.shared = data; };"""


def fresh_page(browser, errors: list[str], phone: bool = False):
    """A tab with nothing remembered, as someone opening a link for the first time."""
    size = {"width": 390, "height": 844} if phone else {"width": 1280, "height": 800}
    context = browser.new_context(
        service_workers="block", viewport=size, is_mobile=phone, has_touch=phone
    )
    context.grant_permissions(["clipboard-read", "clipboard-write"])
    if phone:
        context.add_init_script(SHEET_JS)
    page = context.new_page()
    # A hosted copy may carry an analytics beacon; a check must never count as a visit.
    page.route("**/static.cloudflareinsights.com/**", lambda route: route.abort())
    page.route("**/cdn-cgi/rum*", lambda route: route.abort())
    page.on("pageerror", lambda e: errors.append(str(e)))
    return page


def ready(page, url: str) -> None:
    page.goto(url)
    page.wait_for_function(READY_JS, timeout=60000)


def counted(page) -> dict:
    page.wait_for_function(IDLE_JS, timeout=120000)
    return page.evaluate(STATE_JS)


def copy_link(page) -> str:
    page.click("#share-link")
    page.wait_for_selector("#share-done", state="visible", timeout=5000)
    return page.evaluate("() => navigator.clipboard.readText()")


def map_point(page, fx: float, fy: float) -> tuple[float, float]:
    box = page.locator(".maplibregl-canvas").bounding_box()
    return box["x"] + box["width"] * fx, box["y"] + box["height"] * fy


def open_link(browser, link: str, errors: list[str]) -> dict:
    page = fresh_page(browser, errors)
    try:
        ready(page, link)
        page.wait_for_function(
            "() => (!inflight && lastResult) || document.querySelector('#status.error')",
            timeout=120000,
        )
        return page.evaluate(STATE_JS)
    finally:
        page.context.close()


def same_count(check: Check, name: str, sent: dict, got: dict, mode: str) -> None:
    check(
        f"{name}: the link opens the same number",
        got["total"] == sent["total"] and got["total"] is not None,
        f"{got['total']} != {sent['total']}",
    )
    check(f"{name}: in the {mode} tab", got["mode"] == mode, got["mode"])
    check(f"{name}: same detail", got["detail"] == sent["detail"], got["detail"])
    check(f"{name}: the address bar no longer holds the link", got["hash"] == "", got["hash"])
    check(f"{name}: no error", not got["error"], got["status"])


def run(url: str) -> int:
    from playwright.sync_api import sync_playwright

    check = Check()
    errors: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=chrome(), headless=True)
        page = fresh_page(browser, errors)
        ready(page, url)
        africa = page.evaluate(
            "() => [...document.querySelector('#country-pick').options]"
            ".some((o) => o.value === 'continent:Africa')"
        )

        console.print("A shape drawn with the mouse")
        page.evaluate("() => map.jumpTo({center: [11.52, 3.87], zoom: 8})")
        page.click("#tab-shape")
        page.click("#draw")
        for fx, fy in [(0.55, 0.35), (0.8, 0.38), (0.78, 0.7), (0.58, 0.65)]:
            page.mouse.click(*map_point(page, fx, fy))
            page.wait_for_timeout(150)
        page.click("#finish")
        sent = counted(page)
        check(
            "its corners are kept to a millionth of a degree",
            page.evaluate(ROUNDED_JS, sent["geometry"]),
        )
        link = copy_link(page)
        check("Copy link puts the link on the clipboard", "#shape=" in link, link)
        check("the link says the detail", link.endswith("&detail=normal"), link)
        got = open_link(browser, link, errors)
        same_count(check, "shape", sent, got, "shape")
        check(
            "shape: the same corners",
            json.dumps(got["geometry"]) == json.dumps(sent["geometry"]),
        )

        console.print("The same shape at Fine")
        page.click("#detail-fine")
        sent_fine = counted(page)
        link_fine = copy_link(page)
        check("the link says Fine", link_fine.endswith("&detail=fine"), link_fine)
        got = open_link(browser, link_fine, errors)
        same_count(check, "shape at Fine", sent_fine, got, "shape")
        check("Fine from a link is not remembered", got["stored"] != "fine", got["stored"])
        page.click("#detail-normal")
        counted(page)

        console.print("A shape drawn with a side over 180 degrees long")
        page.evaluate(
            """() => queryPopulation(roundShape({coordinates: [
                [[-100, 0], [120, 0], [120, 10], [-100, 10], [-100, 0]]]}))"""
        )
        sent = counted(page)
        short = page.evaluate(
            """() => lastGeometry.coordinates[0].every(
                ([x], i, ring) => !i || Math.abs(x - ring[i - 1][0]) <= 180)"""
        )
        check("it gets corners along the long sides", short, sent["geometry"])
        inside = page.evaluate(
            """() => lastResult.cells.every((c) => {
                const lng = h3.cellToLatLng(c.h3)[1];
                return lng > -105 && lng < 125;
            })"""
        )
        check("it counts the side it was drawn on", inside)
        same_count(check, "long sides", sent, open_link(browser, copy_link(page), errors), "shape")

        console.print("A circle round a picked point")
        page.click("#tab-radius")
        page.click("#pick-point")
        page.mouse.click(*map_point(page, 0.68, 0.5))
        sent = counted(page)
        check(
            "the point is kept to a millionth of a degree",
            page.evaluate(ROUNDED_JS, {"coordinates": [[sent["center"]]]}),
        )
        link = copy_link(page)
        circle_link = link
        check("a circle's link", "#circle=" in link, link)
        got = open_link(browser, link, errors)
        same_count(check, "circle", sent, got, "radius")
        check(
            "circle: same center and radius",
            got["center"] == sent["center"] and got["km"] == sent["km"],
        )

        console.print("A country and a continent")
        page.click("#tab-country")
        page.select_option("#country-pick", "CMR")
        sent = counted(page)
        link = copy_link(page)
        check("a country's link", link.endswith("#country=CMR&detail=normal"), link)
        same_count(check, "country", sent, open_link(browser, link, errors), "country")
        if africa:
            page.select_option("#country-pick", "continent:Africa")
            sent = counted(page)
            link = copy_link(page)
            check("a continent's link", "#continent=Africa&" in link, link)
            same_count(check, "continent", sent, open_link(browser, link, errors), "country")
        else:
            console.print("  continent: [yellow]skipped (the build lacks part of Africa)[/yellow]")

        console.print("Links that cannot be counted")
        base = url.split("#")[0]
        cases = {
            "a shape cut short": (link_fine[: len(link_fine) // 2], "link.bad"),
            "a shape cut just before its detail": (link_fine.split("&")[0], "link.bad"),
            "a circle cut in its radius": (circle_link.split("&")[0][:-1], "link.bad"),
            "a circle cut in its detail": (circle_link[:-3], "link.bad"),
            "a point past the pole": (f"{base}#circle=95,10,5", "link.bad"),
            "a place with no data": (f"{base}#country=XYZ", "link.noPlace"),
            "an unknown detail level": (f"{base}#country=CMR&detail=huge", "link.bad"),
        }
        for name, (bad, key) in cases.items():
            got = open_link(browser, bad, errors)
            said = page.evaluate("(k) => t(k)", key)
            check(
                f"{name}: says so in words", got["error"] and got["status"] == said, got["status"]
            )
            check(f"{name}: no count", got["total"] is None, got["total"])

        console.print("On a phone: Share, with the share icon, opens the share sheet")
        phone = fresh_page(browser, errors, phone=True)
        ready(phone, link)
        sent = counted(phone)
        shows = phone.evaluate(
            """() => ['icon-sheet', 'text-sheet', 'icon-copy', 'text-copy'].map(
                (id) => getComputedStyle(document.querySelector('#share-' + id)).display !== 'none')"""
        )
        check(
            "it says Share, with the share icon, not Copy link",
            shows == [True, True, False, False],
            shows,
        )
        phone.evaluate("() => document.querySelector('#share-link').click()")
        phone.wait_for_function("() => window.shared", timeout=5000)
        shared = phone.evaluate("() => ({...window.shared, link: linkFor()})")
        check("the sheet gets the link", shared["url"] == shared["link"], shared)
        check(
            "and nothing but the link (an iPhone's Copy would copy words too)",
            sorted(k for k in shared if k != "link") == ["url"],
            sorted(shared),
        )
        check("nothing is copied without the sheet", phone.is_hidden("#share-done"))
        check("phone: the same number", sent["total"] is not None)
        phone.context.close()
        shows = page.evaluate(
            """() => ['icon-sheet', 'text-sheet', 'icon-copy', 'text-copy'].map(
                (id) => getComputedStyle(document.querySelector('#share-' + id)).display !== 'none')"""
        )
        check("on a computer it says Copy link", shows == [False, False, True, True], shows)

        console.print("A row of a file offers no link")
        rows = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {"name": name},
                    "geometry": {"type": "Polygon", "coordinates": ring},
                }
                for name, ring in [
                    ("Yaoundé", [[[11.42, 3.78], [11.62, 3.78], [11.62, 3.98], [11.42, 3.78]]]),
                    ("Douala", [[[9.65, 3.95], [9.8, 3.95], [9.8, 4.1], [9.65, 3.95]]]),
                ]
            ],
        }
        where = Path(tempfile.mkdtemp(prefix="tally-links-"))
        try:
            (where / "two.geojson").write_text(json.dumps(rows))
            page.click("#tab-file")
            page.set_input_files("#file-input", str(where / "two.geojson"))
            page.wait_for_function(
                "() => fileSet && !fileSet.running && fileSet.rows.every((r) => r.result)",
                timeout=120000,
            )
            page.evaluate("() => pickRow(0)")
            state = counted(page)
            check("a picked row has no Share", not state["share"])
        finally:
            shutil.rmtree(where)

        browser.close()
    check("no script errors", not errors, errors[:3])
    return check.failed


def main(
    dist: Annotated[Path, typer.Option(help="Built static site to test")] = ROOT / "dist",
) -> None:
    if not (dist / "packs" / "catalog.json").exists():
        raise typer.BadParameter(f"{dist} has no packs/catalog.json; run build_static.py")
    if not any(dist.glob("packs/CMR.*.tlyp.gz")):
        raise typer.BadParameter("the build needs CMR")
    if not chrome():
        raise typer.BadParameter("no Chrome or Chromium found")
    server, url = serve(dist)
    try:
        failed = run(url)
    finally:
        server.shutdown()
    if failed:
        console.print(f"[red]{failed} check(s) failed[/red]")
        raise typer.Exit(code=1)
    console.print("[green]every link opens the count it was copied from[/green]")


if __name__ == "__main__":
    typer.run(main)
