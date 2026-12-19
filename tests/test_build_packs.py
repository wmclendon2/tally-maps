# Copyright (c) 2026 Woody McLendon
# SPDX-License-Identifier: MIT
"""Per-country offline packs: layout, split, catalog entry, footprint. Synthetic cells only."""

import gzip
import hashlib
import json
import random
import struct
import sys
from pathlib import Path

import h3
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from build_packs import (
    ALIGN,
    COUNTRY_OVERVIEW_FINEST,
    COUNTRY_OVERVIEW_MIN_BYTES,
    FORMAT,
    MAGIC,
    OVERVIEW_LEVELS,
    build_country,
    build_country_overview,
    build_edge_overview,
    build_overview,
    coarse_parent,
    country_overview_finest,
    data_version,
    decode,
    encode,
    merge,
    pack_bytes,
    parent_at,
    prune,
    split,
    tidy,
    unpack,
    whole_people,
    write_catalog,
    write_country_overviews,
)

from ingest.pyramid import rollup
from ingest.resolve import EDGE_COARSE


def pyramid(points, base=9):
    cells = np.array([h3.str_to_int(h3.latlng_to_cell(la, ln, base)) for la, ln, _ in points])
    pops = np.array([p for *_, p in points], dtype=np.float64)
    order = np.argsort(cells)
    cells, pops = cells[order].astype(np.uint64), pops[order]
    levels = rollup(cells, pops, base, 3)
    levels[base] = (cells, pops)
    return merge([levels])


FEATURES = [
    {
        "type": "Feature",
        "properties": {},
        "geometry": {"type": "Polygon", "coordinates": [[[8, 2], [16, 2], [16, 13], [8, 2]]]},
    }
]
CMR = [(3.87, 11.52, 1000.5), (4.05, 9.7, 800.0), (10.6, 14.3, 25.0)]
# Spread over Brazil so the cells fall under many different res-3 ancestors.
rng = random.Random(7)
BRA = [(rng.uniform(-30, 0), rng.uniform(-60, -38), rng.uniform(1, 500)) for _ in range(400)]


def build(points=CMR, max_part_mb=16.0):
    return build_country("CMR", "meta_hrsl", pyramid(points), FEATURES, "2020", max_part_mb)


def read(packed):
    raw = gzip.decompress(packed)
    header, start = unpack(raw)
    return header, decode(raw[start:], header["sections"])


@pytest.mark.parametrize("header_len", range(17))
def test_body_is_aligned_whatever_the_header_length(header_len):
    """The browser views the body as Uint32Array/Float32Array, which throw on odd offsets."""
    header = {"x": "a" * header_len}
    raw = pack_bytes(header, b"\x01\x02\x03\x04")
    back, start = unpack(raw)
    assert back == header
    assert start % ALIGN == 0
    assert raw[start:] == b"\x01\x02\x03\x04"


def test_unpack_refuses_foreign_files_and_unknown_majors():
    with pytest.raises(ValueError, match="not a Tally pack"):
        unpack(b"\x1f\x8b" + b"\0" * 20)
    raw = struct.pack("<4sHHI", MAGIC, FORMAT[0] + 1, 0, 2) + b"{}"
    with pytest.raises(ValueError, match="format"):
        unpack(raw)


def test_coarse_parent_matches_h3():
    cells = [h3.latlng_to_cell(la, ln, r) for la, ln, _ in BRA[:50] for r in (3, 5, 8, 9)]
    got = coarse_parent(np.array([h3.str_to_int(c) for c in cells], np.uint64))
    assert [h3.int_to_str(int(g)) for g in got] == [h3.cell_to_parent(c, 3) for c in cells]


def test_parent_at_matches_h3():
    cells = [h3.latlng_to_cell(la, ln, 9) for la, ln, _ in BRA[:50]]
    ints = np.array([h3.str_to_int(c) for c in cells], np.uint64)
    for res in range(3, 10):
        got = [h3.int_to_str(int(g)) for g in parent_at(ints, res)]
        assert got == [h3.cell_to_parent(c, res) for c in cells]


# A thinly spread place: 40 people over 400 cells, most holding a fraction of one.
SPARSE = [
    (rng.uniform(55, 60), rng.uniform(-110, -100), rng.uniform(0.001, 0.2)) for _ in range(400)
]


@pytest.mark.parametrize("points", [CMR, BRA, SPARSE], ids=["CMR", "BRA", "sparse"])
def test_whole_people_keeps_the_pyramid_and_stays_close(points):
    real = tidy(pyramid(points))
    whole = whole_people(real)
    total = round(sum(p for *_, p in points))
    for res, (cells, pops) in whole.items():
        assert np.array_equal(cells, real[res][0])
        assert np.all(pops == np.round(pops)) and np.all(pops >= 0), f"res {res}: not whole"
        assert pops.sum() == total, f"res {res}"
        assert np.abs(pops - real[res][1]).max() < 2, f"res {res}: moved too far"
        if res > 3:  # the children of every cell hold exactly its people
            parents, seats = whole[res - 1]
            g = np.searchsorted(parents, parent_at(cells, res - 1))
            assert np.array_equal(np.bincount(g, weights=pops, minlength=parents.size), seats)


def test_whole_people_puts_a_thin_spread_in_one_cell_and_is_repeatable():
    """Seven children of 0.1 each: their parent rounds to 1 person, and it goes to the
    child with the most (or, on a tie, the lowest index), not 0.1 to each."""
    parent = h3.latlng_to_cell(60.0, -105.0, 8)
    kids = sorted(h3.str_to_int(c) for c in h3.cell_to_children(parent, 9))
    for heaviest in (None, 4):
        pops = np.full(7, 0.1)
        if heaviest is not None:
            pops[heaviest] = 0.15
        cells = np.array(kids, np.uint64)
        levels = rollup(cells, pops, 9, 3)
        levels[9] = (cells, pops)
        whole = whole_people(tidy(merge([levels])))
        got = whole[9][1]
        assert got.sum() == 1 and np.count_nonzero(got) == 1
        assert got[heaviest if heaviest is not None else 0] == 1
        assert np.array_equal(whole_people(tidy(merge([levels])))[9][1], got)


def test_a_thin_spread_shows_no_fractions_in_the_pack():
    files, entry = build(SPARSE)
    _, back = read(files[0])
    for res, (_cells, pops) in back.items():
        assert np.all(pops >= 1), f"res {res}: a cell with less than one person"
        assert np.all(pops == np.round(pops)), f"res {res}: a fraction of a person"
    assert entry["total"] == round(sum(p for *_, p in SPARSE))


def test_small_country_is_one_part_that_round_trips():
    files, entry = build()
    assert len(files) == len(entry["parts"]) == 1
    header, back = read(files[0])
    assert header["iso3"] == "CMR" and header["data_version"] == "2020"
    assert (header["part"], header["parts"]) == (0, 1)
    assert header["total"] == entry["total"] == round(1825.5)
    assert sorted(back) == list(range(3, 10))
    for cells, pops in back.values():
        assert np.all(cells[:-1] < cells[1:]), "sections must stay sorted for binary search"
        assert pops.astype(np.float64).sum() == round(1825.5)  # whole people, every level
    p = entry["parts"][0]
    assert p["sha256"] == hashlib.sha256(files[0]).hexdigest()
    assert p["raw_sha256"] == hashlib.sha256(gzip.decompress(files[0])).hexdigest()
    assert p["url"] == f"CMR.{p['sha256'][:10]}.tlyp.gz"
    assert p["bytes"] == len(files[0]) == entry["bytes"]


def test_split_parts_are_disjoint_and_add_up():
    levels = tidy(pyramid(BRA))
    parts = split(levels, 3000)  # bytes: forces many parts
    assert len(parts) > 3
    for res, (cells, pops) in levels.items():
        joined = np.sort(np.concatenate([p[res][0] for p in parts]))
        assert np.array_equal(joined, cells), f"res {res}: cells lost or duplicated"
        assert sum(p[res][1].sum() for p in parts) == pytest.approx(pops.sum())
    for p in parts:
        totals = {round(float(p[res][1].sum()), 3) for res in p}
        assert len(totals) == 1, "every level of a part must sum to the same part total"


def test_split_respects_the_size_cap_unless_one_root_is_bigger():
    levels = tidy(pyramid(BRA))
    for cap in (2000, 6000, 20000):
        for p in split(levels, cap):
            raw = 12 * sum(c.size for c, _ in p.values())
            roots = p[3][0].size
            assert raw <= cap or roots == 1


def test_each_part_answers_for_its_own_footprint():
    """The client picks a part by a cell's res-3 parent; that part must hold the cell."""
    files, entry = build(BRA, max_part_mb=0.003)
    assert len(entry["parts"]) > 3
    owner = {h: i for i, p in enumerate(entry["parts"]) for h in p["footprint"]}
    assert len(owner) == sum(len(p["footprint"]) for p in entry["parts"]), "footprints overlap"
    for i, packed in enumerate(files):
        header, back = read(packed)
        assert (header["part"], header["parts"]) == (i, len(files))
        for cells, _ in back.values():
            for c in cells[:20]:
                assert owner[h3.cell_to_parent(h3.int_to_str(int(c)), 3)] == i
    assert sum(p["total"] for p in entry["parts"]) == pytest.approx(entry["total"], abs=len(files))


def test_same_cells_give_the_same_file():
    """gzip mtime=0 and a content-hashed name: rebuilding unchanged data changes nothing."""
    assert build()[0] == build()[0]


def test_empty_cells_are_left_out():
    _, entry = build(CMR + [(6.0, 12.0, 0.0)])
    assert entry["parts"][0]["cells"] == build()[1]["parts"][0]["cells"]


def test_catalog_lists_countries_and_prune_keeps_only_listed_packs(tmp_path):
    files, entry = build()
    (tmp_path / entry["parts"][0]["url"]).write_bytes(files[0])
    (tmp_path / "CMR.0000000000.tlyp.gz").write_bytes(b"old")
    cat = write_catalog(tmp_path, {"CMR": entry})
    assert cat["format"] == list(FORMAT)
    listed = json.loads((tmp_path / "catalog.json").read_text())["countries"][0]
    assert listed["iso3"] == "CMR"
    assert listed["continent"] == "Africa"  # the ? panel groups countries by it
    assert prune(tmp_path, {"CMR": entry}) == ["CMR.0000000000.tlyp.gz"]
    assert (tmp_path / entry["parts"][0]["url"]).exists()


def test_data_version_reads_meta_file_names():
    assert data_version([Path("cmr_general_2020_geotiff.zip")]) == "2020"
    tiles = [Path(f"population_bra_{r}_2018-10-01.geotiff.zip") for r in ("northeast", "south")]
    assert data_version(tiles) == "2018-10-01"
    assert data_version([Path("x.zip")]) == "unknown"


def test_data_version_looks_inside_undated_zips(tmp_path):
    import zipfile

    z = tmp_path / "population_mus.geotiff.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("population_mus_2018-10-01.tif", b"")
    assert data_version([z]) == "2018-10-01"


def test_ensure_writes_the_catalog_even_when_a_country_fails(tmp_path, monkeypatch):
    import build_packs

    def fake_levels(iso3, source):
        if iso3 == "CAF":
            raise RuntimeError("no raster")
        return pyramid(CMR), FEATURES, "2020"

    monkeypatch.setattr(build_packs, "country_levels", fake_levels)
    monkeypatch.setattr(build_packs, "job_cost", lambda iso3: 0.0)
    with pytest.raises(RuntimeError, match="CAF"):
        build_packs.ensure(["CMR", "CAF"], tmp_path, workers=1)
    cat = json.loads((tmp_path / "catalog.json").read_text())
    assert [c["iso3"] for c in cat["countries"]] == ["CMR"]
    assert (tmp_path / cat["countries"][0]["parts"][0]["url"]).exists()


def test_data_version_skips_worldpop_release_names():
    assert data_version([Path("jey_pop_2020_CN_100m_R2025A_v1.tif")]) == "2020"


def test_worldpop_countries_come_from_worldpop_and_are_credited():
    from build_packs import attribution, source_for

    for iso3 in ("jey", "CAN", "GRL", "CMR", "USA"):
        assert source_for(iso3) == "worldpop_100m"
    for iso3 in ("FSM", "PLW", "WLF"):  # islands where Meta's maps are kept (F-36)
        assert source_for(iso3) == "meta_hrsl"
    names = [a["name"] for a in attribution({"meta_hrsl", "worldpop_100m"})]
    assert names[:2] == ["Meta Data for Good", "WorldPop"]


def test_a_worldpop_file_is_counted_whole_unless_it_is_shared():
    import build_packs

    from ingest import boundaries as gb
    from ingest import overlaps as ov

    # WorldPop's files are one country each, so no clip (F-48); Meta's cover a bounding box.
    assert ov.counted_whole("IND") and ov.counted_whole("isr") and not ov.counted_whole("FSM")
    assert build_packs.clip_outline("IND") is None
    # So are Norfolk Island, Christmas Island and Cocos, in Australia's pack.
    assert set(build_packs.ADDED_TO["AUS"]) == {"CCK", "CXR", "NFK"}
    assert {ov.added_clip_path("AUS", c) for c in build_packs.ADDED_TO["AUS"]} == {None}
    # Palestine's file is shared: its people inside Israel's outline go to Israel, the rest
    # to its own pack (ingest/overlaps.added_clip_path cuts the one as the other).
    assert gb.CLIP_LEAVES_OUT["PSE"] == "ISR" and "PSE" in build_packs.ADDED_TO["ISR"]
    assert not ov.counted_whole("PSE")


def test_a_country_counted_whole_keeps_people_outside_its_outline(monkeypatch):
    """F-48: an island the outline lacks (India's Sagar Island) was left out of the pack."""
    import build_packs

    from ingest import pipeline

    asked = {}

    def run(code, source, paths, base, *, clip, boundary, console):
        asked[code] = (clip, boundary)
        cells = np.array([h3.str_to_int(h3.latlng_to_cell(21.7, 88.1, 9))], dtype=np.uint64)
        return pipeline.IngestResult(code, source, base, cells, np.array([5.0]), {}, [])

    monkeypatch.setattr(pipeline, "run_country", run)
    monkeypatch.setattr(build_packs, "raster_paths", lambda *_: [Path("x_2020.tif")])
    monkeypatch.setattr(build_packs, "country_outline", lambda iso3: [])
    levels, _, _ = build_packs.country_levels("IND", "worldpop_100m")
    assert asked == {"IND": (False, None)} and levels[9][1].sum() == 5


def test_a_place_added_to_a_country_is_credited_in_its_pack_and_catalog(tmp_path):
    from build_packs import pack_source, source_for

    # Norfolk Island's people go into Australia's pack, not a pack of its own; both are
    # WorldPop's, so the source is named once.
    assert pack_source("AUS") == "worldpop_100m"
    assert pack_source("FSM") == "meta_hrsl" and pack_source("CAN") == "worldpop_100m"
    assert source_for("NFK") == "meta_hrsl"  # never built as a country
    files, entry = build_country("CMR", "meta_hrsl, worldpop_100m", pyramid(CMR), FEATURES, "2020")
    assert read(files[0])[0]["source"] == "meta_hrsl, worldpop_100m"  # app.js sourceKeys
    (tmp_path / entry["parts"][0]["url"]).write_bytes(files[0])
    cat = write_catalog(tmp_path, {"CMR": entry})
    assert set(cat["sources"]) == {"meta_hrsl", "worldpop_100m"}
    assert [a["name"] for a in cat["attribution"]][:2] == ["Meta Data for Good", "WorldPop"]


def test_catalog_backfills_what_the_country_picker_reads(tmp_path):
    files, entry = build()
    (tmp_path / entry["parts"][0]["url"]).write_bytes(files[0])
    counts = entry["cells_by_resolution"]
    old = {k: v for k, v in entry.items() if k not in ("cells_by_resolution", "area_km2")}
    listed = write_catalog(tmp_path, {"CMR": old})["countries"][0]
    assert listed["cells_by_resolution"] == counts  # read back from the pack headers
    assert listed["area_km2"] == 1000.0  # tests/conftest.py
    assert sum(counts.values()) == entry["parts"][0]["cells"]


def _country_pack(root: Path, iso3: str, cells: dict[int, float]) -> dict:
    """A pack on disk at res 3, 4 and 5, its people spread over one child each."""
    levels = {}
    for res in (3, 4, 5):
        at = {
            h3.str_to_int(h3.cell_to_center_child(h3.int_to_str(c), res)): n
            for c, n in cells.items()
        }
        order = sorted(at)
        levels[res] = (np.array(order, dtype=np.uint64), np.array([at[c] for c in order]))
    body, sections = encode(levels)
    raw = pack_bytes({"iso3": iso3, "sections": sections, "total": sum(cells.values())}, body)
    url = f"{iso3}.tlyp.gz"
    (root / url).write_bytes(gzip.compress(raw, 9, mtime=0))
    return {
        "iso3": iso3,
        "source": "meta_hrsl",
        "total": round(sum(cells.values())),
        "area_km2": 100.0,
        "parts": [{"url": url}],
    }


CELLS = [h3.str_to_int(c) for c in sorted(h3.get_res0_cells())[:3]]
CELLS = [h3.str_to_int(min(h3.cell_to_children(h3.int_to_str(c), 3))) for c in CELLS]


def test_overview_merges_a_continent_at_its_coarse_levels(tmp_path):
    shared, a_only, b_only = CELLS
    members = [
        _country_pack(tmp_path, "AAA", {shared: 10.0, a_only: 5.0}),
        _country_pack(tmp_path, "BBB", {shared: 7.0, b_only: 1.0}),
    ]
    packed, entry = build_overview("North America", members, tmp_path)
    raw = gzip.decompress(packed)
    header, start = unpack(raw)
    levels = decode(raw[start:], header["sections"])
    assert sorted(levels) == list(OVERVIEW_LEVELS)  # res 5 stays out, which keeps it small
    assert header["tier"] == "overview"
    pops = dict(zip(levels[3][0].tolist(), levels[3][1].tolist(), strict=True))
    assert pops[shared] == 17.0, "a cell on a border holds both countries' people"
    assert float(levels[4][1].sum()) == 23.0, "every level adds up to the same people"
    assert entry["iso3"] == "continent:North America" and entry["total"] == 23
    assert entry["countries"] == ["AAA", "BBB"] and entry["area_km2"] == 200.0
    assert entry["cells_by_resolution"] == {"3": 3, "4": 3}
    assert entry["parts"][0]["url"].startswith("continent-north-america.")
    assert entry["parts"][0]["sha256"] == hashlib.sha256(packed).hexdigest()
    assert "footprint" not in entry["parts"][0], "a drawn shape must never read an overview"


def test_overview_is_the_same_file_each_build(tmp_path):
    members = [_country_pack(tmp_path, "AAA", {CELLS[0]: 3.0})]
    assert (
        build_overview("Asia", members, tmp_path)[0] == build_overview("Asia", members, tmp_path)[0]
    )


def _big_country(tmp_path):
    """A country in several parts, its files on disk, and every level the parts hold."""
    files, entry = build(BRA, max_part_mb=0.003)
    assert len(files) > 1
    for part, packed in zip(entry["parts"], files, strict=True):
        (tmp_path / part["url"]).write_bytes(packed)
    entry["area_km2"] = 100.0
    return entry, merge(
        [{r: (c, p.astype(np.float64)) for r, (c, p) in read(f)[1].items()} for f in files]
    )


def test_country_overview_holds_what_its_parts_hold(tmp_path):
    entry, levels = _big_country(tmp_path)
    entry["bytes"] = COUNTRY_OVERVIEW_MIN_BYTES
    packed, overview = build_country_overview(entry, tmp_path)
    raw = gzip.decompress(packed)
    header, start = unpack(raw)
    held = decode(raw[start:], header["sections"])
    assert overview["max_resolution"] == max(held)
    assert max(held) == country_overview_finest(entry)
    for res, (cells, pops) in held.items():
        assert np.array_equal(cells, levels[res][0])
        assert np.array_equal(pops, levels[res][1].astype("<f4"))
    assert overview["url"].startswith("CMR.overview.")
    assert "footprint" not in overview, "it is no part: it stands in for parts, whole"
    assert overview["sha256"] == hashlib.sha256(packed).hexdigest()
    assert build_country_overview(entry, tmp_path)[0] == packed, "the same file each build"


def test_the_edge_overview_is_res_7_alone(tmp_path):
    """The edge of a huge shape is read from it (F-52), so it must hold what the parts hold."""
    entry, levels = _big_country(tmp_path)
    assert build_edge_overview(entry, tmp_path) is None, "too small for an overview at all"
    entry["bytes"] = COUNTRY_OVERVIEW_MIN_BYTES
    if country_overview_finest(entry) >= EDGE_COARSE:
        assert build_edge_overview(entry, tmp_path) is None, "its overview has the level"
        # With more cells, Normal stops at res 4 and the overview at res 6.
        entry["cells_by_resolution"] = {
            r: n if int(r) < 5 else 4001 for r, n in entry["cells_by_resolution"].items()
        }
    packed, edge = build_edge_overview(entry, tmp_path)
    raw = gzip.decompress(packed)
    header, start = unpack(raw)
    held = decode(raw[start:], header["sections"])
    assert list(held) == [EDGE_COARSE]
    assert edge["min_resolution"] == edge["max_resolution"] == EDGE_COARSE
    assert np.array_equal(held[EDGE_COARSE][0], levels[EDGE_COARSE][0])
    assert np.array_equal(held[EDGE_COARSE][1], levels[EDGE_COARSE][1].astype("<f4"))
    assert "footprint" not in edge


def _levels_entry(counts, megabytes=5, max_res=9):
    return {
        "bytes": int(megabytes * 1e6),
        "max_resolution": max_res,
        "cells_by_resolution": {str(r): n for r, n in counts.items()},
    }


def test_country_overview_reaches_the_pickers_fine():
    big = {3: 100, 4: 700, 5: 3000, 6: 20000, 7: 90000, 8: 200000, 9: 400000}
    assert country_overview_finest(_levels_entry(big)) == COUNTRY_OVERVIEW_FINEST
    dense = {3: 10, 4: 60, 5: 400, 6: 3000, 7: 20000, 8: 90000, 9: 300000}
    assert country_overview_finest(_levels_entry(dense)) == 7  # Normal 6, Fine 7
    sparse = {3: 3, 4: 8, 5: 20}
    assert country_overview_finest(_levels_entry(sparse, max_res=5)) == 5, "never past the data"


def test_small_countries_have_no_overview(tmp_path):
    entry, _ = _big_country(tmp_path)
    assert entry["bytes"] < COUNTRY_OVERVIEW_MIN_BYTES
    assert country_overview_finest(entry) is None
    assert write_country_overviews(tmp_path, {"CMR": entry}) == []
    assert "overview" not in entry

    entry["bytes"] = COUNTRY_OVERVIEW_MIN_BYTES
    assert write_country_overviews(tmp_path, {"CMR": entry}) == [entry]
    assert (tmp_path / entry["overview"]["url"]).exists()


def lost_pack_catalog(where) -> None:
    (where / "CMR.aaa.tlyp.gz").write_bytes(b"x")
    entries = [
        {"iso3": "CMR", "parts": [{"url": "CMR.aaa.tlyp.gz"}, {"url": "CMR.bbb.tlyp.gz"}]},
    ]
    (where / "catalog.json").write_text(json.dumps({"format": list(FORMAT), "countries": entries}))


def test_a_country_that_lost_a_pack_is_not_dropped_without_a_word(tmp_path):
    import build_packs

    lost_pack_catalog(tmp_path)
    with pytest.raises(RuntimeError, match=r"CMR \(CMR\.bbb\.tlyp\.gz\).*--country CMR"):
        build_packs.ensure(["FJI"], tmp_path, workers=1)
    assert (tmp_path / "CMR.aaa.tlyp.gz").exists(), "and the file it still had stays"


def test_a_lost_pack_is_fine_when_the_run_rebuilds_it_or_drops_it(tmp_path, monkeypatch):
    import build_packs

    monkeypatch.setattr(
        build_packs, "country_levels", lambda iso3, source: (pyramid(CMR), FEATURES, "2020")
    )
    monkeypatch.setattr(build_packs, "job_cost", lambda iso3: 0.0)
    lost_pack_catalog(tmp_path)
    build_packs.refuse_lost_packs(tmp_path, ["CMR"])
    build_packs.ensure(["CMR"], tmp_path, workers=1)
    cat = json.loads((tmp_path / "catalog.json").read_text())
    assert [c["iso3"] for c in cat["countries"]] == ["CMR"]
    lost_pack_catalog(tmp_path)
    build_packs.ensure(["CMR"], tmp_path, workers=1, fresh=True)


@pytest.fixture
def fake_builds(monkeypatch):
    """ensure() with made-up people: CMR and FJI build, a country in the returned set fails."""
    import build_packs

    failing: set[str] = set()

    def levels(iso3, source):
        if iso3 in failing:
            raise RuntimeError("no raster")
        return pyramid(CMR), FEATURES, "2020"

    monkeypatch.setattr(build_packs, "country_levels", levels)
    monkeypatch.setattr(build_packs, "job_cost", lambda iso3: 0.0)
    return failing


def packs_in(where) -> set[str]:
    return {f.name for f in where.glob("*.tlyp.gz")}


def listed(where) -> list[str]:
    return [c["iso3"] for c in json.loads((where / "catalog.json").read_text())["countries"]]


@pytest.mark.parametrize("fresh", [False, True])
def test_a_failed_build_removes_no_pack(tmp_path, fake_builds, fresh):
    import build_packs

    build_packs.ensure(["CMR", "FJI"], tmp_path)
    before = packs_in(tmp_path)
    fake_builds.add("CMR")
    with pytest.raises(RuntimeError, match="CMR; no old pack was removed"):
        build_packs.ensure(["CMR"], tmp_path, rebuild=True, fresh=fresh)
    assert packs_in(tmp_path) == before and listed(tmp_path) == ["CMR", "FJI"]


def test_fresh_keeps_only_what_it_built(tmp_path, fake_builds):
    import build_packs

    build_packs.ensure(["CMR", "FJI"], tmp_path)
    build_packs.ensure(["FJI"], tmp_path, fresh=True)
    assert listed(tmp_path) == ["FJI"]
    assert {n[:3] for n in packs_in(tmp_path)} == {"FJI"}


def test_a_catalog_that_cannot_be_read_says_so(tmp_path, fake_builds):
    import build_packs

    (tmp_path / "catalog.json").write_text('{"format": [1')
    with pytest.raises(RuntimeError, match="cannot be read.*--fresh"):
        build_packs.ensure(["CMR"], tmp_path)
    build_packs.ensure(["CMR"], tmp_path, fresh=True)
    assert listed(tmp_path) == ["CMR"]


def test_a_country_with_no_people_is_not_packed():
    with pytest.raises(RuntimeError, match="no people"):
        build([(3.87, 11.52, 0.0)])


@pytest.mark.parametrize("field, old", [("source", "meta_hrsl"), ("data_version", "2015")])
def test_a_pack_from_another_source_or_year_is_rebuilt(tmp_path, fake_builds, field, old, capsys):
    import build_packs

    entry = build_packs.ensure(["CMR"], tmp_path)["CMR"]
    write_catalog(tmp_path, {"CMR": {**entry, field: old}})
    assert build_packs.ensure(["CMR"], tmp_path)["CMR"][field] == entry[field]
    assert "rebuilding" in capsys.readouterr().out
    build_packs.ensure(["CMR"], tmp_path)
    assert "reusing" in capsys.readouterr().out


def test_a_pack_cut_short_is_not_reused(tmp_path, fake_builds):
    import build_packs

    build_packs.ensure(["CMR"], tmp_path)
    (pack,) = tmp_path.glob("*.tlyp.gz")
    good = pack.read_bytes()
    pack.write_bytes(good[:50])
    with pytest.raises(RuntimeError, match="cut short for CMR"):
        build_packs.ensure(["FJI"], tmp_path)
    build_packs.ensure(["CMR"], tmp_path)
    assert pack.read_bytes() == good


def test_two_builds_cannot_share_a_folder(tmp_path, fake_builds):
    import build_packs

    if build_packs.fcntl is None:
        pytest.skip("no file locks here")
    with (
        build_packs.only_build(tmp_path),
        pytest.raises(RuntimeError, match="another build is using"),
    ):
        build_packs.ensure(["CMR"], tmp_path)
    build_packs.ensure(["CMR"], tmp_path)


def test_a_damaged_zip_is_left_to_its_own_job(tmp_path, monkeypatch):
    import build_packs

    from ingest import config

    monkeypatch.setattr(config, "RAW_DIR", tmp_path)
    (tmp_path / "meta" / "FSM").mkdir(parents=True)
    (tmp_path / "meta" / "FSM" / "fsm_general_2020_geotiff.zip").write_bytes(b"not a zip")
    assert build_packs.job_cost("FSM") == 0.0


def test_only_one_year_of_a_country_is_read(tmp_path, monkeypatch):
    import build_packs

    from ingest import config

    monkeypatch.setattr(config, "RAW_DIR", tmp_path)
    d = tmp_path / "worldpop_100m" / "CMR"
    d.mkdir(parents=True)
    this = d / f"cmr_pop_{config.WORLDPOP_YEAR}_CN_100m_R2025A_v1.tif"
    this.write_bytes(b"")
    (d / "cmr_pop_2025_CN_100m_R2025A_v1.tif").write_bytes(b"")
    assert build_packs.raster_paths("CMR", "worldpop_100m") == [this]
    this.with_name(this.name.replace("R2025A", "R2026A")).write_bytes(b"")
    with pytest.raises(RuntimeError, match="more than one raster"):
        build_packs.raster_paths("CMR", "worldpop_100m")


def test_a_half_downloaded_country_is_downloaded_again(tmp_path, monkeypatch):
    import build_packs

    from ingest import config, hdx

    monkeypatch.setattr(config, "RAW_DIR", tmp_path)
    monkeypatch.setattr(hdx, "RAW_DIR", tmp_path)
    tiles = tuple(hdx.Resource(f"population_fsm_{t}_2018-10-01.zip", t, 1) for t in "ab")
    monkeypatch.setattr(
        hdx, "candidates", lambda: {"FSM": hdx.Candidate("FSM", "x", "x", 2018, tiles)}
    )
    down = {"b"}

    def download(url, dest, progress=None):
        if url in down:
            raise OSError("connection lost")
        dest.write_bytes(b"")
        return dest

    monkeypatch.setattr(hdx, "download", download)
    monkeypatch.setattr(build_packs, "console", build_packs.Console(quiet=True))
    for _ in range(2):  # the second run must not take the one tile for the country
        with pytest.raises(OSError, match="connection lost"):
            build_packs.raster_paths("FSM", "meta_hrsl")
    down.clear()
    assert len(build_packs.raster_paths("FSM", "meta_hrsl")) == 2
    assert not hdx.unfinished("FSM")
