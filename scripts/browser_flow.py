# Copyright (c) 2026 Woody McLendon
# SPDX-License-Identifier: MIT
"""One real user flow through Tally, in headless Chrome, step by step: the check to run
before every commit (the `verify` skill runs it).

    uv run --group browser python scripts/browser_flow.py [--dist DIR]

Without --dist it builds the app as it is now (web/ and Cameroon's pack, which must be in
data/packs/) into a fresh folder, so it never tests an old dist/. Then it does what a person
does: open Tally, draw a shape over Yaounde with the mouse, read the count and its heatmap,
switch to Fine, save the count as CSV, copy the link, and open that link in a new tab. Each
count is checked against ingest/resolve.py over the same packs. It prints every step as
passed, broken (with why) or skipped (because a step it needs broke), and exits 1 if any
broke. A broken step leaves a screenshot, whose path it prints.

The basemap's host is reached if the network allows; without it the app starts on its plain
map, which the report notes but does not count as broken. The analytics beacon is blocked.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Annotated

import typer
from browser_parity import chrome, serve
from packstore import PackStore
from rich.console import Console

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ingest.config import ROOT
from ingest.resolve import resolve

console = Console()

READY_JS = "() => document.querySelector('#country-pick')?.options.length > 1"
IDLE_JS = "() => !inflight && lastResult && !document.querySelector('#result').hidden"
CELLS_JS = "() => map.getSource('population-cells')?.serialize().data.features.length ?? 0"
# Over Yaounde at zoom 8: big enough that Fine is a level finer than Normal.
CENTER, ZOOM = [11.52, 3.87], 8
CORNERS = [(0.55, 0.35), (0.8, 0.38), (0.78, 0.7), (0.58, 0.65)]


class Broken(Exception):
    """A step did not do what a person would expect."""


def expect(ok: bool, why: str) -> None:
    if not ok:
        raise Broken(why)


def wait(page, js: str, seconds: int, what: str) -> None:
    """Wait for something a person would see; if it never comes, say what in words."""
    from playwright.sync_api import TimeoutError as PageTimeout

    try:
        page.wait_for_function(js, timeout=seconds * 1000)
    except PageTimeout:
        raise Broken(f"{what} (waited {seconds} s)") from None


def reference(store: PackStore, geometry: dict, detail: int) -> int:
    """The count ingest/resolve.py gives for the same shape over the same packs."""
    base = max(e["max_resolution"] for e in store.entries.values())
    r = resolve(geometry, base, detail=detail)
    return round(sum(store.count_shape(r).values()))


def build(where: Path) -> Path:
    """The app as it is now, with Cameroon, in a fresh folder."""
    if not any((ROOT / "data" / "packs").glob("CMR.*.tlyp.gz")):
        raise typer.BadParameter(
            "Cameroon's pack is not in data/packs/: build it with `make packs COUNTRIES=CMR`"
        )
    dist = where / "dist"
    done = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_static.py"), "--country", "CMR",
         "--out", str(dist)],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )  # fmt: skip
    if done.returncode:
        console.print(done.stdout[-2000:], done.stderr[-2000:])
        raise typer.Exit("the build failed")
    return dist


class Flow:
    """Runs steps in order; a step that broke makes the ones that need it skip."""

    def __init__(self, page, shots: Path):
        self.page, self.shots = page, shots
        self.results: list[tuple[str, str, str]] = []
        self.done: set[str] = set()
        self.errors: list[str] = []
        page.on("pageerror", lambda e: self.errors.append(str(e)))

    def step(self, name: str, needs: tuple[str, ...], run: Callable[[], str]) -> None:
        missing = [n for n in needs if n not in self.done]
        if missing:
            self.results.append((name, "skipped", f"needs: {', '.join(missing)}"))
            return
        seen = len(self.errors)
        try:
            note = run() or ""
            expect(len(self.errors) == seen, f"page error: {'; '.join(self.errors[seen:])}")
        except Exception as e:  # noqa: BLE001 - every failure is a broken step, reported
            why = str(e).splitlines()[0] if str(e) else type(e).__name__
            if not isinstance(e, Broken):
                why = f"{type(e).__name__}: {why}"
                tb = traceback.extract_tb(e.__traceback__)[-1]
                why += f" (at {Path(tb.filename).name}:{tb.lineno})"
            shot = self.shots / f"{len(self.results) + 1:02d}-{name.replace(' ', '-')}.png"
            try:
                self.page.screenshot(path=str(shot))
                why += f"; screenshot {shot}"
            except Exception as shot_error:  # noqa: BLE001 - still report the step
                why += f"; no screenshot ({type(shot_error).__name__})"
            self.results.append((name, "broken", why))
            return
        self.done.add(name)
        self.results.append((name, "passed", note))


def run_flow(url: str, store: PackStore, shots: Path) -> list[tuple[str, str, str]]:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=chrome(), headless=True)
        context = browser.new_context(
            service_workers="block", viewport={"width": 1280, "height": 800}, accept_downloads=True
        )
        context.grant_permissions(["clipboard-read", "clipboard-write"])
        # A build may be a hosted copy's; a check must never count as a visit.
        context.route("**/static.cloudflareinsights.com/**", lambda route: route.abort())
        context.route("**/cdn-cgi/rum*", lambda route: route.abort())
        page = context.new_page()
        flow = Flow(page, shots)
        state: dict = {}

        def point(fx: float, fy: float) -> tuple[float, float]:
            box = page.locator(".maplibregl-canvas").bounding_box()
            return box["x"] + box["width"] * fx, box["y"] + box["height"] * fy

        def status() -> str:
            return page.locator("#status").text_content() or ""

        def open_tally() -> str:
            page.goto(url)
            wait(page, READY_JS, 60, "the country list did not fill")
            wait(
                page, "() => typeof map !== 'undefined' && map.loaded()", 60, "the map did not load"
            )
            expect(page.is_visible("#tab-shape"), "the Shape tab is not on screen")
            # The plain map (BLANK_STYLE) has no sprite or glyphs; the basemap has both.
            blank = page.evaluate("() => !map.getStyle().sprite && !map.getStyle().glyphs")
            return "plain map: the basemap's host was not reached" if blank else ""

        def draw() -> str:
            page.evaluate(f"() => map.jumpTo({{center: {CENTER}, zoom: {ZOOM}}})")
            page.click("#tab-shape")
            page.click("#draw")
            for fx, fy in CORNERS:
                page.mouse.click(*point(fx, fy))
                page.wait_for_timeout(150)
            expect(page.is_visible("#finish"), "Finish did not appear after four corners")
            page.click("#finish")
            wait(page, "() => document.querySelector('#finish').hidden", 5,
                 "Finish did nothing: the drawing stayed open")  # fmt: skip
            wait(page, IDLE_JS + " || document.querySelector('#status.error')", 60,
                 "no count appeared after Finish")  # fmt: skip
            expect(not page.is_visible("#status.error"), f"an error on screen: {status()}")
            return ""

        def count() -> str:
            total = page.evaluate("() => lastResult.total")
            shown = page.locator("#total").text_content() or ""
            expect(total > 0, f"the count is {total}")
            expect(shown.replace(",", "") == str(total), f"the panel shows {shown!r}, not {total}")
            expect(page.is_visible(".count-value .est"), '"(est.)" is not beside the count')
            cells = page.evaluate(CELLS_JS)
            expect(cells > 0, "the heatmap has no hexagons")
            geometry = page.evaluate("() => lastGeometry")
            want = reference(store, geometry, 0)
            expect(total == want, f"the count is {total}, ingest/resolve.py says {want}")
            # A hexagon the edge cuts holds only the people inside the shape, and says so.
            said = page.evaluate(
                """() => [true, false].map((cut) => {
                    const cell = lastResult.cells.find((c) => !!c.cut === cut);
                    if (!cell) return null;
                    showHex({ lngLat: map.getCenter(), features: [{ properties: { ...cell } }] });
                    const words = document.querySelector('.maplibregl-popup-content').textContent;
                    popup.remove();
                    return words;
                })"""
            )
            expect(
                said[0] and "part of your area" in said[0] and "in this hexagon" in (said[1] or ""),
                f"pointing at a cut and a whole hexagon says {said}",
            )
            state.update(total=total, cells=cells, geometry=geometry,
                         resolution=page.evaluate("() => lastResult.resolution"))  # fmt: skip
            return f"{total:,} people, {cells:,} hexagons"

        def fine() -> str:
            expect(page.is_enabled("#detail-fine"), "Fine is disabled for this shape")
            page.click("#detail-fine")
            wait(page, f"() => !inflight && lastResult && lastResult.resolution > {state['resolution']}",
                 60, "no finer count appeared after Fine")  # fmt: skip
            total = page.evaluate("() => lastResult.total")
            cells = page.evaluate(CELLS_JS)
            want = reference(store, state["geometry"], 1)
            expect(total == want, f"Fine counts {total}, ingest/resolve.py says {want}")
            expect(
                cells > state["cells"],
                f"Fine shows {cells} hexagons, Normal showed {state['cells']}",
            )
            state.update(fine_total=total)
            return f"{total:,} people, {cells:,} hexagons"

        def save_csv() -> str:
            with page.expect_download(timeout=15000) as d:
                page.click("#export-csv")
            text = Path(d.value.path()).read_text("utf-8-sig")
            lines = text.strip().splitlines()
            expect(len(lines) == 2, f"the CSV has {len(lines)} lines, not a header and a row")
            head = lines[0].split(",")
            expect("population_estimate" in head, f"no population_estimate column: {head}")
            row = dict(zip(head, lines[1].split(","), strict=False))
            got = row.get("population_estimate")
            expect(
                got == str(state["fine_total"]),
                f"the CSV says {got}, the panel {state['fine_total']}",
            )
            return d.value.suggested_filename

        def copy_link() -> str:
            expect(page.is_visible("#share-link"), "Copy link is not on screen")
            page.click("#share-link")
            page.wait_for_selector("#share-done", state="visible", timeout=5000)
            link = page.evaluate("() => navigator.clipboard.readText()")
            expect("#shape=" in link and link.endswith("&detail=fine"), f"the link is {link!r}")
            state.update(link=link)
            return f"{len(link)} characters"

        def open_link() -> str:
            other = context.new_page()
            try:
                other.on("pageerror", lambda e: flow.errors.append(str(e)))
                other.goto(state["link"])
                wait(other, READY_JS, 60, "the new tab's country list did not fill")
                wait(other, "() => (!inflight && lastResult) || document.querySelector('#status.error')",
                     60, "the link opened no count")  # fmt: skip
                said = other.locator("#status").text_content() or ""
                expect(not other.is_visible("#status.error"), f"an error on screen: {said}")
                total = other.evaluate("() => lastResult.total")
                expect(
                    total == state["fine_total"],
                    f"it opens {total}, the link was made at {state['fine_total']}",
                )
                expect(
                    other.evaluate("() => location.hash") == "", "the link stays in the address bar"
                )
                return f"{total:,} people"
            finally:
                other.close()

        flow.step("open Tally", (), open_tally)
        flow.step("draw a shape", ("open Tally",), draw)
        flow.step("read the count", ("draw a shape",), count)
        flow.step("switch to Fine", ("read the count",), fine)
        flow.step("save as CSV", ("switch to Fine",), save_csv)
        flow.step("copy the link", ("switch to Fine",), copy_link)
        flow.step("open the link in a new tab", ("copy the link",), open_link)
        browser.close()
        return flow.results


def main(
    dist: Annotated[
        Path | None,
        typer.Option(help="A built site to test; without it, builds the app as it is now"),
    ] = None,
) -> None:
    where = Path(tempfile.mkdtemp(prefix="tally-flow-"))
    shots = where / "screenshots"
    shots.mkdir()
    site = dist or build(where)
    store = PackStore(site / "packs")
    if "CMR" not in store.entries:
        raise typer.BadParameter("the build needs Cameroon (CMR)")
    server, url = serve(site)
    try:
        results = run_flow(url, store, shots)
    finally:
        server.shutdown()
    color = {"passed": "green", "broken": "red", "skipped": "yellow"}
    for name, outcome, note in results:
        line = f"  [{color[outcome]}]{outcome.upper():8}[/{color[outcome]}] {name}"
        console.print(line + (f": {note}" if note else ""), soft_wrap=True)
    broken = sum(outcome == "broken" for _, outcome, _ in results)
    skipped = sum(outcome == "skipped" for _, outcome, _ in results)
    if broken:
        also = f", {skipped} skipped after it" if skipped else ""
        console.print(
            f"[red]{broken} of {len(results)} steps broke{also}[/red] (screenshots in {where})"
        )
        raise typer.Exit(1)
    shutil.rmtree(where, ignore_errors=True)
    console.print(f"[green]all {len(results)} steps passed[/green]")


if __name__ == "__main__":
    typer.run(main)
