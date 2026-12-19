# How Tally works

Tally answers one question: how many people live inside this shape? It does the expensive
work once, when data is prepared, so a question is answered by summing a few thousand
numbers in a browser, not by reading gigabytes of raster.

```
                     prepared once (scripts/build_packs.py)                  per question
 ┌──────────────────────────────────────────────────────────────────┐   ┌──────────────┐
 GeoTIFF ─clip to outline─▶ H3 cells, res 9 ─roll up─▶ res 8..3 ─▶ country packs ─▶ browser
 (WorldPop 100 m,           (sum per cell)                         (static files)   (h3-js sums)
  Meta 30 m for 3)
```

There is no server and no database. `scripts/build_static.py` writes `dist/`: the app in
`web/` plus the chosen countries' packs, plain files that any web server can serve. The
browser downloads the parts of the packs a question needs and answers it with
`web/static.js`.

## Data

**Population.** [WorldPop][worldpop] Global2 (release R2025A, constrained, 100 m, year
2020, CC BY 4.0) for 230 countries and territories (`ingest/config.WORLDPOP_COUNTRIES`,
downloaded by `ingest/worldpop_hub.py`). Meta's [High Resolution Population Density
Maps][hrsl] (30 m, CC BY 4.0) for three islands where WorldPop's maps are measured worse:
Micronesia, Palau, and Wallis and Futuna (`META_COUNTRIES`); `ingest/hdx.py` finds their
GeoTIFFs through the Humanitarian Data Exchange's CKAN API and needs no key. Until
2026-12-15 Meta's maps were used for 195 countries and WorldPop's only where Meta had no
usable file; the comparison that changed it (F-32) is in [VERIFICATION.md](VERIFICATION.md)
and [DATA_SOURCES.md](DATA_SOURCES.md). Each pack records its source, so the app can say
which one a number came from.

**Outlines.** WorldPop's files are each cut to one country (at LSIB's borders), and no pixel
has people in two of them (`audit_overlaps.py` reads them all), so since F-48 each is counted
whole, with no clip (`overlaps.counted_whole`). A clip could keep no one out who belongs
elsewhere; it only lost a country's own people where its outline has no coast or island. The
[geoBoundaries][gb] ADM0 outlines (CC BY 4.0; GADM's license was avoided on purpose) are
generalized and often run inland: used plain they cut off 35.4 million people, much of Mumbai
and all of central Buenos Aires among them, and grown 0.1° (shell v80) still 915,299, Ushuaia,
San Andrés and Car Nicobar among them. Two sources are still clipped. Meta's files cover a
country's whole bounding box (Cameroon's holds 106 million people, 79.6 million of them in its
neighbors), so the three Meta islands, which have no neighbor within reach, are clipped to
their outline grown 0.1° (`boundaries.CLIP_GROW_DEG`). And the Palestinian Territories' file is
divided along Israel's outline, as East Jerusalem is counted in Israel's pack. The outline drawn on the map, the no-data
mask and the country's area stay the plain outline, the whole of it (before F-36 a Meta
country's area was its outline less the overlaps it gave away; 100 areas moved, most by
under 1%, India +4%, as its outline includes the Kashmir it claims). Eleven
territories with no usable geoBoundaries outline (HKG, MAC, JEY, VIR, PCN, GRL, SXM, MAF,
NFK, SPM, ESH) take Natural Earth's outline
(`ingest/boundaries.py`). Greenland's geoBoundaries coast runs inland of its towns and kept
265 of its 55,581 people. Outlines write longitudes from −180 to 180, and so do WorldPop's
grids, but Meta's for Fiji, Kiribati and New Zealand ran on past 180 (to 181.8° for Fiji),
so a raster that does is clipped against its outline moved by 360° as well
(`raster.clip_for_grid`); without it, Fiji's Lau islands and New Zealand's Chatham Islands
were left out (F-37).

**Overlaps.** Neighboring outlines come from different national sources and disagree
about where a border runs, so they overlap in strips along it. A raster that holds only its
own country's people can share that ground with its neighbor without counting anyone
twice, so the overlap is not cut: both clips keep it (`overlaps.kept_by_both`). Every
WorldPop file is like that, and since F-36 every land border is between two WorldPop
countries, so no overlap is cut today; the overlap audit checks that no one is in both
rasters of a pair. Meta's bounding-box files are not like that: with Meta's maps for most
countries, the people in the strips were in both packs (1.67 million), so from F-30 until
F-36 each overlap was split along [geoBoundaries CGAZ][cgaz], a global set with no
overlaps: the part in A's CGAZ unit went to A, the part in B's to B, and the rest (in
neither, or in a disputed unit of its own) to the side whose raster held more people there,
or all of it by people when CGAZ has no unit for one side (it folds Puerto Rico, Guam and
other territories into their parent). That rule stays in `ingest/overlaps.py` for any pair
where one file could hold the other's people. `scripts/split_overlaps.py` records every
pair once and checks it in as `reference/overlap_split.json`; the build still reads CGAZ
(162 MB, downloaded once, pinned to one release and checked by hash), though it now cuts
nothing. A place whose raster is added to another country's pack (Palestine's people in
East Jerusalem, in Israel's; `build_packs.ADDED_TO`) is
clipped to the host's outline less what it gives away, so the audit reads it as its own
outline; Norfolk Island's, Christmas Island's and Cocos's files go into Australia's whole. Morocco's geoBoundaries outline holds all of Western Sahara, which is built on its
own, so its drawn outline and area stop at 27°40′ N (`boundaries.outline_path`). CGAZ alone
was not used for clipping: its simplified coasts would drop about 20 million people, and it
has no unit for 25 of Tally's territories.

**Binning.** `ingest/raster.py` streams the raster window by window. Each populated pixel's
center goes into the H3 cell that contains it, at a base resolution of 9 (about 0.1 km²).
The cells are then rolled up into their parents down to resolution 3 (`ingest/pyramid.py`),
so every level sums to the same total. Some Meta GeoTIFFs store their strips out of order;
these are read in file order, which makes Algeria 15 times faster with identical output.

**Whole people.** The models spread people in fractions: WorldPop gives each building in
rural Canada a share, so most of Canada's finest hexagons held under half a person and the
map showed colored hexagons labeled "0 people". So the pyramid is converted to whole
people before it is packed (`whole_people` in `scripts/build_packs.py`). The country's
rounded total is shared among its resolution-3 cells, then each cell's whole people among
its seven children, in proportion to the model's figures, by largest remainder (ties to the
lower H3 index, so rebuilds are identical). Every level still sums to the same total, every
cell's children sum to it exactly, and no cell moves by as much as 2 people. Where people
live thinly, a parent's one person lands in its likeliest child instead of a tenth in each:
Canada's finest level went from 2.77 million cells to 0.94 million.

## The counting rule

A drawn shape is covered with the H3 cells whose **centers** lie inside it
(`polygon_to_cells`). That makes any set of shapes that do not overlap a clean partition:
adjacent shapes never count a cell twice and never leave a gap. At coarse resolutions that
made a cell on the edge, which can be 36 km² or more, fully in or fully out, so a big shape
took in villages outside it and left out some inside.

**The edge is counted in finer cells** (F-52, 2026-12-15; `ingest/edges.py`, and the same walk
in `static.js`). A cell wholly inside the shape counts in full. One the edge may cross is split
into its children, again and again, and only the last ones whose centers are inside count. The
people found are exactly those a cover of the whole shape at the last level would find, for a
fraction of the cells: about 2.65 times more edge cells per level, not 7. The last level is
resolution 9 for a shape Normal draws at resolution 6 or finer (up to about 144,000 km²), and
resolution 7 beyond, where full detail would download tens of megabytes. It depends on the
shape alone, never on the detail picked or on what a browser has saved, so Normal and Fine give
one total and so does every browser. The map still draws one size of hexagon: one on the edge
shows only the people inside the shape. On 18,375 real areas Normal was over 5% off for 6.9%
of them, now for 0.1% ([VERIFICATION.md](VERIFICATION.md)). Two neighboring shapes still share
no one when both have their edges counted at the same level; beside one counted at resolution 7,
the strip between them is as sharp as that level.

The resolution is chosen per question (`web/static.js`, with the Python reference in
`ingest/resolve.py`):

- **Normal:** the finest resolution at which the shape needs about 4,000 cells or fewer.
  A city block and a continent both come back as a few thousand hexagons.
- **Fine:** the same count drawn exactly one level finer, but never finer than the source's base resolution,
  since nothing is stored below it.
- A shape that needs more than 40,000 cells is refused with a message. It is never quietly
  answered at a coarser level than the one asked for. The cells its edge crosses count too
  (F-53): a long thin shape has few centers inside and a very long edge. Normal, which picks
  its own level, goes coarser for that; Fine stays one finer than Normal, or refuses.

**Sides over 180° long** (F-53). Files write a shape across the 180° meridian with its corners
jumping from +179 to -179, so a longer side is read as crossing it. A shape drawn with a side
that long means what it looks like, so the app adds corners along the side as it is drawn
(`shortSides`), and links and saved files carry them. A file's box from -180 to 180 would fold
to no width, so it is read as the whole way round (`openRing`, `open_ring`). A shape wider than
360° is refused.

## Country packs

`scripts/build_packs.py` writes one pack per country into `data/packs/`, plus a
`catalog.json` that lists them, computed straight from the rasters.

- **Format.** A pack is self-describing, because a copy saved in a browser outlives the
  catalog that listed it: the `TLYP` magic, a format major and minor version, a JSON
  header (country, source, data version, sections, total), padding to 8 bytes, then for
  each resolution the sorted H3 indexes and float32 populations. The full layout is in the
  `build_packs.py` docstring.
- **Parts.** Large countries are split into parts by their resolution-3 ancestor, taken in
  H3 index order and cut at 16 MB of raw data (about 3 MB gzipped). A part answers any
  cell whose resolution-3 parent is in its `footprint`, so the client knows exactly which
  parts a shape needs with no outlines at all. A first count over São Paulo downloads one
  part of Brazil, not the whole of it. Brazil has 10 parts, the USA 14, India 16 and China
  19. All 233 countries come to 463 MB from WorldPop (2026-12-15; 373 MB with Meta's maps,
  whose people sit on fewer cells; 198 were 412 MB before whole people, which compress
  better).
- **Overviews.** A continent has one small pack holding only resolutions 3 and 4, its countries
  merged (`tier: "overview"`, 350 KB for all six), so the Country tab can show a continent with
  no country's download. `build_static.py` writes them for what it builds, and the catalog lists
  them under `continents`, apart from `countries`. They have no footprint and `static.js` keeps
  them out of its cell index: a drawn shape never reads one, or it would count people twice.
- **A country's overview.** A country of 250 KB or more also has one (129 of them, 7.7 MB): its
  own cells at every level down to the picker's Fine, and at least to resolution 6, listed as
  the entry's `overview`. These do answer drawn shapes, because they hold exactly what the
  country's parts hold at those levels, cell for cell (`browser_countries.py` checks it). At a
  level an overview has, `static.js` reads it in place of the country's parts when that costs
  fewer bytes than the parts still missing: all of a country's parts or none, never both, so no
  one is counted twice. India's Country tab takes 302 KB, not 46 MB. `build_static.py` writes
  these too, so no country's pack changes. A country saved for offline use owes nothing and
  keeps reading its parts; if an overview cannot be downloaded, the parts are tried instead.
  Most of them (87) have a second one, the entry's `edge_overview`, with resolution 7 alone
  (18.5 MB in all, India's 1.3 MB): only the edge of a huge shape reads it.
- **Names.** Pack files are named by content hash and never change, so hosts and browsers
  can cache them forever.

## The browser client

`web/` is a static site with no build step: MapLibre GL with the OpenFreeMap basemap,
Terra Draw for drawing with a mouse, and h3-js. Libraries and fonts are vendored in
`web/vendor/` by `scripts/vendor_libs.py` (checked against the npm registry's hashes).

In static mode, `web/static.js`:

1. reads `catalog.json` and works out which parts a shape's cells fall in;
2. downloads the parts it does not have yet (or, for a shape big enough to be read at a coarse
   level, the country's overview), checks their SHA-256, and stores them in IndexedDB, so later
   counts and offline use cost nothing;
3. sums the cells, keeping only the resolution a question reads in memory, up to 96 MB,
   least recently used first out;
4. if a part cannot be downloaded, says "At least N" and names the missing country rather
   than undercounting quietly.

The page grays out land it has no data for (`build_static.no_data`, from Natural Earth
minus the built countries' outlines). The **Country** tab sums a country's own packs at
one level, with no outline or polyfill, from its overview if it has one; a continent takes the
same path from its own.

**Files of shapes or points** (F-02). The **Files** tab reads GeoJSON, CSV, KML, KMZ and
Shapefiles (zipped or loose) in the page: nothing is uploaded. `web/files.js` turns the files
picked into the rows of one list; `togeojson` and `shpjs` load only when such a file is opened, and the service
worker caches them for offline use. `app.js` sends each row through `TallyStatic.query`
one at a time, at its own level, so a row's number is what drawing that shape would give,
and keeps only the row's numbers: its hexagons are counted again when it is picked. Rows
that cannot be counted stay in the list and say why, and the Save buttons carry the file's
own columns. A file over 500 rows or 64 MB is refused, not cut short. The sum of the rows
is shown with a note that people in overlapping shapes count once per shape; shapes that
adjoin and land on one level partition exactly (500 in Cameroon: the sum equals the box
at that level), and shapes on different levels stayed within 0.22% (649 zones).

Tally's own saved GeoJSON comes back as it was saved (F-41): a circle by the center and radius
it stores, so it is the same polygon and the same count, unless a map tool has since moved its
outline; a whole country or continent, which has no outline, is picked again in the Country tab.
A file of one row shows its heatmap without being picked.

**Shareable links** (F-05). Under the Save buttons, a phone shows Share with the usual
share icon, which opens its share sheet with the link alone (words beside it would be copied
too, and pasted into an address bar they search instead of opening the page); elsewhere
Copy link puts the link on the clipboard. The link opens the same count for whoever it is
sent to: `#country=CMR`, `#continent=Africa`,
`#circle=<lat>,<lng>,<km>` or `#shape=<corners>`, then `&detail=normal` or `&detail=fine`.
The part after `#` never reaches a server, and `app.js` takes it out of the address bar as
it starts, before the hosted site's analytics beacon loads, so a shape is never part of an
address a page reports. A shape's corners are millionths of a degree, each the step from the
one before (zigzag varints, base64url). Drawn corners and picked points are rounded to a
millionth of a degree (about 11 cm) as they are made, so the link holds them exactly and
opens the same number: `linkFor` offers a link only if it reads back to exactly the count
shown, so a row of a file offers none. A shape's or circle's link needs its detail, which
comes last, so a link cut short says it cannot be opened rather than counting less. Detail
from a link is not remembered as the visitor's setting.

**App shell and service worker.** `index.html` loads `static.js?v=N`, `files.js?v=N`, `app.js?v=N` and
`style.css?v=N` and `i18n.js?v=N`, and `sw.js` sets `SHELL_VERSION = "N"`. Both change together on every change
to one of those files (`tests/test_web_shell.py` fails if they drift). This exists because a
cached `app.js` once paired with a newer page that no longer sent a field it read: the map
went black and nothing said why. The app now says "Tally has been updated. Reload to get the
latest." when an answer is missing a field it needs. The service worker never caches packs
(they live in IndexedDB) or tiles.

**A tab left open across a release** (F-31). A page keeps the scripts and catalog it
loaded, and a deploy that rebuilds a country renames its pack files. So a 404 on a pack
makes `static.js` read the catalog again and run the query once more, and the panel says
"A new version of Tally is available." with a Reload button when the data changed or a
newer service worker took over (the page asks the worker its version: `sw.js` answers
"version"). It looks for a new worker when the tab comes back into view and hourly. Reload
keeps what was counted (`sessionStorage`); the page never reloads by itself.

**Languages** (F-01). `web/i18n.js` runs first and loads `web/i18n/<lang>.json` for the
language picked (the globe beside the ?, or About), else the browser's, else English
(en.json, the reference, fills any key a language lacks). The panel stays hidden until the
words are in, so no one sees English turn into French. Numbers, lists, dates and country
names come from the browser's `Intl`. `index.html` keeps its English, for link previews and
search engines, and marks each piece with `data-i18n`; `tests/test_i18n.py` keeps en.json in
step with it. Errors from `static.js` that a person reads carry a key for `app.js` to say
them in the visitor's language; their English message stays for logs and the checks.
Exported files keep English keys, as other tools read them. The basemap's place names come
from its tiles, which carry many languages (`name:fr`); app.js's `localizeLabels` points
each label at the visitor's.

**Earlier design.** Tally began with a PostGIS database and an API serving the same cells.
The static app replaced it: it answers the same questions with no server, works offline,
and keeps every drawn shape on the device. Its Python resolution rule lives on as
`ingest/resolve.py`, the reference the browser is checked against.

## Invariants

These are easy to break and hard to notice:

- `web/static.js` and `ingest/resolve.py` implement the same rules. Change both together;
  `scripts/browser_parity.py` checks 20 shapes in headless Chrome.
- Bump the shell version in both `index.html` and `sw.js` on any change to `static.js`,
  `app.js`, `style.css`, `i18n.js`, `web/i18n/*.json` or `sw.js`.
- Every word a person sees goes through `t()` with a key in `web/i18n/en.json`, and every
  language file has the key (`tests/test_i18n.py`).
- Never remove a field from an answer that a cached client may read. To an installed PWA,
  that is a breaking change.
- Keep the `population-outline` layer and the drawn shape in any heatmap change.
- A link opens exactly the count it was copied from: drawn corners and picked points stay
  rounded to a millionth of a degree, and a link format changes only so old links still
  open (`scripts/browser_links.py`).
- A pack's format major changes only when old readers must refuse it; additions bump the
  minor.

## Decisions

| Decision | Why |
| --- | --- |
| H3, assigned by cell center | Hierarchical, so one roll-up serves every zoom; the center rule makes shapes partition cleanly |
| Edge cells counted at a finer level | As exact as full detail for a few thousand more cells; one total for Normal and Fine (F-52) |
| Base resolution 9 | About 0.1 km², several source pixels per cell (about 11 at 100 m, 117 at 30 m) |
| Divide people between countries at ingest, not at query | Each person belongs to exactly one country, so summing countries is always safe |
| geoBoundaries for outlines | CC BY 4.0; GADM's license restricts redistribution and commercial use |
| WorldPop for every country but three islands, 2020 (F-36) | Closer to census counts where it could be tested, maintained, the UN's latest totals, one method everywhere; Meta kept where WorldPop is measured worse and no shape can mix the two |
| WorldPop's files counted whole, no clip | Each holds only its own country's people and no two share a populated pixel, so a clip only lost coasts and islands (915,299 people in 72 countries, F-48) |
| Static packs, no server | Nothing to run but a web server, works offline, and nothing a visitor draws leaves the browser |
| One pack per country, split by region | A first count downloads only the region it needs, and every file stays small |
| A PWA, not a native app | One code base; installs on phones and desktops |
| Vendored libraries and fonts | No third-party CDN that can break or track the site |

## Verification

Totals are checked against each country's own outline and total, and population positions are
checked against Natural Earth city locations. See [VERIFICATION.md](VERIFICATION.md).

[hrsl]: https://dataforgood.facebook.com/dfg/tools/high-resolution-population-density-maps
[worldpop]: https://www.worldpop.org
[gb]: https://www.geoboundaries.org
[cgaz]: https://www.geoboundaries.org/globalDownloads.html
