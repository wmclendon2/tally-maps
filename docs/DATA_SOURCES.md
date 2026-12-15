# Population data sources

A briefing on the gridded population datasets Tally could use: how Meta's and WorldPop's
maps are made, where they agree and differ, and what else exists. First written
2026-10-19 from public documentation; updated 2026-12-15 with Tally's own measurements
(F-32, method and results in [VERIFICATION.md](VERIFICATION.md)) and the decision they
led to (F-36 in [ROADMAP.md](ROADMAP.md)): Tally moves to WorldPop for every country but
three islands.

## In short

- **Tally uses WorldPop.** Every country and territory is built from WorldPop Global2
  (release R2025A, constrained, 100 m, year 2020), except three islands that keep Meta's
  30 m maps: Micronesia, Palau, and Wallis and Futuna (`ingest/config.py`,
  `WORLDPOP_COUNTRIES` and `META_COUNTRIES`). Decided 2026-12-15.
- **Why, measured.** Against census counts finer than either model's inputs (Europe's
  2021 1 km grid in 28 countries, the Netherlands' 100 m grid, Burkina Faso's 2019
  villages), WorldPop was closer in most countries at every scale from 1 km up. Meta's
  files had defects WorldPop's do not: 13 countries' people in the wrong provinces (about
  21 M people), Greece 28% and the USA 7% short of their censuses, most of Alaska empty.
  WorldPop's totals follow the UN's latest estimates; Meta's are frozen at older ones.
- **Meta's maps are frozen.** 192 of Meta's 205 population datasets on HDX carry the
  caveat *"as of 2024, Meta's high resolution population density maps are no longer being
  updated."* The one exception since is India, whose 2025 file was published in June 2026.
- **WorldPop is maintained, but still an alpha.** Global2 has a map for every year 2015 to
  2030 for 242 countries and territories (CC BY 4.0). The release, R2025A v1 of
  September 2025, is labeled *alpha* and "may change over the coming year", with changes
  "documented as they are made". As of 2026-12-14 none has been: no newer release, no
  change log, the same v1 files.
- **They ask the same question differently.** Meta finds buildings in 0.5 m satellite
  imagery and spreads census counts over the settled 30 m pixels. WorldPop predicts a
  density surface at 100 m from a library of covariates (buildings, night lights, roads,
  land cover, terrain…) and spreads census counts in proportion to it, only in cells
  mapped as built.
- **Both rest on censuses, often old and coarse.** Meta's inputs are the 2010 round of
  censuses at fine units. WorldPop's are newer where a recent census exists, but often at
  coarser units (India: 35 state totals, where Meta had 5,967 sub-districts), and in 139
  of its 242 countries each unit keeps a fixed share of the national total from year to
  year.
- **No other open dataset is a like-for-like alternative.** The EU's GHS-POP is global at
  100 m but spreads coarser census data; LandScan is 1 km and measures a different thing;
  bottom-up estimates (GRID3) are better but exist for only a few countries. Details at
  the end.

## Side by side

| | Meta (HRSL) | WorldPop Global2 |
| --- | --- | --- |
| Made by | Meta's Data for Good with CIESIN (Columbia University) | WorldPop, University of Southampton |
| Method | Machine-learning building detection on satellite imagery, then census counts allocated to the settled pixels | Random-forest density model (`popRF`) used as weights to split census counts ("top-down dasymetric"), only in built cells ("constrained") |
| Where buildings come from | Meta's own detection on commercial Maxar (DigitalGlobe) imagery; the citation says © 2016 imagery | GHSL built surface and volume (EU), Google Open Buildings v3, Microsoft footprints, World Settlement Footprint, OpenStreetMap; non-residential buildings left out (GHS-NRES); modeled year by year |
| Resolution | 1 arc-second, about 30 m | 3 arc-seconds, about 100 m |
| Years | One snapshot per country: 2018, 2019 or 2020 (India 2025) | Every year 2015–2030, as of 1 January (Tally uses 2020) |
| Countries | 196 files in Tally's list (Jersey's has no data over the island); Meta says "160+" | 242; 9 uninhabited territories and the Vatican not modeled |
| Census input | CIESIN's GPWv4 Revision 10 (2017): one census per country, the 2010 round (median year 2010, range 2001–2015), at GPW's finest units; estimates where there was no census (DR Congo's are based on its 1984 census). India's 2025 file does not say | One or two input years per country (WorldPop's census table): two rounds in 103 countries, one in 139. Often at a coarser level than the finest available, so the two rounds nest. Estimates or projections where there is no recent census |
| National totals | Scaled to the UN estimate for the map's year by one national factor | Aligned to the UN World Population Prospects 2024, as of 1 January |
| Age and sex | 6 layers besides the total: women, men, under-5s, youth 15–24, 60+, women 15–49 | Every 5-year age group by sex (0–1, 1–4, 5–9 … 90+), every year |
| File extent | The country's bounding box, neighbors included (CMR's holds 79.6 M people outside Cameroon) | The country only, split by the US State Department's LSIB boundaries |
| License | CC BY 4.0 | CC BY 4.0 |
| Status | No longer updated (2024) | R2025A v1, "alpha"; the documented changes promised have not come (2026-12-14) |
| Validation | A self-evaluation (2017) and a few independent studies (Malawi, Bioko, Bihar), which compared it with WorldPop's older Global1 | Internal only: the model's out-of-bag fit at admin-unit level (median 90%). Two papers describing it are preprints under review |
| In Tally | 3 islands (Micronesia, Palau, Wallis and Futuna) | 230 places (`ingest/config.WORLDPOP_COUNTRIES`) |

## Where each country's numbers come from

A top-down map is only as good as the census counts it spreads. Inside a census unit, the
answer is an allocation by building map, with no census information in it. Each
dataset's inputs per country are published: WorldPop's census workbook and "Table 1"
(the years actually used), and the file Meta's census page links, which is GPW's country
summary. Compared for the 195 countries Meta covers (160 of them with over 1 M people):

- **Census age.** Meta's inputs are old but mostly real counts: median census year 2010;
  under 1.5% of these countries' people are in countries whose census predates 2005.
  WorldPop's are newer where a census of the 2020 round exists (the USA 2020, Brazil
  2022, Mexico 2020, Kenya 2019, Ghana and Côte d'Ivoire 2021, Burkina Faso 2019, Mali
  2022, South Africa 2022 and others). But for 24% of these countries' people WorldPop's
  inputs hold no census or register count at all, only estimates or projections (Nigeria,
  Ethiopia, Egypt, DR Congo, Uganda, Angola, Thailand, Iraq and others). For Nigeria and
  DR Congo both sources rest, at bottom, on censuses of 2006 and 1984.
- **Unit size.** This is where they differ most. Meta's inputs had at least 3 times as
  many units as WorldPop's in 35 of the 160 larger countries, holding 45% of the people:
  India 5,967 sub-districts against 35 states, Brazil 316,461 against 5,572, South Africa
  86,983 against 213, Mexico 73,613 against 2,469, Kenya 7,150 against 307, Mali 765
  against 14. WorldPop's had at least 3 times as many in 18 (4% of the
  people): Colombia 55,442 against 1,120, South Korea 3,483 against 251, Zimbabwe 1,883
  against 91. WorldPop's units hold over 1 M people on average in India (41 M),
  Bangladesh, Mali and a few others: 30% of the people. Both
  are coarse (250,000 to 1 M people a unit) in Nigeria, DR Congo, Cameroon, Chad, Senegal
  and Indonesia. The counts in WorldPop's table are not always self-consistent (its USA
  row lists 10.5 M units, the 2010 block count, where its 2020 input had 7.7 M), so treat
  them as indicative: Benin's row says 1 unit, yet the 2020 map shows its 77 communes' edges.
- **Shares fixed over time.** Where WorldPop had one input year, or two that projected
  implausibly (139 of 242 countries; 112 of the 195, with 47% of their people), each
  unit keeps its share of the national total in every year. A district that grew faster
  than the country since the input year (a capital, a boom town) is undercounted in later
  years, and a shrinking rural one overcounted. A reviewer of WorldPop's paper made the
  same point.
- **Same census or not.** Only 18 of the 160 larger countries rest on the same census
  year (within 4 years) in both. Everywhere else a comparison of the two mixes method,
  census round and growth.

So for a district-sized shape the census input sets how wrong the answer can be, and for
a shape smaller than the input unit only the building map is left. In India, WorldPop's
districts are allocations of state totals, and the two sources' districts differ by a
D of 10% (the share of people placed differently) while their states agree to 1.2%;
India has had no census since 2011 to settle which is closer.

## What the comparison found (F-32)

Measured 2026-12-14 over all 195 countries Meta covers, both maps binned by Tally's own
code into the same hexagons inside the same outlines. Method and full results:
[VERIFICATION.md](VERIFICATION.md#meta-and-worldpop-compared-f-32-2026-12-14).

- **"Where" agrees at coarse levels, not at fine ones.** With totals equalized, the share
  of people the two place differently (D, median over countries) is 27% in 0.1 km²
  hexagons, 17% in 5 km² ones, 7.5% in 250 km² ones, 6.5% over districts and 2.8% over
  provinces. Part of the fine-scale gap is 30 m against 100 m; most of what remains at
  district level is different census inputs, or a defect.
- **Rural homes: the expected difference is not there.** The briefing expected Meta's
  building-by-building detection to find hamlets WorldPop misses. At Tally's scale both
  find the same settlements: WorldPop fills 1.6 times as many 0.1 km² hexagons, and the
  people only one source has are the fringes of the same villages (82% of WorldPop's
  "only" people are in a hexagon touching one Meta fills). WorldPop puts more people in
  sparse cells than Meta (1.28 times Meta's share under 50 people/km², median). Against
  census counts both overstate sparse cells, Meta more: in Europe, cells under
  50 people/km² get 2.9 times their census share in Meta and 2.3 times in WorldPop. In
  Burkina Faso both give villages under 500 people about twice their census share, and
  neither misses villages (Meta leaves 30 of 5,072 matched villages empty, WorldPop 1).
- **Inside cities: not systematic.** WorldPop is denser than Meta in the densest cells in
  about half the countries, thinner in the other half.
- **The year hardly moves "where".** WorldPop's 2018 or 2019 map against its 2020 one
  places 0.1% of people differently (median of 56 countries).
- **The national totals mostly differ by UN edition.** WorldPop's maps hold 1.7% more
  people than Meta's over the 195 (median per country +0.9%; 30 countries differ by over
  10%). Split with the UN's 2024 estimates as the common yardstick, the median gap is
  +2.1% from the older UN edition Meta was scaled to, −0.46% from WorldPop's 1 January
  date against mid-year, and −0.18% from Tally's clip.
- **Against census counts, WorldPop was closer in most places.** Europe's 2021 1 km grid
  (28 countries): people misplaced at 10 km, median 7.1% for Meta and 3.7% for WorldPop;
  WorldPop closer in 26 of 28. Its lead held in the 14 countries where its input was not
  that census (3.4% against 6.7%). The Netherlands' 100 m grid: WorldPop closer at every
  hexagon level. Burkina Faso's villages and communes: WorldPop closer at every level. The
  exceptions: Meta was better in Italy, Portugal and Ireland, where its census units were
  fine, and placed people into US census blocks slightly better in three states (the 2020
  census is WorldPop's own input there).
- **Both are pictures of where buildings are, not counts to trust cell by cell.** Against
  the Dutch 100 m grid both misplace about a third of people at Tally's finest hexagon.
  For a 1 km circle around a place, the two sources differ by a median 28%; for a 10 km
  circle where a typical person lives, 8.4%.

## The move to WorldPop (decided 2026-12-15)

**What was decided:** WorldPop Global2 R2025A, constrained, 100 m, year 2020, for every
country, except Micronesia, Palau, and Wallis and Futuna, which keep Meta's maps. Every
clip is the outline grown 0.1° (about 10 km north-south, less east-west away from the
equator), which takes in the coast. Since WorldPop's files each hold only their own
country's people, no outline overlap between two of them needs cutting: both clips keep
it.

**Why:**
- Closer to the census where it could be tested, and the lead held where WorldPop had not
  seen that census.
- Meta's files had errors no method difference explains, surviving at province level and
  each checked against census figures: provinces swapped or the capital's unit inflated
  in 13 countries (Estonia, Madagascar, Angola, Cambodia, the Republic of the Congo, Oman,
  Comoros and others), Greece 28% short, the USA 7% short, and no one in much of Alaska.
- Newer UN totals, one method and one year everywhere, and no seam where a Meta country
  meets a WorldPop one.
- A maintained source: a later year or release is a rebuild, not a change of method.

**Why three islands keep Meta:** WorldPop's maps are measured worse there. Micronesia's
file holds 33% fewer people than the UN total it is meant to match, with outer Chuuk
empty. Wallis and Futuna's holds 8,317 people in 2020 against the UN's 11,616. Palau's
puts 9,068 of its 17,102 people in Ngiwal, a state of a few hundred, and 286 in Koror,
home to about 11,000. None of the three has a land border, so no shape mixes the two
sources. Their clips are grown too, which added the people their plain outlines cut off:
3,442 in Micronesia, 458 in Palau, 280 in Wallis and Futuna.

**Why every clip is grown:** geoBoundaries' outlines are generalized and often run inland
of the real coast. Over the 195 countries they cut off 35.4 M of WorldPop's people: much
of Mumbai, all of central Buenos Aires, Kochi and Kollam, Cartagena, central Stockholm,
Abidjan's lagoon shore, Busan, whole islands of the Solomons and the Bahamas. Meta's
packs lost the same people. WorldPop countries were already clipped this way; now all
are. Kiribati's pack went from 93,423 people to 116,559 (2020 census 119,940), the
Solomon Islands' from 389,420 to 733,814 (2019 census 721,956).

**What was given up:**
- 30 m detail. Within a 0.1 km² hexagon, Meta's map traces buildings; WorldPop's spreads
  people thinly into the cells around a village.
- Finer census units in 35 larger countries (India, Brazil, South Africa, Mexico, Kenya,
  Malawi, Tanzania, Uganda, Mali, Bangladesh, Nepal and others), where Meta's
  placement inside a district rests on more census information.
- Stable numbers: a shape now counted from WorldPop instead of Meta moves by a median of
  about 15% (more for small and sparse shapes, less for large ones). The world total
  rose 1.0%, to 7,848,668,856.

**What to watch:**
- **An alpha release.** Its numbers may change with no change log to say how, and a new
  release renames every pack. Saved packs then go stale: F-13 and F-29 become needed.
- **The thin rural layer.** WorldPop places 4.1% of its people (median over countries) in
  0.1 km² hexagons Meta leaves empty, a few people each, mostly around settlements. How
  much of a sparse area's count is this layer is being measured.
- **Coarse inputs.** India's 35 states, Mali's 14 units; and fixed shares in
  139 countries, which ignore urbanization after the input year.
- **2020 against later years.** 2020 is close to many countries' input years. Later years
  are projections: covariates stop between 2020 and 2023, GHSL's 2025 buildings are
  themselves modeled, and WorldPop says uncertainty grows with distance from the census.
  Tally stays at 2020 until a refresh can be tracked (F-13, F-29).
- **Its own defects.** Uzbekistan probably has one: WorldPop puts Jizzakh at 8.0% and
  Sirdaryo at 6.2% of the country, twice Meta's shares, which are close to official
  figures (not verified).
- **No independent validation.** No published study checks Global2 inside its census
  units; both reviewers of its paper ask for one. Tally's own comparison is the only
  fine-scale test of it known here.
- **LSIB boundaries** are a US government view of disputed borders, now for every
  country's file.
- **One academic team's funding.** Meta's maps, though frozen, stay downloadable.

**What the switch took:** a change of default in `ingest/config.py`, a rebuild of every
pack, the overlap split redone (every pair now kept by both, none cut), and the checks in
VERIFICATION.md, all passed (shell v80). About and the attribution line name WorldPop and
the year, and About says a count saved before December 2026 may differ. A country's area
is now its whole outline: 100 countries' areas moved, most by under 1% (India +4%).

## Other datasets

| Dataset | Made by | Resolution | Years | License | For Tally |
| --- | --- | --- | --- | --- | --- |
| GHS-POP R2023A | EU Joint Research Centre | 100 m (Mollweide projection) and 1 km | Every 5 years 1975–2020; 2025 and 2030 projected | CC BY 4.0 | A possible third opinion, not a replacement: it spreads GPW's census counts over GHSL built-up areas, so it shares GPW's census age |
| LandScan Global | Oak Ridge National Laboratory | 1 km | Yearly, 2000 on | CC BY 4.0 since 2022 | No: it maps *ambient* population (where people are over 24 hours, workplaces included), not where they live, and 1 km is too coarse for small shapes. A rough national cross-check at most |
| GPW v4.11 | CIESIN (NASA SEDAC) | 1 km | 2000–2020 | CC BY 4.0 | No: census counts spread evenly over each admin unit. It is the census input behind GHS-POP, Meta's maps and WorldPop's older Global1, and the first input year of Global2 in many countries |
| WorldPop Global1 | WorldPop | 100 m | 2000–2020; constrained only for 2020 | CC BY 4.0 | No: replaced by Global2, which adds a second census round where possible, the UN's 2024 totals and footprint-based building masks. Its unconstrained maps put people in every land cell |
| Bottom-up estimates (GRID3, WorldPop) | WorldPop and GRID3 with national governments | About 100 m | Country by country (e.g. Nigeria around 2019) | Mostly CC BY 4.0, per release | Maybe later, per country: built from household survey counts rather than old censuses (Nigeria's last census was 2006), with uncertainty ranges. Only a handful of countries, mostly in Africa, and none kept up as a series |
| Kontur Population | Kontur | H3 hexagons, "400 m" (resolution 8) | 2023 | CC BY 4.0 | No: already on H3, but coarser than Tally's base and built *from* GHS-POP and Meta's maps, so not independent |
| Building footprints (Microsoft, Google Open Buildings, Overture) | — | Buildings | Various | Open | Not population: inputs that WorldPop already uses |

WorldPop now also answers "how many people live in this polygon" online, from the same
maps (its API v3, since about November 2026; up to 100,000 km² and 1,000 requests a day
without an account), and has previewed a portal for drawing areas. That is a cross-check
for a single shape, not a source for Tally's packs.

**The rural undercount study.** Láng-Ritter et al. (Nature Communications, 2025) found
that five global datasets undercount rural people near dam reservoirs, WorldPop the least
(−53%) and GHS-POP the most (−84%). Its WorldPop figure is for the older, unconstrained
Global1 maps, for reference years 1975–2010; neither Global2 nor Meta's maps were tested.
A reply by 19 authors from the datasets' producers (JRC, CIESIN, WorldPop, ORNL and
others) disputes its design: the models cannot place people in villages a reservoir later
drowned, and the "missing" people are mostly in nearby cells, within about 5 km. They
asked for a retraction; a second reply (Koebe et al., 2026) calls its claims overly bold.
As of 2026-12-14 the article has no correction or retraction. Read it as evidence that
small rural areas carry large placement errors, not that rural people are missing at the
scale of districts.

## Sources

- HDX, Meta's country datasets and their caveats, e.g.
  [Togo](https://data.humdata.org/dataset/highresolutionpopulationdensitymaps-tgo),
  [India](https://data.humdata.org/dataset/india-high-resolution-population-density-maps)
  (metadata read through the HDX API on 2026-10-19).
- Meta, [High Resolution Population Density Maps](https://ai.meta.com/ai-for-good/datasets/high-resolution-population-density-maps/),
  its [methodology page](https://ai.meta.com/ai-for-good/docs/methodology-high-resolution-population-density-maps/)
  and its [census information](https://ai.meta.com/ai-for-good/docs/census-information-for-high-resolution-population-density-maps/)
  (GPWv4 Revision 10's country summary, November 2017).
- Tiecke et al., [Mapping the world population one building at a time](https://arxiv.org/abs/1712.05839), 2017.
- Yetman and Gill, [Detailed settlement and population mapping: the High Resolution Settlement Layer](https://ui.adsabs.harvard.edu/abs/2018AGUFMIN44A..09Y/abstract), AGU 2018.
- WorldPop, [Global2 release statement R2025A v1](https://data.worldpop.org/repo/prj/Global_2015_2030/R2025A/doc/Global2_Release_Statement_R2025A_v1.pdf), September 2025,
  and [the Global2 announcement](https://www.worldpop.org/blog/worldpop-global2-global-high-resolution-population-estimates-for-2015-2030/).
- WorldPop's per-country inputs: the [census workbook](https://data.worldpop.org/repo/prj/Global_2015_2030/R2025A/doc/census/global2_census_data_sources_R2025A_v1.xlsx)
  and [Table 1](https://data.worldpop.org/repo/prj/Global_2015_2030/R2025A/population_estimates_table_1/v1/List_of_countries_and_territories_and_types_of_data_used_Global2.csv)
  (May 2026; read 2026-12-14).
- Tatem et al., [Global high-resolution gridded population estimate datasets 2015–2030](https://doi.org/10.12688/verixiv.3477.1),
  VeriXiv, July 2026 (preprint under review), and Cihan et al., [Global subnational population estimates disaggregated by age and sex for 2010–2030](https://doi.org/10.12688/verixiv.3308.1),
  VeriXiv, June 2026 (preprint under review; the source of the 103 and 139).
- WorldPop, [API v3](https://api.worldpop.org/v3/catalog) (read 2026-12-14).
- Láng-Ritter et al., [Global gridded population datasets systematically underrepresent rural population](https://www.nature.com/articles/s41467-025-56906-7), Nature Communications, 2025;
  the reply by Uhl et al., [SocArXiv](https://doi.org/10.31235/osf.io/rhq97_v1);
  Koebe et al., [Reply to: Global gridded population datasets systematically underrepresent rural population](https://arxiv.org/abs/2602.09248), arXiv, 2026.
- JRC, [GHS-POP R2023A](https://data.jrc.ec.europa.eu/dataset/2ff68a52-5b5b-4a22-8f40-c41da8332cfe).
- ORNL, [LandScan public release](https://www.ornl.gov/news/public-release-ornl-global-population-distribution-data-aids-humanitarian-support).
- GRID3, [high-resolution population estimates](https://grid3.org/solution/high-resolution-population-estimates).
- Kontur, [Kontur Population on HDX](https://data.humdata.org/dataset/kontur-population-dataset).
