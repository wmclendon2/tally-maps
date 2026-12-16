# Notices and attribution

The **code** in this repository is released under the MIT License (see `LICENSE`).
That license covers the code only.

The MIT License does **not** cover the data the code downloads, processes or serves.
That includes population rasters, boundaries, basemap tiles, and the derived H3 cells
and country packs. Each dataset keeps its own license, and most of them require
attribution. If you run your own copy of Tally or redistribute its data packs, you must
credit the sources below.

## Data

| Source | Used for | License | Credit line |
| --- | --- | --- | --- |
| [WorldPop](https://www.worldpop.org) | Population, 100 m, 2020 (all but three countries) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | WorldPop (www.worldpop.org), University of Southampton |
| Meta High Resolution Settlement Layer (HRSL), via the Humanitarian Data Exchange | Population, 30 m (Micronesia, Palau, Wallis and Futuna) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Data for Good at Meta and CIESIN, Columbia University — High Resolution Population Density Maps |
| [geoBoundaries](https://www.geoboundaries.org) | Country outlines for clipping and display; its CGAZ global ADM0 set, read to split an overlap where a Meta country's file could hold a neighbor's people (none today) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), with each outline's source under its own license (below) | Runfola et al. (2020), geoBoundaries, PLoS ONE 15(4): e0231866 |
| [Natural Earth](https://www.naturalearthdata.com) | City points, continents, the no-data mask, outlines for ten territories (ESH, GRL, HKG, JEY, MAC, MAF, PCN, SPM, SXM, VIR), the coverage map | Public domain | Made with Natural Earth |
| [OpenStreetMap](https://www.openstreetmap.org/copyright), served by [OpenFreeMap](https://openfreemap.org) | Basemap | [ODbL 1.0](https://opendatacommons.org/licenses/odbl/) | © OpenStreetMap contributors, OpenFreeMap |
| [Glottography: Atlas of the World's Languages](https://github.com/Glottography/asher2007world), v2.0 | Eight speaker areas, outlines unchanged, used only as test shapes (`reference/parity_shapes.geojson`); not part of the app or its data | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Asher, R. E. & Christopher J. Moseley (eds.) 2007, *Atlas of the World's Languages*, 2nd edn, Routledge; digitized by Glottography (asher2007world v2.0) |

**geoBoundaries' sources.** geoBoundaries publishes its outlines under CC BY 4.0, and
lists for each country the source it drew the outline from and that source's license
(`boundarySource` and `boundaryLicense` in its API, e.g.
`https://www.geoboundaries.org/api/current/gbOpen/IRN/ADM0/`). For the countries Tally
builds, as of 2026-10-23 (233 outlines): Open Data Commons ODbL 1.0 for 85 (mostly
OpenStreetMap: © OpenStreetMap contributors; Åland's is Finland's ADM1 unit), CC BY 4.0 for
56, public domain for 36, CC BY 3.0 IGO for 13, CC BY-SA for 10 (2.0 or 3.0), CC0 for 7, CC
BY 2.5 for 6, CC BY 3.0 for 4, and the rest under national or other licenses: the Open Government Licence v3.0 (two),
swisstopo's license, Germany's DL-DE BY 2.0, "Other - Humanitarian" (Poland) and the
Pixabay license (Taiwan). The ten places outlined from Natural Earth (ESH, GRL, HKG, JEY,
MAC, MAF, PCN, SPM, SXM, VIR; and Norfolk Island, inside Australia's pack) are public
domain. Share-alike licenses (ODbL, CC BY-SA) carry their own
conditions for derived data.

**Derived data:**
- The country packs and H3 cells are adaptations of the population data. They are
  shared under CC BY 4.0 and carry the same attribution.
- Tally changes the source data in three ways: it bins the rasters into H3 hexagons, sums
  them, and rounds them to whole people. WorldPop's files, already cut at each country's
  border, are counted whole; Meta's are clipped to the country's outline grown 0.1° at the
  coast, and the Palestinian Territories' file is divided with Israel's pack (East Jerusalem).
- The figures are modeled estimates, not census counts.

## Software used by the web app

These libraries and fonts are vendored into the browser app (`web/vendor/`, each with its
license file):

| Library | License |
| --- | --- |
| [MapLibre GL JS](https://github.com/maplibre/maplibre-gl-js) | BSD-3-Clause |
| [h3-js](https://github.com/uber/h3-js) | Apache-2.0 |
| [Terra Draw](https://github.com/JamesLMilner/terra-draw) and its MapLibre adapter | MIT |
| [togeojson](https://github.com/placemark/togeojson) (reads KML) | BSD-2-Clause |
| [shpjs](https://github.com/calvinmetcalf/shapefile-js) (reads Shapefiles; bundles proj4js, MIT) | MIT |
| [Barlow and Barlow Semi Condensed](https://github.com/jpt/barlow) fonts, packaged by [Fontsource](https://fontsource.org) | SIL Open Font License 1.1 |

The build and ingest tools use further open-source Python packages, listed in
`pyproject.toml` / `uv.lock`, each under its own license. They are not redistributed.

## No warranty

Population figures are estimates derived from third-party models and can be wrong,
especially near coasts, borders and in areas of recent change. Tally is provided as is,
without warranty of any kind. Do not rely on it alone for safety-critical or legal
decisions.

## Name

"Tally" is the name of this personal, non-commercial project. It is not affiliated with
Tally Solutions (TallyPrime), Tally (tally.so), or any other product of the same name.
