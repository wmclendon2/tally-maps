# Verifying the data

Five checks, from "is the total right?" to "are people in the right places?". They read
the built packs in `data/packs/` (or a built `dist/`), and the overlap audit the rasters;
`make verify`, `make parity`, `make countries-check` and `make overlaps` run them.

| Check | Script | Catches |
| --- | --- | --- |
| Country totals | `verify_country.py` | Lost or double-counted people, broken packs |
| City positions | `verify_cities.py` | Shifted, flipped or misregistered rasters |
| User flow | `browser_flow.py` | A change that breaks the main path: drawing, counting, Fine, saving, sharing |
| Browser parity | `browser_parity.py` | `static.js` drifting from `ingest/resolve.py` |
| Country picker and memory | `browser_countries.py` | Wrong country totals in the browser, memory growth |
| Files | `browser_files.py` | A format misread, a row dropped or wrong, a saved file disagreeing with the list |
| Links | `browser_links.py` | A shared link opening a different count, or a cut-short one counting less |
| Outline overlaps | `audit_overlaps.py` | People counted in two countries where their outlines overlap |

Two one-off studies sit beside them, run with research code that is not in the repo: Meta
against WorldPop and against census counts ([F-32](#meta-and-worldpop-compared-f-32-2026-12-14)),
and 18,965 real areas through the counter ([F-34, F-35](#real-areas-through-the-counter-f-34-f-35-2026-12-14)).
They led to the move to WorldPop ([F-36](#worldpop-everywhere-f-36)).

## Country totals

```bash
uv run python scripts/verify_country.py --country CMR
```

Rather than trusting that a pack's cells are its country's, this queries the country's own
geoBoundaries outline as a shape, the way a user would, and reconciles the answer exactly:

```
polygon_total == tagged_total - border_loss + cross_border_gain
```

`border_loss` is the country's cells whose centers fall outside its outline, and
`cross_border_gain` is the neighbors' cells whose centers fall inside it. It then checks
that every pyramid level sums to the same total, and that the total matches the catalog.

- It sums every pack that holds a covered cell, as `static.js` does, and checks each
  part's hashes, header, footprint and per-level totals.
- The default resolution is base − 2 (7 for Meta). The outline is filled whole: Cameroon
  takes 3 s, Tanzania 3 minutes, and Brazil and South Africa are the slowest because their
  outlines are detailed.
- Cameroon: polygon 26,619,950, gain 338,993, loss 213,945. An independent database
  built from the same rasters gave identical figures (2026-10-13). With whole people
  (2026-10-18): polygon 26,619,953, loss 213,944.
- Small islands show a large "net border error" at resolution 7 (Seychelles −26%, Mayotte
  −24%, Comoros −14%, Cape Verde −10%) because coarse cell centers fall in the sea. The
  identity still balances.
- Outlines split at the 180° meridian (Fiji, Kiribati, New Zealand) are covered piece
  by piece since 2026-11-01 (F-37); before, they were refused, which hid that the clip
  had dropped everyone east of 180°. At resolution 9: Fiji 867,854, loss 14,673
  (−1.7%; 1,269 of the 14,297 east of 180°, coastal cells of small islands).

The first 53 countries passed on 2026-10-13, and the five territories clipped to Natural
Earth outlines passed when they were added.

Canada and Greenland (WorldPop, 2026-10-18) passed. Both scripts take the source from the
pack, so no `--source` is needed.

- Canada: polygon 37,434,213, gain 17,520 (USA), loss 592,279. The −1.5% net border
  error is the jagged Arctic coast at resolution 7, as with the small islands. Clipping
  the raster dropped only 9,429 of WorldPop's 38,018,401. With whole people: polygon
  37,434,221, gain 17,500, loss 592,251. Since 2026-10-20 Canada's clip is its outline
  grown 0.1° and cut at the USA and Greenland along CGAZ (`boundaries.CLIP_GROW_DEG`): the
  pack holds 38,018,400, all but 1 of WorldPop's total, and the net border error is
  −1.53% (this check fills the plain outline, and the coastal people the grown clip keeps
  lie outside it; the identity still balances).
- Greenland: 55,581, with no gain or loss, the raster's whole total. geoBoundaries'
  outline kept only 265 of them (its coast runs inland of the towns), so Greenland is
  clipped to Natural Earth's (`ingest/boundaries.py`).

Iran, Myanmar, Afghanistan, Yemen and North Korea (WorldPop, F-10 batch 2, 2026-10-20)
passed, and Canada again. Their clips are their outlines grown 0.1° and cut at built
neighbors along CGAZ (`boundaries.CLIP_GROW_DEG`), so each pack keeps nearly all of
WorldPop's own total:

| Country | Pack total | WorldPop's total | Short | Net border error (res 7) |
| --- | ---: | ---: | ---: | ---: |
| Iran | 87,480,245 | 87,481,767 | 1,522 (0.002%) | −0.70% |
| Myanmar | 52,821,918 | 52,825,300 | 3,382 (0.006%) | −1.66% |
| Afghanistan | 38,429,950 | 38,429,950 | 0 | −0.09% |
| Yemen | 35,638,195 | 35,640,680 | 2,485 (0.007%) | −0.78% |
| North Korea | 26,089,013 | 26,089,153 | 140 (0.001%) | −1.26% |
| Canada | 38,018,400 | 38,018,401 | 1 | −1.53% |

The net border errors are larger than for Meta countries because this check fills the
plain outline, and the coastal people the grown clip keeps (Bandar Abbas, Nampo, the
Irrawaddy delta) lie outside it; the identity still balances. Before the grown clip,
Canada's pack held 9,429 fewer.

## City positions

```bash
uv run python scripts/verify_cities.py [--country CMR] [--min-pop 0]
```

This is the only check that tests *where* people are. A national total stays the same if
the latitude and longitude are swapped, the raster is shifted half a pixel, or it is upside
down. Ground truth is Natural Earth's populated places (public domain, in
`reference/cities.json`), which are independent of Meta, WorldPop, HDX and geoBoundaries.
Only Natural Earth's `pop_max` is used, loosely, since `pop_min` is unreliable (Lagos 1,536).

**What it measures.** For each city, the offset of the population-weighted center of a
box around it from the published point, and the density contrast between the core and the
outskirts.

**Global verdict.** Georeferencing faults are systematic, so the verdict is about the
whole set. The "systematic fraction" is |mean offset vector| / mean |offset|: near 0 for
healthy scatter, near 1 when every city is off in the same direction. The pass mark is
derived rather than fixed. Averaging n random offsets leaves a residue of order 1/√n, so
the script computes the null distribution (Rayleigh, scale σ/√n, from the observed scatter)
and gates on `--min-p` (default 0.001). A fixed distance would let a real shift through at
n = 100 and raise false alarms at n = 7. At n = 100 it detects a shift of about 3 km.

**Per country.** Each country is its own raster, so one misregistered file moves only its
own cities, and the global mean hides it (13 shifted cities in 100 move it by under
1.5 km). So each country is also tested against a permutation null: reshuffle which country
each city belongs to and take the largest normalized offset per shuffle. That handles the
heavy tails and the many simultaneous comparisons at once. Power depends on the number of
cities: 13 cities always catch an 8 km shift, 8 cities need 12 km, 3 cities need 20 km.
Few countries have three or more cities over the default `--min-pop 300000`, so run the
per-country pass with `--min-pop 0`.

**Results.**

| Run | Cities | Median offset | Global p | Worst country | Family-wise p |
| --- | ---: | ---: | ---: | --- | ---: |
| 2026-09-19, res 8, default min-pop | 100 | 3.8 km | 0.28 | | |
| 2026-09-19, `--min-pop 0` | 202 | | 0.028 | GIN 7.3 km NE (3 cities) | 0.27 |
| 2026-10-13, `--min-pop 0`, 53 countries | 248 | 3.0 km | 0.118 | GIN 7.3 km NE | 0.20 |
| 2026-10-18, `--min-pop 0`, CAN and GRL only | 50 | 1.8 km | 0.476 | CAN 0.5 km N | 0.82 |
| 2026-10-18, default min-pop, 198 countries | 545 | 3.4 km | 0.487 | LBY 6.7 km SE | 0.32 |

The 2026-10-13 run printed identical output from the packs and from the earlier database.
The first run
is the baseline: mean offset 4.5 km, mean vector 0.6 km east, systematic fraction 0.13,
median contrast 15×. A later run well outside that wants a look.

**Known false alarms.**

- **Coastal cities.** A box around a coastal city is partly sea, so the population center
  sits inland of the published point. The land-area centroid of the outline alone
  reproduces these offsets (Annaba observed −3.7/−10.1 km vs land −4.0/−11.3; Toliara
  +9.7/+2.0 vs +11.0/+3.3; Benghazi +6.9/−4.4 vs +10.5/−5.1). Libya and Algeria both read
  "S" because inland from the Mediterranean is south. Globally this pull is 0.26 km east,
  about a third of the observed mean vector, and 64 of 202 boxes are over 10% water.
  Because this bias is fixed rather than random, the global p-value keeps falling as cities
  are added (0.28 to 0.028 when n doubled) and will eventually fail spuriously. Subtract
  the land-centroid expectation, or keep to boxes that are mostly land, before trusting it.
  The per-country test is unaffected: the bias is shared across shuffles and cancels.
- **Density ratio outliers** come from the reference data, not from errors. Bombo (75k
  listed, 33×) is 35 km from Kampala. Banjul (34×) is a tiny city proper inside a metro of
  1.4 million. Brazzaville (5.5×) picks up Kinshasa across the river, since the box sums
  every country.

Natural Earth 50m limits how many cities can be tested; its 10m populated places would
raise that.

## Empty cities (F-49)

`verify_cities.py` tests where people are around a city, and passed while Meta's USA file had no
one around Fairbanks, Bethel or Kodiak. So it also checks that there are any: each of the 1,189
places of 1,000 people or more in `reference/cities.json`, whatever `--min-pop` says, must have
within 10 km at least a quarter of Natural Earth's figure. The figure is capped at 500,000,
since 95% of cities over a million have at least 479,000 people within 10 km and the rest of a
wide city lies beyond; and a quarter falls in a gap in the shares found (0.20 to 0.27).

- **Today's packs (WorldPop):** pass. The low ones are listed in the script with the reason
  (`EXPLAINED`): four points Natural Earth puts up to 23 km off or where few people live,
  Melekeok (Palau's people are mostly in Koror), and Safi and Laayoune in Morocco, where
  WorldPop spreads a city's people over its province.
- **The v79 packs (Meta):** fail, as they should: Fairbanks, Bethel, Kodiak, Nome, Prudhoe Bay,
  Puerto Deseado and Utqiaġvik empty or nearly, and five more low.
- **Morocco** is WorldPop's weak spot: 8 of 24 cities are low. Safi has 59,569 people within
  10 km against 308,508 in the 2014 census, El Jadida 57,185 against 194,934, Khouribga 51,927
  against 196,196. The raster itself is low there, and Meta has no file for Morocco (F-51).

## Browser parity

```bash
uv run --group browser python scripts/browser_parity.py [--dist DIR]
```

`scripts/static_parity.py` computes the Python answers (`ingest/resolve.py` over the packs)
for 20 shapes: one-part and multi-part countries (NGA, ETH, all of Brazil), islands (MUS,
SYC), borders (Garoua-Boulaï between CMR and CAF, COD/COG, KEN/UGA), open ocean, a shape
smaller than one cell, longitudes past 180° (FJI, across the line and wholly beyond it), and
Normal and Fine. `browser_parity.py` serves a built `dist/`, runs
each shape through `TallyStatic.query` in headless Chrome from empty storage, and compares
the resolution, cell counts and totals. A small build runs only the cases its countries
cover.

The 35 cases (20 before F-28) cover boxes, real areas with ragged outlines in the USA, Canada,
Spain, France, Moldova, Ukraine, India, Nepal, Vietnam and China (`reference/parity_shapes.geojson`,
from Glottography), Greenland's coast, a circle across 180°, overlapping parts and a hole. No
total is stored: each is worked out from the packs at run time.

Since F-53 there are 41: sides of exactly 180°, a box right round the world, a wide shape in the
far north (H3's own fill fails on it) and a set of strips 170 m wide, which both sides must
refuse at Fine, with the same message.

## The edge of a shape (F-52, 2026-12-15)

Counting every hexagon by its center, at the size Normal draws, was measured against a plain
cover of the whole shape at resolution 9: 18,965 real language and people-group areas (18,375
with 100 people or more) and 20 parks.

| How the edge is counted | 5th to 95th percentile | Over 5% off | Over 20% off |
| --- | ---: | ---: | ---: |
| Normal before (its own level) | -4.81% to +1.90% | 6.9% | 0.9% |
| Fine before (one level finer) | -1.07% to +0.32% | 1.3% | 0.1% |
| Two levels finer | -0.11% to 0.00% | 0.2% | 0.0% |
| **The rule: res 9, or res 7 for huge shapes** | **0.00% to 0.00%** | **0.1%** | **0.0%** |

- **By size:** shapes up to about 144,000 km² are now exact, against 3.5% to 12.4% of them over
  5% off before. Beyond that, 1.8% are, against 29.1%.
- **Direction:** big shapes more often lost people (a median -1.47% over 144,000 km²), and parks
  gained them from the villages around: Comoé 15,152 → 5,418, Kruger 30,395 → 14,595, Kafue
  10,391 → 4,499, Leuser 40,459 → 12,583, each now equal to the count at full detail.
- **The same cells:** the walk gave exactly H3's own cover on 199 drawn shapes and on samples of
  the real ones, invalid shapes, holes, overlapping parts and shapes across 180° among them
  (`tests/test_edges.py` keeps a set of these).
- **Random shapes:** 9,999 (stars, holes, parts overlapping, self-crossing rings, slivers, up to
  87° N and S), judged by a separate even-odd test: the walk was right on every one. H3's own fill
  left out cells in 519 of the 2,969 that cross 180°, mostly slivers and self-crossing rings, and
  matched elsewhere, so `ingest/resolve.py` uses the walk across 180° too (shell v82), and for
  every shape but one round a pole since v83.
- **What it costs:** a shape drawn at resolution 6 (20,600 to 144,000 km²) used to read only an
  overview, and now reads the parts its edge crosses: a median 6.2 MB on a first count where it
  was 0.3 MB (95th percentile 17.5 MB). Resolution 7 and finer read what they did. A huge shape
  takes a median 1.6 to 4.9 MB. Time fell for ragged outlines, as the new walk is faster than
  H3's fill: Leuser 22 s → 8 s in Chrome slowed 4 times.
- **One exception to "one total":** packs hold float32, so a hexagon of over 16.7 million people
  is rounded, and a shape over all of India can differ by a few people between Normal and Fine.

## Files

```bash
uv run --group browser python scripts/browser_files.py [--dist DIR]
```

Writes a file of each format the File tab opens, opens each through the page's own file
input, and checks every row against `ingest/resolve.py` over the packs: holes,
multipolygons, a shape across 180° with its corners jumping from +179 to -179, a Shapefile in
meters read through its `.prj`, and a CSV as French Excel saves it. It also checks what a
person would notice: rows that cannot be counted say why, a picked row equals its line, Normal
and Fine recount the list, Stop stops, a reload keeps the list, the saved CSV and GeoJSON
hold what the list showed, and Tally reads its own files back. Offline, the parsers load from
the service worker and a row with no pack says what is missing. Needs CMR and FJI in the
build. **Baseline (2026-11-05, 5 countries):** 500 adjoining shapes in Cameroon counted in
9.1 s with the page holding 19 MB, summing to 23,343,979, exactly the whole box at their level
(res 8). The same box counted whole, at res 5, reads 23,882,989, 2.3% higher: res 8 and res 9
agree to 0.011%, so the list is the better number.

## User flow

```bash
uv run --group browser python scripts/browser_flow.py [--dist DIR]
```

The check to run before every commit (`make flow-check`; the `verify` skill runs it with
`make check`). Without `--dist` it builds the app as it is now, `web/` and Cameroon, into a
fresh folder, so it never tests an old `dist/`. Then it does what a person does: opens Tally,
draws a shape over Yaounde with the mouse, reads the count (not 0, matching the panel, with
"(est.)" and hexagons), switches to Fine, saves the count as CSV, copies the link and opens
it in a new tab. Every count is checked against `ingest/resolve.py`. It reports each step as
passed, broken (with why, and a screenshot) or skipped because a step it needs broke; any
page error breaks the step it happened in. **Baseline (2026-12-05):** 126,421 people at
Normal (957 hexagons), 126,836 at Fine (2,699), all 7 steps in about 17 s.

## Links

```bash
uv run --group browser python scripts/browser_links.py [--dist DIR]
```

Counts as a person does (a shape drawn with the mouse, at Normal and at Fine; a circle round
a picked point; Cameroon; Africa), copies each link with Copy link, and opens it in a fresh
tab with nothing remembered: the same number, tab, detail level and corners, and the address
bar left without the link. Fine from a link is not remembered. Links cut short (in a shape,
in a circle's radius, just before the detail), a point past the pole, a place with no data
and an unknown detail level each say so in words and count nothing. On a phone (a stand-in
share sheet), the button shows Share with the share icon and hands the sheet the link and
nothing else; on a computer it shows Copy link. A picked row of a file offers no link. Needs CMR in the build; Africa needs all of it. **Baseline (2026-12-05, all
233 countries):** every check passes.

## Country picker and memory

A country with an overview (F-25) is read from it there, so that comparison is the overview
against its parts, Normal and Fine; Python also compares the two cell for cell at every level
the overview holds. For one country, the same pass then checks that from nothing the Country
tab fetches only the overview; that a box over the country gives the same count from the
overview as from its parts alone, offline; and that with a part and the overview missing,
offline, it falls back on the parts it has and says "at least". Each of those checks was seen to
fail with the code broken on purpose (2026-11-05).

The same pass answers for each continent from its overview pack: every level must sum to its
countries' totals, the overview must survive the tidy-up of a page load and answer with no
connection, and reading the continents must not change a drawn shape's count. **Baseline
(2026-11-06):** 7,768,525,293 people in the six continents, exactly the 233 countries' sum.

```bash
uv run --group browser python scripts/browser_countries.py \
    [--dist DIR] [--country XXX] [--max-mb 200] [--no-stress]
```

Serves a built `dist/` (or `--url`) and, in headless Chrome from empty storage:

1. draws boxes over the USA, India, Brazil and large cities, at Normal and Fine;
2. runs `TallyStatic.country` on every country. Each answer must match the same level
   summed in Python from the pack files (resolution, populated cells, sum) and show the
   catalog total, and the catalog's `cells_by_resolution` must match the packs.

After every step it forces garbage collection and reads the heap, including the typed
arrays, and fails over `--max-mb`. It also warns when a country's `area_km2` is outside
0.6–1.6× Natural Earth's area (countries over 1,000 km² only). `country_resolution` in the
script ports `countryResolution` in `static.js`; keep them in step.

First full run, 196 countries: all identical, peak 150 MB (the page alone is 40 MB),
about 30 s. Before the memory cap, the same stress boxes held 763 MB. With Canada and
Greenland (198 countries, 2026-10-18): all identical, peak still 150 MB. With whole
people: all identical, peak 149 MB.

## Outline overlaps

```bash
uv run python scripts/audit_overlaps.py [--country XXX] [--candidate XXX] [--workers N]
```

Each pack keeps the raster pixels whose center lies inside the outline it was clipped to.
Where two outlines overlap, a pixel there is inside both, and Meta's files cover each country's
bounding box, so a neighbor's file usually holds the same people: both packs count them.
`verify_country.py` cannot see this, since each country reconciles exactly with itself.

Since F-30 packs are clipped to their outline minus the overlaps given to a neighbor
(`ingest/overlaps.py`, ARCHITECTURE.md), and the audit reads those clips. Since F-36
(2026-12-15) every country with a land border is built from WorldPop, whose files each
hold only their own country's people, so every overlap is kept by both sides
(`overlaps.kept_by_both`) and the audit compares the two rasters pixel by pixel there.
The results below, up to "With every WorldPop country", are from the builds with Meta's
maps; the rebuild's are under [WorldPop everywhere](#worldpop-everywhere-f-36). The audit finds
every pair of built outlines that overlap (each outline split into its
polygons, so only pieces whose boxes meet are intersected), then reads each country's own
raster inside its overlaps with the build's rule: pixel center inside, the same valid-pixel
test. Each raster is read once for all of its country's overlaps, since the rasters are
strips inside zips and a sliver along a long border spans most of the country's rows.
`min(a, b)` of the two sides is the double count: exact when both rasters are the same map
(Meta's are cut from one global map; in 50 of the 115 pairs over 100 people the two sides
agree within 1%), an estimate where they differ in scaling or vintage. `--candidate`
checks a country not built yet against the built ones, before its pack is added. It exits
1 when a pair counts more than `--fail-above` (default 1,000) people twice; the results go
to `data/audit/overlaps.json`.

**2026-10-20, all 198 countries** (65 min with 7 workers): 217 overlapping pairs, 161 with
people in both rasters, **1,673,012 people counted twice** (0.03% of all packs' people),
in 119 countries; 85 pairs over 1,000, 25 over 10,000. The overlaps are where two
outlines (each drawn from its own national source) disagree about where the border runs:
dozens of strips and patches along it, up to about 1,000 km² each. They matter where
people live on the border: towns, river banks.

| Pair | Overlap | Counted twice | Note |
| --- | ---: | ---: | --- |
| BGD–IND | 2,426 km² | 293,647 | 54 pieces; the largest (842 km²) along Sylhet's border with Meghalaya. BGD's raster holds 1.61 M there |
| CMR–NGA | 2,926 km² | 220,530 | 96 pieces; the largest (1,091 km²) near 8.7°N 12.8°E |
| ARG–PRY | 1,997 km² | 108,023 | 40 pieces, along the Paraguay river from Formosa to Clorinda and Asunción |
| ARG–BRA | 1,963 km² | 92,272 | |
| TKM–UZB | 3,030 km² | 82,195 | |
| COD–ZMB | 915 km² | 76,697 | |
| BEN–NGA | 514 km² | 62,269 | |
| NER–NGA | 501 km² | 50,205 | |
| CMR–TCD | 544 km² | 48,600 | |
| ARE–OMN | 336 km² | 47,638 | |

As a share of a country's people, the most affected are Bhutan (1.6%), Paraguay (1.5%),
Turkmenistan (1.4%) and Cameroon (1.0%). A drawn shape on one of these borders counts
those people twice.

**The split (F-30, 2026-10-20).** `scripts/split_overlaps.py` splits every overlap along
geoBoundaries CGAZ (the rule: ARCHITECTURE.md, `ingest/overlaps.py`) and checks each pair's
clips: none may overlap, and every piece of the overlap must stay in one of them (or in a
third country's, near a tripoint). Measured by planar area at the sliver's latitude (the
spherical formula in `area_km2` puts a 1.5 m² sliver at 12,000 m²), the worst pair's clips
share 16 m² and drop 78 m² (NER–TCD), a fraction of one 30 m pixel, from floating-point
edges. 132 countries give something away; their packs were rebuilt (27 min, 6 workers).

| After the split, 2026-10-20 | Result |
| --- | --- |
| Overlap audit (57 min, 7 workers) | 137 pairs touch, only in slivers; **0 people counted twice** (was 1,673,012) |
| World total | 5,480,360,908, down 1,713,213: the double counts, plus 40 k where the side keeping a strip has a model holding fewer people there |
| Largest changes | BGD −230,336, ARG −210,144, NGA −206,734, CMR −165,848, ZMB −100,846; as a share, TKM −1.46%, BTN −1.41%. No country rose; 86 are unchanged, Puerto Rico and the other territories CGAZ lacks among them |
| `verify_country.py` CMR, BGD, ARG, TKM, PRI | All pass; the identity is exact, and the strips a neighbor now counts are its gain term |
| `verify_cities.py`, 198 countries | Unchanged: 545 cities, median 3.4 km, p = 0.487, worst LBY 6.7 km SE (family-wise p 0.32) |
| `browser_parity.py` | All 18 cases identical |
| `browser_countries.py` | All 198 countries identical in the browser; peak 143 MB |
| Packs | 269.83 MB (140 KB smaller); the coverage map is unchanged |

**With F-10 batch 2 (2026-10-20, 203 countries):** `split_overlaps.py --country IRN ...`
added 16 pairs and changed Canada's two (its grown clip); 16 neighbors' packs were
rebuilt. Their totals fell by at most 4,326 (Bangladesh, 0.003%), the strips now counted
by the new countries. The audit (36 min, 6 workers): 140 pairs touch, only in slivers;
**0 people counted twice**. The city check: 566 cities, median 3.4 km, p = 0.668, Iran's
nine 2.5 km W (p 0.098), family-wise p 0.33. Browser parity 18 of 18, all 203 countries
identical in the browser (5,720,821,521 people, peak 143 MB), `browser_update.py` passes.
The no-data mask clears the five (Bandar Abbas and Nampo included) and keeps Pakistan,
China and Azerbaijan gray.

**With every WorldPop country (F-10 batches 3 and 4, 2026-10-23, 233 countries, local
branch):** 7,768,510,368 people. Each WorldPop country's pack against WorldPop's own total
for it:

| Short of WorldPop's total | Countries |
| --- | --- |
| 0 to 0.01% | 22, among them China −41,388 (0.003%), Pakistan, Ukraine, Sudan, Israel, Western Sahara, Sint Maarten, Saint-Martin |
| 0.01% to 0.11% | Luxembourg −656 (0.105%), South Sudan −5,150, Somalia −5,409, Palestinian Territories −1,519, Russia −37,078 (0.025%), Åland −7, Montenegro −135, Morocco −4,077, Kosovo −188 |

The Palestinian Territories' file follows LSIB, which puts East Jerusalem on its side;
geoBoundaries and Natural Earth draw it in Israel. Its 261,554 people inside Israel's outline
are in Israel's pack (`build_packs.ADDED_TO`, the owner's choice, 2026-10-23), and are
counted with the Palestinian Territories above.

**Known limits,** left as they are (maintainer's call): WorldPop pixels within about a
kilometer of a border with a Meta country that fall on the neighbor's side of CGAZ
(Luxembourg's and South Sudan's, traced); Dongxing, on China's border with Vietnam; the
southern Kurils (13,528 in Russia's file, CGAZ gives them to Japan, whose file is empty
there) and the Halayib triangle (6,168 in Egypt's Meta file, CGAZ gives it to Sudan); the
0.26 km² sliver where China, India and Nepal meet, which the split leaves to none of them.
The 49 Meta neighbors whose totals fell lost at most 85,574 (India, 0.006%): mostly the
double counts the split removes, in part people of whom the receiving file holds fewer.

| Check | Result |
| --- | --- |
| Overlap audit (56 min) | 213 pairs touch, counting the places added to Israel's and Australia's packs; **0 people counted twice** in every cut pair, and in 25 of the 27 uncut pairs (two WorldPop rasters compared pixel by pixel, others by res-9 cell, which counts a border cell's two sides: Israel–Palestinian Territories once showed 19,634). China–Macau 4,342 and China–Hong Kong 1,018, by res-9 cell (Meta's 30 m grid against WorldPop's), an upper bound; both kept uncut on purpose, so the audit exits 1 on them |
| `verify_cities.py` | 739 cities in 233 countries, no country stands out (worst LBY 6.7 km SE, family-wise p = 0.26) |
| `browser_parity.py` | All 18 cases identical |
| `browser_countries.py` | All 233 countries identical in the browser; peak 143 MB |
| `browser_update.py` | Passes |
| Packs | 373 MB |

**Where disputed areas' people are counted** (Natural Earth's disputed areas, people in
each pack inside them; WorldPop's 2020 files follow LSIB): Crimea, Donetsk and Luhansk in
Ukraine (2.51 M, 2.37 M, 1.50 M); the Golan Heights in Israel (51,903); East Jerusalem in
Israel (256,625, from the Palestinian Territories' file; 6,893 at its edges in theirs);
Northern Cyprus in Cyprus (416,174); Karabakh in Azerbaijan (112,284, before the 2023
exodus); Western Sahara, both sides of the wall, in Western Sahara (488,175); Taiwan in
Taiwan (22.7 M), none in China; Kosovo in Kosovo; Essequibo in Guyana; Azad Kashmir and
Gilgit-Baltistan in Pakistan (4.23 M, 1.01 M); Indian-administered Jammu and Kashmir and
Arunachal Pradesh in India; Aksai Chin in China; Abyei split between Sudan (103,375) and
South Sudan (41,433); Somaliland in Somalia; Abkhazia, South Ossetia and Transnistria in
Georgia and Moldova (Meta's files).

## Files counted whole (F-48, 2026-12-15)

v80 clipped each WorldPop file to its country's outline grown 0.1°, and the new city check's
longer list found Ushuaia nearly empty. The outlines were dropping 915,299 people in 72
countries. Since shell v81 a WorldPop file is counted whole.

| Check | Result |
| --- | --- |
| World total | 7,849,586,514 people (v80: 7,848,668,856; +917,658, of them 2,359 on Christmas Island and Cocos, which WorldPop leaves out of Australia's file) |
| Each rebuilt pack against its file | 72 of 72 within 1 person; every level sums to the total |
| People in two files | None: no pixel with people is in two of the 233 files, and none is inside the clips of the three Meta islands (`audit_overlaps.py`, exit 0) |
| `verify_cities.py` | Passes, 1,192 places, Ushuaia, San Andrés and Poronaysk added |
| `verify_country.py` (SLB, SWE, VNM, FRA, ARG, COL) | All pass |
| `browser_countries.py` | 233 countries and 6 continents identical in the browser; peak memory 145 MB |
| `browser_parity.py` | All 35 cases identical |
| `browser_flow.py`, `browser_files.py`, `browser_links.py`, `browser_update.py` | All pass |

| Place (within) | WorldPop's file | v80 | v81 |
| --- | ---: | ---: | ---: |
| Ushuaia, Argentina (20 km; 79,409 in the 2022 census) | 80,210 | 12,958 | 80,210 |
| San Andrés, Colombia (20 km) | 49,883 | 0 | 49,883 |
| Andrott, India (15 km) | 33,388 | 0 | 33,388 |
| Car Nicobar, India (20 km) | 27,277 | 17 | 27,277 |
| Poronaysk, Russia (20 km) | 17,861 | 0 | 17,856 |

Most gained: India +560,998 (mostly Sagar Island, in the Ganges delta), Argentina +80,317,
Colombia +55,585, Indonesia +43,703, China +41,318. **Still empty, in WorldPop's own files:**
Kavaratti, Agatti and Minicoy (India; Kavaratti had 11,210 people in 2011) and the Cook
Islands' northern atolls. Martinique, Gibraltar, the Caribbean Netherlands, Saint Helena,
Svalbard and Tokelau still have no pack.

## WorldPop everywhere (F-36)

Since 2026-12-15 (shell v80) every country is built from WorldPop Global2 R2025A
(constrained, 100 m, 2020), except Micronesia, Palau, and Wallis and Futuna, which keep
Meta's maps. In v80, the release these figures are from, every clip was the outline grown 0.1°
(no longer: see above). Why: the two studies below and
[DATA_SOURCES.md](DATA_SOURCES.md). Every land border is now between two WorldPop
countries, so every outline overlap is kept by both clips (`overlaps.kept_by_both`) and
none is cut along CGAZ. A country's area is now its whole geoBoundaries outline, as a
WorldPop country's already was, no longer the outline less the overlaps it gave away: 100
countries' areas moved, most by under 1%; India +4% (its outline includes the Kashmir it
claims), Bhutan +4%, Brunei +2.9%, Egypt +1.8%.

| Check, 2026-12-15 | Result |
| --- | --- |
| World total | 7,848,668,856 people, 80,143,563 (1.0%) more than with Meta's maps (7,768,525,293) |
| `browser_countries.py` | All 233 countries and the 6 continents identical in the browser |
| Overlap audit | 368 pairs touch, none split; **0 people counted twice** |
| `verify_cities.py` | Passes: no country stands out (family-wise p = 0.36) |
| `browser_parity.py` | All 20 cases identical |
| `browser_flow.py`, `browser_files.py`, `browser_links.py`, `browser_update.py` | All pass |
| The three Meta islands, grown clips | Micronesia +3,442, Palau +458, Wallis and Futuna +280 people, the people their plain outlines cut off |
| Each pack against its source file's own total | The 230 WorldPop packs hold 7,848,523,974 of their files' 7,849,437,066 people (99.988%, 913,092 outside every grown clip); 208 packs are within 0.1% of their file. Largest shortfalls: the Marshall Islands -5.6% (2,440 on atolls beyond the grow), the Maldives -1.8% (9,039), Tuvalu -1.0%, Kiribati -0.4%, Argentina -0.18% (80,317). Israel +261,555 and the Palestinian Territories -261,555 are East Jerusalem, counted in Israel's pack (`ADDED_TO`); Australia +2,204 is Norfolk Island. Ten files store empty cells as NaN, which a plain sum must skip |
| `verify_country.py` (CMR, IND, ARG, BGD, FJI, KIR, USA) | All pass: polygon total = country total - loss + gain, exactly, every level and part checked. Drawing a country's plain outline loses its coast's hexagons (their centers fall offshore): Argentina -7.9% (Buenos Aires' shore), Fiji -8.6%, Bangladesh -1.4%, India -0.5%, Kiribati -70% (atolls); the Country tab counts the whole pack |
| Packs size | 463 MB, from 373 MB (WorldPop fills more cells); Brazil 10 parts, the USA 14, India 16, China 19 |
| Where disputed areas' people are counted (above) | As before, now all from WorldPop's files (LSIB): Crimea, Donetsk and Luhansk in Ukraine (2.51 M, 2.37 M, 1.50 M); the Golan Heights in Israel (51,911); East Jerusalem in Israel (256,625; 6,893 at its edges in the Palestinian Territories); Northern Cyprus in Cyprus (419,782); Karabakh in Azerbaijan (112,337); Western Sahara in Western Sahara (491,158, both sides of the wall); Taiwan in Taiwan (23.4 M); Kosovo in Kosovo (1.74 M); Essequibo in Guyana (140,183); Azad Kashmir and Gilgit-Baltistan in Pakistan (4.23 M, 1.00 M); Abyei split between Sudan (103,366) and South Sudan (43,697); Somaliland in Somalia (3.38 M); Abkhazia, South Ossetia and Transnistria in Georgia and Moldova (232,417, 93,702, 327,706) |

**Coasts and islands (F-38).** The grown clips keep the people the plain outlines cut off.
Pack totals before and after, with the latest census:

| Country | With Meta's maps | Now | Census |
| --- | ---: | ---: | --- |
| Kiribati | 93,423 | 116,559 | 119,940 (2020) |
| Solomon Islands | 389,420 | 733,814 | 721,956 (2019) |
| Bahamas | 299,296 | 395,205 | |
| Guyana | 555,117 | 803,199 | |
| Marshall Islands | 48,046 | 40,921 | 42,418 (2021) |

In the trial build of 2026-12-14 (the same clips), each pack held nearly all of its
WorldPop file (Guyana 0.00% short, Bahamas 0.08%, India 0.04%, Colombia 0.11%, Argentina
0.18%, Solomon Islands 0.23%, Kiribati 0.44%). A few atolls still lie partly beyond the
grow: the Marshall Islands' pack holds 2,440 fewer than WorldPop's file (5.6%), the
Maldives' 9,039 (1.8%), Tuvalu's 107 (1.0%).

Still empty: Car Nicobar (India; 17 people in a box over the island) and San Andrés
(Colombia), both farther from their outlines than the grow, and Gibraltar and Martinique,
which have no pack (F-48). Worth a look in the new packs, from the studies below: 5 km
around Dharavi in Mumbai (255 k with Meta's maps, 834 k in WorldPop's file), 5 km around
the Obelisco in Buenos Aires (0 and 1.06 M), and Alaska (522,287 with Meta's maps; the
2020 census 733,391).

## Meta and WorldPop compared (F-32, 2026-12-14)

Every country Meta covers (195) counted from both sources on Tally's own grid, then both
against census counts where fine-grained ones exist. Research code, not in the repo; the
figures are from its output files.

**Inputs.**
- Meta: the same files Tally's packs were built from.
- WorldPop Global2 R2025A, constrained, 100 m: 2020 for every country, and the year of the
  country's Meta file where that is not 2020 (2018: 40 countries, 2019: 19, India 2025).
  "WorldPop same year" below means that file.
- The UN's World Population Prospects 2024 (medium variant) as a yardstick for totals.
- geoBoundaries ADM1 and ADM2 for provinces and districts (43 levels do not exist).
- Natural Earth's populated places, for the places circles are drawn around.

**Binning.** Both rasters go through the build's own code (`ingest.pipeline.bin_rasters`,
as `run_country` calls it), clipped to the same outline, the Meta build's clip
(`overlaps.clip_path`). WorldPop's files hold only their own country, so this is like for
like, and WorldPop's people outside the clip measure what the clip cuts off. Check: Meta's
binned total equals the pack's total to the person in all 195 countries (Australia's pack
also holds Norfolk Island's 2,205 people from WorldPop, by design).

**Measures.**
- National totals, and the gap split into parts with WPP 2024 as the yardstick:
  *edition* (Meta's total against WPP 2024 at mid-year of Meta's year: the older UN
  edition Meta was scaled to, plus anything its file loses), *date* (WorldPop is as of
  1 January), *clip* (WorldPop's people outside Tally's clip), and *year* (WorldPop 2020
  against WorldPop same year). The parts add up to the gap exactly. WorldPop's file against
  WPP 2024 on 1 January is 0.00% at the median (p10 −0.24%, p90 +0.08%).
- **D**, the dissimilarity index: ½ Σ |share_Meta − share_WorldPop| over cells or units,
  each cell's share of its source's national total. It is the share of people who would
  have to move for the two maps to agree, with totals equalized. At H3 resolutions 9 to 4
  (about 0.1, 0.7, 5, 36, 250 and 1,770 km²) and over ADM2 and ADM1 units (each res-9 cell
  to the unit holding its center). Noise floor: WorldPop 2018 or 2019 against its own 2020
  gives D = 0.1% at res 9 (median of 56 countries; p90 0.8%).
- People in res-9 cells the other source leaves empty, and whether they touch its cells.
- Each source's share of people by density class, the classes set by the two maps' mean
  density at res 8, so neither source picks them.
- Circles by the app's rule (res-9 cells whose centers lie inside) of 1, 5, 10 and 25 km
  around up to 20 places a country, and 200 random 10 km circles a country on populated
  res-7 cells, uniform ("anywhere people live") and weighted by people ("where a typical
  person lives"). Differences are |WorldPop − Meta| / Meta with totals equalized, over
  circles where Meta has at least 100 people.
- The "clean set" is 164 countries: all 195 less 31 with a data defect (below) or a clip
  that drops more than 3% of WorldPop's people.

**Totals.** Over the 195, Meta's packs hold 5,442.0 M people, WorldPop same year 5,535.3 M
(+1.7%), WorldPop 2020 5,487.9 M (+0.8%; India's Meta file is 2025). Per country,
WorldPop/Meta has a median of 1.009 (p10 0.919, p90 1.079); 67 countries differ by more
than 5%, 30 by more than 10%. The gap's parts, as % of Meta's total, clean set:

| Part | Median | p10 | p90 |
| --- | ---: | ---: | ---: |
| Edition | +2.1% | −5.3% | +8.6% |
| Date | −0.46% | −1.39% | +0.33% |
| Clip | −0.18% | −1.21% | −0.01% |
| Year (the 60 countries whose Meta file is not 2020) | +0.7% | −1.4% | +5.0% |

The edition runs both ways: older UN editions had Guatemala, Kenya, Saudi Arabia, Oman,
Bahrain and Moldova higher than WPP 2024 does, and Madagascar, South Africa, Honduras, Malta
and Côte d'Ivoire lower (Moldova: Meta 4.02 M, WPP 2024 3.07 M for 2020). For example,
Cameroon's −2.1% is date −1.34, edition −0.45 and clip −0.32. A few large "edition" gaps
are defects instead (Greece, the USA, and the clip losses, which Meta's packs share).

**Where, with totals equalized.** D, clean set, median over countries (p10–p90):

| Level | Area | D |
| --- | --- | --- |
| res 9 | 0.1 km² | 27.3% (17.7–38.5) |
| res 8 | 0.7 km² | 21.4% (11.9–31.6) |
| res 7 | 5 km² | 17.2% (7.7–27.2) |
| res 6 | 36 km² | 12.4% (4.2–22.5) |
| res 5 | 250 km² | 7.5% (2.3–16.8) |
| res 4 | 1,770 km² | 4.4% (0.8–11.1) |
| ADM2 (districts) | | 6.5% (1.8–14.5) |
| ADM1 (provinces) | | 2.8% (0.9–6.7) |

Weighted by people it is about the same (res 9 28.5%, res 7 19.0%, res 5 11.3%, ADM2 7.7%,
ADM1 2.7%). A res-9 cell holds about 117 Meta pixels and 11 WorldPop pixels, so part of the
finest-level gap is pixels on a cell's edge.

| Country | Meta year | WorldPop / Meta | D res 9 | D res 7 | D res 5 | D ADM2 | D ADM1 | 10 km around places, median abs % |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Cameroon | 2020 | 0.979 | 28.4 | 20.5 | 14.2 | 7.9 | 3.6 | 13.3 |
| Nigeria | 2020 | 1.026 | 35.0 | 25.3 | 16.8 | 15.5 | 2.6 | 27.5 |
| DR Congo | 2020 | 1.052 | 39.5 | 31.7 | 24.9 | 22.3 | 18.6 | 33.7 |
| Ethiopia | 2020 | 1.024 | 38.6 | 24.5 | 17.0 | 8.7 | 1.8 | 21.1 |
| Kenya | 2020 | 0.963 | 29.0 | 18.2 | 9.6 | 6.5 | 3.1 | 8.0 |
| Bangladesh | 2020 | 1.002 | 36.5 | 24.4 | 12.2 | 2.9 | 1.4 | 18.8 |
| India | 2025 | 1.005 | 27.7 | 20.1 | 14.5 | 10.1 | 1.2 | 19.0 |
| Philippines | 2020 | 1.027 | 34.6 | 18.7 | 7.0 | 4.3 | 3.4 | 6.7 |
| Brazil | 2018 | 0.995 | 23.1 | 13.2 | 5.7 | 2.2 | 0.8 | 8.1 |
| USA | 2019 | 1.091 | 19.5 | 8.4 | 4.5 | 3.7 | 2.9 | 6.5 |
| Australia | 2018 | 1.040 | 15.5 | 8.3 | 4.5 | 4.3 | 1.0 | 3.8 |
| Switzerland | 2020 | 0.998 | 23.7 | 11.4 | 2.5 | 2.1 | 1.3 | 2.2 |
| Netherlands | 2019 | 1.034 | 21.0 | 10.4 | 2.6 | 1.1 | 0.4 | 1.9 |

D in %; WorldPop same year; circles in shares.

**People only one source has** (res 9). WorldPop fills 1.6 times as many cells as Meta
(p10 1.3, p90 3.3). People in cells the other leaves empty:
- WorldPop only: 4.1% of WorldPop's people (p10 1.1%, p90 15.6%; weighted by people 5.5%).
  82% of them are in a cell touching one Meta fills (95% within 3 rings, about 0.6 km), and
  78% in rural surroundings (the res-7 parent under 300 people/km²).
- Meta only: 0.3% of Meta's people (0.05–1.5%); 64% touch a WorldPop cell, 89% within 3
  rings.
- At res 8: WorldPop only 1.0%, Meta only 0.11%.

Neither finds whole settlements the other misses in any number: the "only" people are the
fringes of the same settlements.

**By density** (WorldPop's share of people in each class over Meta's, median over 164
countries): under 50 people/km² 1.28 (WorldPop higher in 106 of 164; weighted by people
1.69, driven by Nigeria and Ethiopia, while India, the USA and Australia are 0.8–0.95);
50–300 0.98; 300–1,500 0.94; 1,500 and over 1.01 (WorldPop lower in 79 of 164). So
WorldPop puts more people in sparse cells; in city centers it goes either way.

**A typical question** (|WorldPop − Meta| / Meta, totals equalized, median over countries,
p10–p90, clean set):

| Question | Median difference |
| --- | --- |
| 1 km around a place's point | 28% (9–71) |
| 5 km around a place | 15% (3–46) |
| 10 km around a place | 9.5% (1.8–31) |
| 25 km around a place | 5.6% (0.5–17) |
| 10 km circle where a typical person lives | 8.4% (2.0–23.6) |
| 10 km circle anywhere people live | 15% (3–38) |
| A district (ADM2) | within 10% of each other in 49% of districts, within 25% in 85% |

Raw, without equalizing totals, the people-weighted 10 km circle differs by 10.2%. By
country, the 10 km circle differs most in Africa and South Asia (Nigeria 23%, DR Congo 37%,
India 23%, Ethiopia 20%, Cameroon 19%) and least in Europe, the Americas and Australia
(Netherlands 2.5%, Switzerland 3%, Australia 4.5%, Brazil 5.8%, USA 6.3%).

### Against census counts

Each source's res-9 cells go to the census unit holding their center, and the two are
compared in shares (totals equalized) unless it says raw. A census count tests a model only
where it is finer than the units the model was given and was not itself an input.
WorldPop's input in Burkina Faso, the USA and 14 of the 28 European countries is the same
census the truth comes from, so there its unit totals are fitted and only its placement
inside units is a clean test. Meta's inputs are the 2010 round everywhere.

**Europe: Eurostat's Census 2021 1 km grid, 28 countries** (the EU, Norway, Switzerland and
Liechtenstein, less Luxembourg and Cyprus, which were already WorldPop). Cells reported by
one country only; cross-border and confidential cells left out of both sides (1–7% of
people). Meta's files 2019–2020, WorldPop same year. Median over the 28, Meta against
WorldPop:
- D against the census: **1 km 27.3% vs 19.2%; 5 km 11.7% vs 7.0%; 10 km 7.1% vs 3.7%.**
- Correlation of 1 km counts: 0.84 vs 0.92.
- 10 km circles where people live, median error in shares: **5.1% vs 1.6%** (raw 6.6% vs
  2.2%); anywhere people live, 7.0% vs 2.4%.
- Cells the census has under 50 people/km² get 2.9 times (Meta) and 2.3 times (WorldPop)
  their census share; cells of 1,500/km² and over get 0.76 and 0.84 times. Census people in
  cells a source leaves empty: 0.20% vs 0.02%.
- WorldPop is closer at 1 km in 24 of 28 (not Ireland, Italy, Portugal, Liechtenstein) and
  at 10 km in 26 (not Italy, Liechtenstein).
- Where WorldPop's input was the 2021 census (14 countries): D at 10 km 8.4% vs 3.9%,
  circles 6.6% vs 1.5%. Where it was an estimate or projection (14): 6.7% vs 3.4%, circles
  4.4% vs 1.9%, and WorldPop closer at 1 km in 13 of the 14. So its lead does not come from
  having seen the census.

| Country | D 1 km, Meta / WorldPop | D 10 km | 10 km circles, median error % |
| --- | --- | --- | --- |
| Austria | 24.2 / 17.2 | 6.4 / 2.7 | 3.4 / 1.6 |
| Belgium | 22.4 / 7.5 | 6.2 / 0.4 | 3.4 / 0.4 |
| Bulgaria | 44.9 / 27.7 | 26.2 / 7.7 | 23.5 / 1.4 |
| Croatia | 28.8 / 18.1 | 11.7 / 2.8 | 9.1 / 1.2 |
| Czechia | 28.5 / 24.3 | 6.1 / 3.8 | 3.6 / 1.9 |
| Denmark | 26.9 / 15.7 | 11.6 / 3.5 | 13.2 / 3.0 |
| Estonia | 59.9 / 25.7 | 52.3 / 5.9 | 91.8 / 1.4 |
| Finland | 33.8 / 26.8 | 12.9 / 9.0 | 8.3 / 7.0 |
| France | 21.3 / 17.1 | 4.6 / 2.8 | 3.7 / 2.2 |
| Germany | 23.9 / 19.1 | 6.0 / 3.8 | 4.4 / 2.6 |
| Greece | 34.3 / 22.4 | 15.7 / 7.1 | 24.7 / 2.8 |
| Hungary | 25.2 / 19.3 | 7.4 / 2.8 | 6.8 / 1.6 |
| Ireland | 13.0 / 16.5 | 2.4 / 2.0 | 2.9 / 0.8 |
| Italy | 10.1 / 20.6 | 2.2 / 4.4 | 2.8 / 2.1 |
| Latvia | 39.0 / 24.2 | 13.9 / 3.3 | 12.4 / 1.4 |
| Liechtenstein | 13.3 / 14.6 | 1.7 / 3.4 | 0.8 / 1.1 |
| Lithuania | 42.9 / 25.8 | 25.8 / 6.1 | 29.7 / 2.0 |
| Malta | 23.5 / 17.0 | 4.8 / 1.4 | 1.3 / 1.1 |
| Netherlands | 27.7 / 22.8 | 7.0 / 5.3 | 4.4 / 2.9 |
| Norway | 28.7 / 12.4 | 10.7 / 1.8 | 6.5 / 1.2 |
| Poland | 29.8 / 20.8 | 9.5 / 4.0 | 6.3 / 2.2 |
| Portugal | 9.9 / 15.7 | 2.5 / 1.9 | 2.2 / 0.6 |
| Romania | 25.9 / 23.0 | 6.3 / 4.0 | 5.1 / 1.6 |
| Slovakia | 30.3 / 24.2 | 7.1 / 4.2 | 5.2 / 1.5 |
| Slovenia | 18.5 / 17.5 | 3.5 / 2.5 | 1.8 / 1.5 |
| Spain | 42.5 / 23.4 | 13.9 / 5.7 | 8.2 / 2.1 |
| Sweden | 29.4 / 17.1 | 9.2 / 6.2 | 8.1 / 8.4 |
| Switzerland | 21.3 / 16.4 | 3.8 / 1.9 | 3.0 / 0.8 |

D in %. Meta is best in Italy and Portugal, where its census units were fine (Italy:
399,014 units against WorldPop's 7,891).

**The Netherlands: CBS 100 m grid, 1 January 2020.** Each 100 m cell's center to its res-9
cell, so the truth is on Tally's own grid. CBS rounds counts to 5 and suppresses some
(3,156 cells, counted as 0); the grid sums to 16.74 M, so the comparison is in shares.
Meta 2019, WorldPop 2019; both models' inputs were municipalities.

| Level | D Meta | D WorldPop | r Meta | r WorldPop |
| --- | ---: | ---: | ---: | ---: |
| res 9 | 37.6% | 34.0% | 0.77 | 0.85 |
| res 8 | 30.8% | 26.0% | 0.85 | 0.91 |
| res 7 | 22.4% | 17.7% | 0.90 | 0.95 |
| res 6 | 12.2% | 9.1% | 0.95 | 0.98 |
| res 5 | 5.5% | 4.1% | 0.99 | 0.99 |

Even with excellent building data, both misplace about a third of people at Tally's finest
hexagon: a res-9 cell is a picture of where buildings are, not a count to trust on its own.

**Burkina Faso: the 2019 census (RGPH) by village.** INSD's *Fichier des localités du 5e
RGPH* (June 2022) counts every village and urban sector; INSD estimated 9 communes it could
not visit and part of 28 others, so a small part is modeled. Village points come from the
national topographic base (BNDT, via OCHA), which has no counts. Villages were matched by
name within their commune: 5,072 of 9,441 (8.56 M of 20.5 M people); communes 216 of 348.
Each source's res-9 cells go to the nearest village or town point, a stand-in for village
territories, so village figures carry that error on both sides. Meta 2020 (its input: the
2006 census), WorldPop 2020 (its input: this census, by commune).

| Level | Units | D Meta | D WorldPop | r Meta | r WorldPop |
| --- | ---: | ---: | ---: | ---: | ---: |
| commune | 216 | 11.0% | 6.2% | 0.99 | 0.99 |
| village | 5,072 | 29.3% | 23.6% | 0.55 | 0.68 |
| res 7 | 4,678 | 28.7% | 22.9% | 0.55 | 0.66 |
| res 6 | 3,029 | 26.2% | 20.0% | 0.62 | 0.72 |
| res 5 | 919 | 20.0% | 13.7% | 0.68 | 0.83 |

| Village size | Villages | Census share | Meta / census | WorldPop / census | Villages Meta leaves empty |
| --- | ---: | ---: | ---: | ---: | ---: |
| under 500 | 1,085 | 3.68% | 2.02 | 2.34 | 21 |
| 500–1,000 | 1,201 | 10.5% | 1.20 | 1.44 | 5 |
| 1,000–2,000 | 1,466 | 24.4% | 1.01 | 1.08 | 3 |
| 2,000–5,000 | 1,087 | 37.8% | 0.87 | 0.83 | 1 |
| 5,000 and over | 233 | 23.6% | 0.95 | 0.78 | 0 |

WorldPop is closer at every level; at communes that is partly its census input. Both give
the smallest villages twice their census share, and neither misses villages (WorldPop
leaves 1 empty). The one rural census tested gives no support to "Meta finds rural homes
WorldPop misses".

**The USA: Census 2020 blocks in three states** (rural Mississippi, arid New Mexico with
tribal land, industrial Michigan). Each res-9 cell to the block holding its center
(0.01–0.06% of people fall in none). Meta 2019, WorldPop 2019. **Caveat:** WorldPop's US
input is this census, so at tracts and counties it is fitted by construction, and these
blocks are no independent test of it; Meta's input was the 2010 census. Block counts also
carry the census's differential-privacy noise.

| State | Level | Units | D Meta | D WorldPop | r Meta | r WorldPop |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Mississippi | block | 112,241 | 34.4% | 37.1% | 0.74 | 0.71 |
| Mississippi | block group | 2,445 | 6.7% | 7.2% | 0.88 | 0.88 |
| Mississippi | tract | 878 | 5.0% | 1.3% | 0.92 | 1.00 |
| New Mexico | block | 107,215 | 53.4% | 55.5% | 0.60 | 0.54 |
| New Mexico | block group | 1,614 | 9.0% | 8.4% | 0.80 | 0.85 |
| New Mexico | tract | 612 | 6.2% | 2.2% | 0.90 | 0.99 |
| Michigan | block | 254,730 | 44.5% | 48.0% | 0.67 | 0.61 |
| Michigan | block group | 8,386 | 6.9% | 8.8% | 0.89 | 0.87 |
| Michigan | tract | 3,017 | 4.4% | 2.1% | 0.95 | 0.99 |

| State | Census 2020 | Meta (2019) | WorldPop 2019 | 10 km circles, median error, shares: Meta / WorldPop | Raw |
| --- | ---: | ---: | ---: | --- | --- |
| Mississippi | 2,961,279 | 2,809,518 | 3,068,885 | 5.6% / 1.8% | 8.2% / 3.3% |
| New Mexico | 2,117,522 | 1,921,789 | 2,091,587 | 5.2% / 1.2% | 11.9% / 2.0% |
| Michigan | 10,077,331 | 9,743,397 | 10,797,858 | 3.2% / 1.1% | 4.0% / 7.6% |

Meta places people into blocks a little better in all three states; WorldPop is far closer
from tracts up, which is its input showing. Raw, Meta is 3–9% below the census and WorldPop
4–7% above it in Mississippi and Michigan (WPP 2024's USA is higher than the census count),
so WorldPop's raw 10 km circles in Michigan are further off than Meta's.

### Defects found

Countries were flagged where D was 10% or more at ADM1 or 20% or more at res 5 (31), where
an ADM1 unit holding at least 1% differed more than 3 times (14), where an ADM2 unit
holding at least 0.5% differed more than 4 times (32), by the capital's share against other
cities, by a national total 10% or more off WPP 2024, and by the census grids. Each was
then checked against census figures, taken from citypopulation.de and Wikipedia (secondary
sources, not the statistics offices). A country not flagged could still hold a smaller
defect. The binning is not the cause: in each suspect the pack's res-7 cells match Meta's
file within whole-people rounding, and Estonia's raw raster, read without the build's
code, shows the same.

**Meta's files: people in the wrong provinces** (13 countries, about 21 M people). Shares
of the country, census against Meta against WorldPop; the last column is D at ADM1 between
the two maps:

| Country | Census (year) | Meta | WorldPop | Misplaced |
| --- | --- | --- | --- | ---: |
| Estonia | Census 2021 grid: Meta misplaces 52% of people even at 10 km, WorldPop 6% | Harju 91%, Tartu 1.0% | Harju 46%, Tartu 11.6% | 0.61 M (46%) |
| Madagascar | 2018: Analamanga 14.1%; Toamasina I 326 k | Antananarivo Avaradrano district alone 22%; 36 k within 10 km of Toamasina | 474 k within 10 km of Toamasina | 7.9 M (34%) |
| Angola | 2014: Luanda 24.8%, Huambo 7.8% | 45.4%, 4.6% | 26.8%, 7.8% | 6.8 M (21%) |
| Cambodia | 2024 survey: Oddar Meanchey ~1.5%, Pailin ~0.5% | 6.5%, 2.1% | 1.8%, 0.5% | 1.9 M (11%) |
| Republic of the Congo | 2023: Pool 6.4%, Likouala 5.8%, Pointe-Noire 23.1% | 0.2%, 22.5%, 10.1% | 6.9%, 4.7%, 22.1% | 1.4 M (26%) |
| Oman | 2020: Dhofar 9.0%, Al Wusta 1.1% | 19.5%, 3.0% | 9.4%, 0.9% | 0.63 M (12%) |
| Guinea-Bissau | 2009: Bissau 25.5% | 7.1% | 25.0% | 0.35 M (18%) |
| Gabon | 2013: Estuaire 49.5%, Haut-Ogooué 13.8% | 34.8%, 29.8% | 49.0%, 15.0% | 0.35 M (18%) |
| Eswatini | 2017: Hhohho 30.5%, Lubombo 20.1% | 10.9%, 43.7% | 29.3%, 19.6% | 0.32 M (28%) |
| Comoros | 2017: Anjouan 43.2%, Mohéli 6.8% | 7.0%, 39.3% (the islands swapped) | 42.5%, 6.6% | 0.28 M (35%) |
| Lesotho | 2016: Berea 13.1% | 0.9% | 13.1% | 0.26 M (12%) |
| Bhutan | 2017: Chhukha 9.5%, Thimphu 19.1% | 18.0%, 15.9% | 9.5%, 20.8% | 0.09 M (10%) |
| Equatorial Guinea | not verified | Malabo district 1.2%, Baney 15.3% | 19.3%, 2.7% | 0.28 M (20%, ADM2) |

A 10 km circle around Tartu, Toamasina, Mahajanga or Toliara read a tenth of its people
from Meta's maps (Toamasina: Meta 36 k, WorldPop 474 k; its city had 326 k in the 2018
census). The pattern, whole units swapped or the capital's unit inflated, looks like census
counts attached to the wrong units when the files were made (inferred). Settlement
detection was fine: Meta's Estonia file has 40,702 settled pixels around Tartu, each
holding 0.33 people, while Tallinn's hold a median 10.1.

**Meta's files: wrong totals or empty land.**
- Greece: Meta 7.71 M, WorldPop 10.67 M, the census grid 10.44 M, the UN 10.70 M. Every
  region is short (68–79% of WorldPop's count; the Aegean islands 45%); the clip is not the
  cause (it drops 0.4% of WorldPop's people there).
- The USA: 308.3 M against the 2020 census's 331.4 M (−7%), 3–9% low in the three census
  states, California 35.1 M (census 39.5 M).
- Alaska: the USA pack held 522,287 people there (census 2020: 733,391), none around
  Fairbanks, Bethel or Kodiak, which the outline and the clip contain. `verify_cities.py`
  tests where cities are, not whether they are empty, so it did not catch this.
- Oman: about 128,000 people in one res-6 hexagon of the Dhofar desert at 17.85° N 52.66° E
  (about 350,000 nearby in all; WorldPop 1,953 in that hexagon), likely an artifact.
- Areas of DR Congo, Indonesia's small islands, Easter Island, Tikopia and the Aleutians
  were empty in Meta's files where WorldPop has people (found by the real areas below).
- Kiribati: Meta's file has no one in the Line Islands (known since F-37); WorldPop's has.

**Tally's own clip: 35.4 M people cut off.** WorldPop's files hold only their own country,
so its people outside Tally's clip (the plain geoBoundaries outline, less overlaps given
away) measure what the clip cut off: 35.4 M over the 195 countries. Reading Meta's files
without a clip confirmed that the packs lost the same people (34.7 M in the 24 countries
below; only Meta people inside WorldPop's populated cells are counted, which keeps the
neighbors' people out):

| Country | Meta people the clip dropped | % of the pack | WorldPop people outside the clip | % of WorldPop's file |
| --- | ---: | ---: | ---: | ---: |
| India | 21,671,974 | 1.51% | 15,374,103 | 1.1% |
| Argentina | 3,626,848 | 8.75% | 3,801,288 | 8.4% |
| Bangladesh | 2,624,306 | 1.62% | 2,814,071 | 1.7% |
| Colombia | 1,182,972 | 2.39% | 1,139,460 | 2.3% |
| France | 1,113,051 | 1.76% | 1,083,693 | 1.6% |
| South Korea | 862,077 | 1.75% | 503,054 | 1.0% |
| Sweden | 693,538 | 7.44% | 647,364 | 6.3% |
| Taiwan | 648,053 | 2.81% | 585,724 | 2.5% |
| Côte d'Ivoire | 621,933 | 2.42% | 495,450 | 1.7% |
| United Arab Emirates | 371,340 | 3.96% | 521,850 | 5.6% |
| Guyana | 199,492 | 35.94% | 202,897 | 25.3% |
| Solomon Islands | 172,622 | 44.33% | 177,464 | 24.1% |
| Bahamas | 84,838 | 28.35% | 68,895 | 17.4% |
| Marshall Islands | 7,729 | 16.09% | 5,299 | 12.2% |

And Chile, Gabon, Ecuador, Denmark, Djibouti, the Maldives, Kiribati, Seychelles, Tuvalu
and Monaco, each under 0.21 M. Where: central Buenos Aires (the pack had no one within 5 km
of the Obelisco; WorldPop's file 1.06 M), Mumbai (5 km around Dharavi: pack 255 k,
WorldPop 834 k), Kollam (5 km: 13 k against 433 k), Kochi (10 km: 0.52 M against 1.37 M),
Cartagena (5 km: 208 k against 732 k) and Santa Marta, Guayaquil's estuary, Kaohsiung,
central Stockholm (10 km: 0.82 M against 1.05 M), Abidjan's lagoon shore, Chattogram and
Cox's Bazar, Busan, Brest, the Lake Geneva shore, Sharjah and Honiara. None of the places
checked was in a neighbor's pack: the people were missing from Tally. geoBoundaries' ADM0
lines are generalized and run inside the coast (India's in long straight segments along
much of its west coast). The grown clips of F-36 keep them.

**WorldPop's own defects** (why three islands keep Meta, and what to watch):
- Micronesia: the file holds 33% fewer people than the UN total it is meant to match
  (74,354 against 110,916 for 2020), and outer Chuuk is empty.
- Wallis and Futuna: 8,317 people in the clip for 2020 against the UN's 11,616.
- Palau: 9,068 of the 17,102 in Ngiwal, a state of a few hundred, and 286 in Koror, home
  to about 11,000 (Meta: 5,424).
- Uzbekistan, probably: Jizzakh 8.0% and Sirdaryo 6.2% of the country, twice Meta's 4.0%
  and 2.5%, which are close to official figures (not verified); Tashkent city 5.7% against
  Meta's 3.4%.

**Unclear, not settled:** Turkmenistan (Dasoguz: Meta 8.1%, WorldPop 21.7%, the 2022 census
about 22%), Kuwait (Al Asimah: Meta 23.4%, WorldPop 12.5%), DR Congo (no census since
1984), Lebanon (no census), Bulgaria and Lithuania (against the census grid Meta misplaces
26% at 10 km, WorldPop 6–8%), Denmark (Meta puts 1.15 M within 5 km of Copenhagen,
WorldPop 0.63 M), India's districts (states agree, D 1.2%; districts do not, D 10%:
Bangalore 15.3 M in Meta and 8.3 M in WorldPop, Ahmadnagar 5.1 M and 10.5 M; WorldPop's
input is state totals, and there has been no census since 2011), and the Niger Delta (an
area where Meta finds dense settlement and WorldPop a tenth of it; check imagery).

**Caveats.**
- Census tests cover Europe, the Netherlands at 100 m, Burkina Faso and three US states.
  Nothing tests Asia or Latin America at fine scale, and most of Africa has no recent
  census to test against.
- The census figures used to confirm the defects are from secondary sources; Uzbekistan,
  Turkmenistan, Kuwait and Equatorial Guinea are not verified at all.
- Place circles use Natural Earth points, which are approximate; 1 km results depend on
  where the point sits.
- geoBoundaries' ADM units are not always the census's, and D over units depends on their
  size, so compare it within a country more than across.
- WorldPop R2025A is an alpha release; its numbers may change.

## Real areas through the counter (F-34, F-35, 2026-12-14)

18,965 real language and people-group areas counted the way the app counts them, first
over the packs from Meta's maps (with the 38 WorldPop places), then over the trial build
with every country from WorldPop. Two sets: Glottography's digitized *Atlas of the World's
Languages* (Asher and Moseley 2007, CC BY 4.0, release v2.0: 5,509 contemporary areas and
1,060 traditional-only ones, "time of contact" areas in the Americas and Australia), and a
set of people-group areas whose license is not settled, so neither its shapes nor its
figures for any one area are published here. Research code, not in the repo.

**Method.** Each feature is read the way `web/files.js` reads a file (`featureRows`:
Polygon, MultiPolygon or GeometryCollection parts, the ring checks, rings made continuous
across 180°), then counted by `ingest/resolve.py` with static.js's ceiling step, summing
the cells over every pack whose footprint holds them (`scripts/packstore.PackStore`).
Each area at Normal and at Fine; invalid shapes also repaired (`make_valid` on each part,
then a union) and counted again for comparison.

**Parity first.** 12 real areas chosen to be awkward (across 180°, all of the USA, many
holes, thousands of parts, parts drawn inside other parts, seams between Meta and WorldPop
countries, small shapes) went through the app itself in headless Chrome over a 45-country
build: `TallyFiles.read` on a GeoJSON file, `TallyStatic.query` on each row. Resolution,
cell count and total matched the Python count exactly in all 24 answers (Normal and Fine).

**A bug in the Python reference (fixed, fccc220).** h3's `geo_to_cells` lists a cell once
per part of a MultiPolygon that holds it, and `resolve()` kept the duplicates, which also
fed its area estimate, its resolution and the cell cap. static.js joins the parts, so the
app was right. Two half-overlapping squares over Yaoundé: app 2,707,917, `resolve.py`
3,912,106. Among the real areas, 597 have overlapping parts; with the bug, 470 Normal totals
and 4 resolutions differed, the worst by +20.9%. `resolve()` now dedupes the cells, and a
test checks the two squares.

**Load and limits.**
- All 18,965 counted at Normal and at Fine. None refused, no H3 errors, no file problems.
- 875 invalid shapes (874 with one part drawn inside another, 1 ring crossing itself): the
  app's count equals the repaired count for all of them.
- Time per area, Python on a desktop, one core, compute only (pack decoding, 84 s in all,
  is separate):

  | | Median | p95 | Max |
  | --- | ---: | ---: | ---: |
  | Normal | 0.018 s | 0.21 s | 10.2 s |
  | Fine | 0.044 s | 0.47 s | 18.1 s |

  Time follows the number of corners, not the area. At Fine: under 1,000 corners, median
  0.03 s; 1,000–10,000, 0.20 s; 10,000–100,000, 1.1 s (p95 6.6 s); the 5 areas of 100,000
  corners or more, 5.8 s (max 18.1 s: Glottography's "English", 478,885 corners in 851
  parts). The browser's times on the parity areas were within about 10% of Python's on the
  same desktop. The slowed phone of F-25 was not measured. The whole run took 1,518 s with
  3 processes.
- **The 40,000-cell cap never binds.** The most cells at Fine was 27,991; Normal never
  went over 4,000. Fine is one level finer (about 7 times the cells), so it stays near
  28,000 at most; the cap could only bind at resolution 3, and no area needed that.
- Normal's resolution: 3 for 7 areas, 4 for 87, 5 for 579, 6 for 2,173, 7 for 4,892, 8 for
  5,686 and 9 for 5,541 (for those, Fine is the same level).
- **How much Fine changes the answer** (where it is a different level), Fine minus Normal:
  median +0.16%, IQR −0.29% to +1.07%, 5th to 95th percentile −2.7% to +5.6%; by size, a
  median absolute change of 0.6–1.0% and a 90th percentile of 3.9–6.6%. The outliers, up
  to +856%, are thin or ragged shapes along coasts.

**Zero people.** 276 areas read 0 from the packs with Meta's maps. With every country
from WorldPop: 124 are empty in both (empty land: the Canadian north, the Amazon, inland
Papua New Guinea; shapes that miss their village; Martinique, which has no pack); 112
have people (gaps in Meta's files: interior Alaska, where Glottography's "Lower Tanana"
reads 109,933; DR Congo, where "Songo" reads 105,731; Indonesia's small islands; Algeria by
Figuig); 22 touch no pack and are empty in both (places with no pack, such as Svalbard,
Tokelau and St Helena, and San Andrés, outside Colombia's outline); 18 touched no pack before and have people now
(western Alaska and the Aleutians, Easter Island, Tikopia: Meta's files were empty there,
so the footprints did not reach them).

**Seams.** 1,241 areas had people counted from both a Meta and a WorldPop pack (commonest
borders: India–Pakistan, USA–Canada, India–China, Vietnam–China, India–Myanmar). In the
median one the smaller source held 0.22% of the people. Splitting each by country and
moving every country to WorldPop: the side that was already WorldPop barely moved (median
+0.00%, 95th percentile +4.7%; 119,132 people in all across 1,106 areas, the strip its
clip had given to a Meta neighbor), and the Meta side moved as Meta countries moved anyway
(median +1.6%, IQR −10.5% to +14.2%). No sign of people lost or counted twice at a seam.
With every land border between two WorldPop countries there are no such seams now.

**Over the WorldPop trial build** (1,355 s, no refusals, no errors; every area landed on
the same resolution in both runs, so the differences are the data). The world total went
from 7.77 to 7.85 billion (+1.0%). WorldPop against the packs from Meta's maps, over the
18,623 areas with people in both:

| Areas | Count | Median | IQR | Median absolute |
| --- | ---: | ---: | --- | ---: |
| All | 18,623 | +0.0% | −9.9% to +15.0% | 12.2% |
| Counted from Meta before | 15,621 | +2.1% | −12.6% to +19.2% | 15.4% |
| Seam before | 1,241 | +0.0% | −2.9% to +3.5% | 3.1% |
| Counted from WorldPop before | 1,761 | +0.0% | 0 to 0 | 0.0% |

By size (median absolute difference): under 100 km² 26.6%; 100–1,000 km² 16.5%;
1,000–10,000 km² 11.3%; 10,000–100,000 km² 7.3%; over 100,000 km² 3.1%. By density: under
10 people/km² 25.1%; 10–50 14.2%; 50–200 10.2%; 200–1,000 8.8%; over 1,000 9.0% (median
+2.6%: WorldPop puts more people in cities). The two sources agree on big areas and
disagree on small and sparse ones. Most of the largest country-level shifts follow
national totals that differ by 10–90% (the Solomon Islands, Greece, and the defects above);
Colombia (median −28%) is where people are, not how many. Glottography examples: "Zufār"
(Oman) 496,593 from Meta, 11,192 from WorldPop (Meta's desert artifact); "Lodiya" (DR Congo)
1,801 and 190,125; "Kalabari" (Niger Delta) 349,415 and 35,076, not explained (see Unclear,
above).

## Whole people

Since 2026-10-18 every cell holds a whole number of people (`whole_people` in
`build_packs.py`; see ARCHITECTURE.md). After the rebuild of all 198 countries, none of
their 115,021,057 cells held a fraction or less than one person, and the world total was
unchanged to the person (5,482,074,121). The 24 coarsest cells over 16.7 million people
(float32's limit for exact integers) can be a person or two off a whole number. The city
check was unchanged (545 cities, median 3.4 km, p = 0.487).

## Plausibility against Natural Earth

Checked once against Natural Earth's `POP_EST` (Meta's maps): 132 of 140 countries are within
0.75–1.33×. Greece's 7.7 million is low in Meta's own data (about 28% low everywhere, Athens
2.6 million). Guyana's 0.56 million and the Solomon Islands' 0.39 million were thought to be
too, but F-32 found they were the clip: geoBoundaries' outlines left out 36% and 44% of
Meta's people there (coasts and whole islands), which the grown clips of F-36 keep. Moldova's
4.0 million is above Natural Earth's figure because Natural Earth excludes Transnistria.

## The coverage map

```bash
uv run python scripts/coverage_map.py
```

Writes `docs/img/coverage-map.png` (the README's map) and `docs/img/coverage.json`. It shows
which countries have a general-population GeoTIFF in Meta's HDX catalog, which have a
built pack (`--loaded` takes an explicit list instead), and lists the countries with no
Meta raster at all. Outlines come from Natural Earth 1:50m, cached under `data/`. Pillow's
built-in font is ASCII-only, so the script uses a system TrueType font when it finds one and
transliterates otherwise (or Curaçao and Åland would render as boxes). It pages the HDX
catalog 200 rows at a time: at 25 a page, the count changed between runs because CKAN's
ordering shifts between requests.
