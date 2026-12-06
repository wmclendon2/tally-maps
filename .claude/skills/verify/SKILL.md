---
name: verify
description: Before committing a change to Tally, start the app as it is now, click through one real user flow (open, draw a shape, read the count and heatmap, Fine, save CSV, copy the link, open it in a new tab) and report which steps broke, alongside make check. Use before every commit, after any change to web/, or when asked to verify, smoke-test or "check it still works".
---

# Verify Tally before a commit

Two things, in this order. Both run inside the sandbox: the browser check serves the app on
a local port inside its own process.

## 1. `make check` (lint and tests)

```bash
UV_CACHE_DIR=.uv-cache make check
```

CI runs the same steps, `ruff format --check` included. If it fails, fix that first: a
broken test is a broken commit, whatever the browser says.

## 2. The user flow

```bash
UV_CACHE_DIR=.uv-cache make flow-check
```

(`scripts/browser_flow.py`. It needs the browser group and Chromium once, `make
browser-setup`, and Cameroon's pack in `data/packs/`; if that is missing it says so: `make
packs COUNTRIES=CMR`.)

It builds the app as it is now (`web/` plus Cameroon) into a fresh temporary folder, so it
never tests an old `dist/`. Then it does what a person does, and each count is checked
against `ingest/resolve.py` over the same packs:

| Step | Broken when |
| --- | --- |
| open Tally | the page errors, the country list never fills, the map never loads |
| draw a shape | Draw or Finish does nothing, no count comes, an error shows |
| read the count | it is 0, the panel disagrees with the answer, "(est.)" is missing, no hexagons, or it differs from the Python resolver |
| switch to Fine | Fine is disabled, no finer count comes, it differs from the resolver, or no more hexagons than Normal |
| save as CSV | no download, or its `population_estimate` differs from the panel |
| copy the link | Copy link is missing, or the link is not a `#shape=...&detail=fine` link |
| open the link in a new tab | another count, an error, or the link left in the address bar |

A step that needs one that broke is skipped, not run. Any page error during a step breaks it.
It takes about 20 seconds when all is well.

## Reporting

Report to the user as a short list: each step passed, broken (with the reason it printed) or
skipped. For a broken step:

1. Look at its screenshot with Read: the path is printed after the reason. It shows what a
   person would have seen.
2. Find the cause in the change being committed (`git diff`), and say whether the change
   caused it.
3. Don't commit with a broken step unless the user says to, knowing what broke.

"plain map: the basemap's host was not reached" after **open Tally** is a note, not a
breakage: with no network the app starts on its plain map, as it should.

## What it does not cover

One flow, so a pass says the main path works, not that everything does. When the change
touches one of these, run its own check as well (each needs a built `dist/` with the
countries named; see CLAUDE.md, "Commands"):

| Changed | Also run |
| --- | --- |
| `static.js` or `ingest/resolve.py` (resolution, counting) | `make parity` |
| the Files tab, `files.js`, saved files | `make files-check` (CMR and FJI) |
| shared links | `make links-check` (CMR; all of Africa for continents) |
| countries, overviews, the catalog | `make countries-check` |
| `sw.js`, versions, the "new version" notice | `make update-check` |
| a language file or `i18n.js` | `make check` covers it (`tests/test_i18n.py`) |

A versioned asset or language file changed? The shell version must be bumped in both
`index.html` and `sw.js` (`tests/test_web_shell.py` fails if not).
