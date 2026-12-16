# Meta or WorldPop? How Tally chose one population source

*A report on the data analysis behind Tally v80 and v81, 15 December 2026.*
*Written by Claude (Anthropic's AI model), who did the work at the direction of Woody
McLendon, Tally's maintainer.*

## Summary

Tally counts the people inside any shape drawn on a map. Until this month its numbers came
from two population maps: Meta's for 195 countries and WorldPop's for the 38 places Meta
leaves out. People asked a fair question: are the numbers accurate, and do two sources give
different answers? Woody asked me to find out, and to change Tally if the answer called
for it.

Over two days I compared the two maps in every country Meta covers, measured both against
official census counts, counted 18,965 real language and people-group areas through
Tally's own counter, and checked a rebuilt site end to end. What I found:

- **WorldPop was closer to the census** in most places it could be tested: 24 of 28
  European countries at 1 km, the Netherlands at 100 m, and Burkina Faso's villages. Meta
  placed people inside US census blocks slightly better.
- **Meta's maps had errors** no difference in method explains: people put in the wrong
  provinces in 13 countries (about 21 million people), Greece 28% short of its census, the
  USA 7% short, and most Alaskan towns empty. Meta stopped updating its maps in 2024.
- **Tally itself was losing 35 million people** at coasts, because the country outlines it
  used to cut each map run inland of the real shore. Central Buenos Aires read zero.
- **Tally also counted the edge of big shapes too roughly.** A national park could read two or
  three times its people, from villages just outside it.
- **WorldPop has its own weak spots,** notably three Pacific islands, where its map falls
  well short of the census, and several cities in Morocco.

On 15 December 2026 Tally moved to **WorldPop for every country except Micronesia,
Palau, and Wallis and Futuna** (which keep Meta's), with **2020** as the data year (v80). Later
the same day v81 stopped trimming WorldPop's maps to outlines at all, and began counting the
edge of a drawn shape exactly, or close to it for the very largest. The world total rose 1.0%,
to 7,849,586,514. Every check of the rebuilt site passed. This report says what I did, what I
found, what changed, and what it means for people who rely on Tally's numbers.

## The question

Tally is free and open source (https://tallymaps.org). Many of its users plan work by
people group, language or district, often where census data is thin. Two questions came
up:

1. **How accurate are the numbers?** Both sources are models: they take a census count
   for a district and spread it over the buildings seen from space. Neither is a count of
   people.
2. **Does mixing two sources matter?** A shape that crossed from a Meta country into a
   WorldPop country was counted from two different methods, census years and resolutions.

## What I did

### 1. Compared the two maps in every country Meta covers (195)

Both maps were run through Tally's own build code onto its own hexagon grid, cut to the
same outlines, so the comparison is like for like. For each country I compared:

- national totals, against the UN's World Population Prospects 2024;
- where people are, at every hexagon size Tally uses (0.1 km² to 1,770 km²) and over
  provinces and districts (geoBoundaries ADM1 and ADM2), as the share of people the two
  maps place differently;
- the questions people actually ask: circles of 1, 5, 10 and 25 km around towns, and
  random 10 km circles where people live;
- the people each map has where the other has none, and how each spreads people between
  cities and countryside.

I also read both sources' published inputs country by country: which census each used,
from what year, and at what level of detail.

### 2. Checked both against official census counts

A census can only test a model where it is more detailed than what the model was given.
I used:

| Census | Where | Detail |
| --- | --- | --- |
| Eurostat Census 2021 grid | 28 European countries | 1 km squares |
| Statistics Netherlands (CBS), 1 January 2020 | The Netherlands | 100 m squares |
| INSD Burkina Faso, 5th general census (2019) | Burkina Faso | 5,072 villages matched by name |
| US Census Bureau 2020 | Mississippi, New Mexico, Michigan | 474,000 census blocks |

To confirm each suspected error I used published census figures for provinces and cities
(through citypopulation.de and Wikipedia), and for the islands their latest censuses:
Kiribati 2020, Solomon Islands 2019, Marshall Islands 2021.

### 3. Counted real language and people-group areas through Tally

I counted 18,965 real areas the way the app counts a file (the Files tab), at Normal and
Fine detail, first from the maps as they were and then from WorldPop alone:

- **12,396 people-group areas from IMB's people-group dataset** (peoplegroups.org,
  downloaded 14 December 2026). Its license is not settled: the item's text says CC BY 4.0,
  but it links the non-commercial CC BY-NC 4.0 license. Until IMB says which applies, this
  report gives no shape or figure for any one IMB area, only totals over the set.
- **6,569 language areas from Glottography's** digitized *Atlas of the World's Languages*
  (Asher and Moseley 2007, CC BY 4.0).

Twelve of the most awkward areas (crossing 180°, thousands of parts, parts drawn inside
others, all of the USA) also went through the app itself in a browser, to confirm the
Python count and the app agree. They did, exactly.

### 4. Measured WorldPop's thin layer over empty land

Viewing the two maps of Benin side by side, Woody noticed that WorldPop shades national
parks Meta leaves blank. I measured it in every country, in 20 national parks, and in 431
random 50 km boxes of countryside.

### 5. Rebuilt Tally from WorldPop and checked the result

Every country was rebuilt and checked: each country's pack against its WorldPop file's
own total; the browser's answer against the Python reference for every country and
continent; no person counted in two countries; cities where they should be; and the app's
own flows (drawing, files, shared links, an open tab across a release).

### 6. Looked for empty cities, and measured the edges of shapes

After v80 I added a check that 1,189 cities and towns have people near them, in proportion to
their size, and compared WorldPop's files with Tally's data around 6,900 cities. I also counted
the same 18,965 areas and 20 national parks at the finest detail, to see how far Tally's usual
way of counting a shape's edge was from it.

## What I found

### WorldPop is closer to the census in most tests

**Europe (28 countries, Census 2021, 1 km grid).** Share of people placed in the wrong
square, median over countries:

| | Meta | WorldPop |
| --- | ---: | ---: |
| 1 km squares | 27.3% | 19.2% |
| 10 km squares | 7.1% | 3.7% |
| Error of a 10 km circle where people live | 5.1% | 1.6% |

WorldPop was closer at 1 km in 24 of 28 countries (not Ireland, Italy, Portugal,
Liechtenstein, where Meta's census inputs were very detailed). Its lead held in the 14
countries where WorldPop had not seen the 2021 census, so it does not come from having
been fitted to it.

**The Netherlands (100 m grid).** WorldPop closer at every hexagon size. Even here, with
excellent building data, both misplace about a third of people at Tally's finest hexagon
(0.1 km²): the finest hexagons show where buildings are, not counts to trust alone.

**Burkina Faso (2019 census, by village).** WorldPop closer at every level, from communes
(6.2% of people misplaced against Meta's 11.0%) to villages (23.6% against 29.3%). Neither
map misses villages: Meta left 30 of 5,072 empty, WorldPop 1. This was the one rural
census I could test, and it gives no support to the idea that Meta finds rural homes
WorldPop misses.

**The USA (2020 census blocks, three states).** Meta places people into blocks slightly
better in all three. WorldPop is far closer from tracts up, but its input there is this
same census, so the USA is no independent test of it.

### Meta's maps had serious errors in some countries

- **People in the wrong provinces in 13 countries,** about 21 million people. Estonia's map
  put 91% of the country in Harju county (census: 46%) and 1% in Tartu (census: 12%). A 10
  km circle around Toamasina, Madagascar read 36,000 people; its 2018 census counted
  326,000 in the city. Angola, Cambodia, the Republic of the Congo, Oman, Guinea-Bissau,
  Gabon, Eswatini, Comoros (two islands swapped), Lesotho, Bhutan and Equatorial Guinea
  showed the same pattern. It looks like census counts attached to the wrong units when
  the maps were made.
- **Greece** 7.71 million against a census of 10.44 million.
- **The USA** 308 million against the 2020 census's 331 million; California 35.1 million
  against 39.5 million.
- **Alaska:** 522,287 people against the census's 733,391, with no one around Fairbanks,
  Bethel or Kodiak.
- **Oman:** about 128,000 people in one patch of the Dhofar desert, likely an artifact.

Meta's maps are no longer updated, so none of this would be fixed at the source.

### Tally's own outlines were cutting off 35 million people

This one was Tally's mistake, not either source's. Tally cut each map to the country's
outline, and the outlines it used (geoBoundaries) are simplified and often run inland of
the real coast. Measured against WorldPop's files, which hold only their own country, the
cut dropped **35.4 million people** over 195 countries: 21.7 million in India, 3.6
million in Argentina, 2.6 million in Bangladesh. A 5 km circle around the Obelisco in
central Buenos Aires read **zero**; WorldPop's map holds 1.06 million there. Much of
Mumbai, Kochi, Cartagena, central Stockholm, Busan and Abidjan's lagoon shore were
undercounted, and whole islands of the Solomons and the Bahamas were missing.

v80 widened each outline by 0.1° (about 10 km) before cutting, which brought back nearly all of
them. The check for empty cities then showed it was not enough: 915,299 people in 72 countries
were still cut off. Ushuaia, in Argentina, read 12,958 people within 20 km where WorldPop's map
holds 80,210 (its 2022 census: 79,409); San Andrés, in Colombia, read zero, where the map holds
49,883. So v81 does not cut WorldPop's maps at all. Each already stops at its country's border,
and I checked that no square with people is in two of them, so each is now counted whole. The one
exception is the Palestinian Territories' map, divided with Israel's as before.

| Country | Before v80 | Now (v81) | Latest census |
| --- | ---: | ---: | --- |
| Kiribati | 93,423 | 117,068 | 119,940 (2020) |
| Solomon Islands | 389,420 | 735,473 | 721,956 (2019) |
| Marshall Islands | 48,046 | 43,361 | 42,418 (2021) |

### The edge of a big shape was counted too roughly

This one was Tally's too. A big shape was counted in big hexagons, each fully in or fully out by
its center, so it took in villages outside and left out some inside. Against a count at the
finest detail, over the 18,375 real areas with 100 people or more:

| | Off by more than 5% | Off by more than 20% |
| --- | ---: | ---: |
| Normal detail, before | 6.9% of areas | 0.9% |
| Fine detail, before | 1.3% | 0.1% |
| Now, at either | 0.1% | 0.0% |

Very large areas more often came out low (a median 1.5% low over 144,000 km²), and parks came
out high: Comoé in Côte d'Ivoire read 15,152 people and now reads 5,418; Kruger in South Africa
30,395, now 14,595. Tally now splits the hexagons on the edge into smaller and smaller ones. For
shapes up to about 144,000 km² the count equals the one at the finest detail; for larger ones it
is close to it.

### WorldPop has weak spots too

- **Micronesia:** WorldPop's map holds 33% fewer people than the UN total it is meant to
  match, with outer Chuuk empty.
- **Wallis and Futuna:** 8,317 people against the UN's 11,616.
- **Palau:** over half its people placed in Ngiwal, a state of a few hundred; Koror, home
  to about 11,000, reads 286.
- **Morocco:** 8 of the 24 cities checked read too low, some by far, because the map spreads their people
  over the province. Safi has 59,569 people within 10 km; its 2014 census counted 308,508. El
  Jadida and Khouribga are the same. Meta has no map of Morocco, so there is nothing better to
  switch to.
- **Three of India's Lakshadweep islands** (Kavaratti, Agatti and Minicoy) are empty in
  WorldPop's map. Kavaratti had 11,210 people in 2011.
- **Uzbekistan,** probably: two provinces at twice their official share (not verified).
- **Coarse inputs:** WorldPop often spreads census counts from larger units than Meta did.
  In India it starts from 35 state totals where Meta had 5,967 sub-districts. For a
  district-sized shape, the census input decides how far off an answer can be.
- **An alpha release:** WorldPop Global2 (R2025A) is labeled alpha and "may change". No
  revision has come yet.

### The two sources agree on big areas and differ on small ones

With national totals equalized, the two maps placed about 27% of people in different 0.1
km² hexagons, 17% at 5 km², 7.5% at 250 km² and under 3% at the level of provinces. For
the real areas, moving from Meta to WorldPop changed a typical count (measured before the
edge of a shape was counted more finely) by:

| Area size | Typical change, either way |
| --- | ---: |
| under 100 km² | 27% |
| 100 to 1,000 km² | 17% |
| 1,000 to 10,000 km² | 11% |
| 10,000 to 100,000 km² | 7% |
| over 100,000 km² | 3% |

For the **IMB people-group areas** alone, the median count did not move (0.0%), the
typical change either way was 11%, 47% of areas changed by less than 10% and 72% by less
than 25%. For areas over 10,000 km² the typical change was 6%.

### Counting held up under real data

All 18,965 areas were counted with none refused and no errors, including 875 with invalid
shapes (parts drawn inside other parts), which the app counts the same as their repaired
form. The most hexagons any area needed was 27,991, well under Tally's limit of 40,000.
Most areas take a few hundredths of a second; the most detailed (478,885 corners) 18
seconds.

The work also found one bug, in Tally's Python reference for the counter, not the app:
where a shape's parts overlapped, it counted the shared hexagons twice. The app was right.
It is fixed and tested.

### Mixing sources did not create errors at the seams

1,241 areas straddled a Meta country and a WorldPop country. I found no one lost or
counted twice where they met. The case for one source is consistency: one method, one
year and one set of UN totals everywhere, so a shape's count does not depend on which side
of a border it falls.

### WorldPop's thin layer over empty land is light in people

WorldPop spreads a few people thinly around settlements and into some empty land: parks,
desert, forest. On the map it covers far more land (someone on a median 85% of a country,
against 77% for Meta; in Madagascar 84% against 15%), but few people: under 5 people per
km², WorldPop holds 0.47% of all people and Meta 0.40%. In 17 of 20 national parks
WorldPop counts more, and in the worst (Pendjari, Benin) a 10 km circle Meta leaves empty
reads about 130 people. Over 431 random 50 km boxes of countryside, the layer is a median
1.6% of WorldPop's answer. Tally's About page now says so.

## What changed in Tally v80 and v81

- **WorldPop Global2 (R2025A, constrained, 100 m, year 2020) for 230 countries and
  territories;** Meta's 30 m maps for Micronesia, Palau, and Wallis and Futuna. None of
  the three has a land border, so no shape mixes the two.
- **Every WorldPop map counted whole** (v81; v80 cut them to outlines widened 0.1°). Coasts and
  islands are no longer cut off. The world total is 7,849,586,514.
- **The edge of a drawn shape counted at fine detail** (v81). Normal and Fine now give the same
  total; Fine only draws smaller hexagons. The first count of a mid-size shape (about 20,000 to
  144,000 km²) downloads more than before, typically about 6 MB.
- **No one is counted in two countries.** Every WorldPop map stops at the border, so
  where two countries' outlines overlap there is no one to split. Checked square by square
  over all the maps.
- **A country's area is its whole outline;** India's grew 4% (its outline includes the
  Kashmir it claims).
- **About explains the sources** in all five of Tally's languages, says that a count saved
  before December 2026 may differ, and describes the thin layer.

The rebuilt site passed every check:
- Tally's data holds everyone in WorldPop's files (7,849,441,630 people; v80 held 99.988%);
- the browser gives the same total as the Python reference for all 233 countries and 6
  continents;
- no country's cities stand out as misplaced, and no city is empty without a known reason;
- drawing, files, shared links and an open tab across the release all work.

## What it means going forward

**For people using Tally's numbers:**
- **Expect changed numbers.** A shape counted before v81 may now read differently: by a
  few percent for large areas, by a quarter or more for small, sparse ones, and by more for
  some parks, coasts and islands. Count it again.
- **Treat small areas with care.** Below about 100 km², the two best open maps disagree by
  a quarter or more, and against the census both misplace about a third of people at
  Tally's finest hexagons. A count for a village or a neighborhood is an estimate of
  where buildings are, not a head count.
- **Larger areas are steadier.** At district size and up, the sources agree within a few
  percent, and WorldPop agreed with the census best.
- **Sparse areas carry a thin layer.** In parks, desert and forest, a count of a few
  hundred may be mostly modeled spread, not homes.
- **Normal or Fine, the total is the same.** Pick Fine for a more detailed map, not a better
  number.
- **Check Moroccan cities against the census.** WorldPop's map puts too few people in several.

**For Tally:**
- **One source to keep current.** WorldPop publishes every year to 2030. Tally stays on
  2020, close to most countries' census inputs, until a later year can be added in a way
  that lets people see what changed.
- **Watch the alpha release.** If WorldPop revises its maps, Tally will rebuild and check
  again.
- **Open items:** territories with no data yet (Martinique, Gibraltar, the Caribbean
  Netherlands, Saint Helena, Svalbard, Tokelau), which WorldPop lists and Tally will add;
  WorldPop's weak spots (Morocco's cities, Uzbekistan, India's districts, the Niger Delta);
  and saying how far a small count can be trusted.

## Limits of this analysis

- Census tests cover Europe, the Netherlands, Burkina Faso and three US states. Nothing
  tests Asia or Latin America at fine scale, and most of Africa has no recent census to
  test against.
- Census figures used to confirm errors came from secondary sources, not the statistics
  offices directly. A country not flagged could still hold an error.
- WorldPop's lead was measured where censuses are good. Where they are old or coarse, both
  maps rest on the same weak foundation.
- The research code and data are not in Tally's repository. The method and every figure
  are recorded in `docs/VERIFICATION.md` and `docs/DATA_SOURCES.md`.

## Sources

- WorldPop Global2, R2025A v1, constrained 100 m (University of Southampton), CC BY 4.0.
- Meta Data for Good and CIESIN (Columbia University), High Resolution Population Density
  Maps, via the Humanitarian Data Exchange, CC BY 4.0.
- geoBoundaries (Runfola et al. 2020), CC BY 4.0, with each outline's own source license;
  Natural Earth (public domain).
- UN World Population Prospects 2024.
- Eurostat, Census 2021 population grid; Statistics Netherlands (CBS), 100 m grid 2020;
  INSD Burkina Faso, *Fichier des localités du 5e RGPH* (2022), with village points from
  the BNDT via OCHA; US Census Bureau, 2020 Census blocks.
- IMB people-group areas (peoplegroups.org); Glottography, *Atlas of the World's
  Languages* (Asher and Moseley 2007), CC BY 4.0.
