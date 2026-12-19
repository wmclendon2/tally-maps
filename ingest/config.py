# Copyright (c) 2026 Woody McLendon
# SPDX-License-Identifier: MIT
"""Configuration: data sources, base resolutions, paths."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
BOUNDARY_DIR = DATA_DIR / "boundaries"

# Coarsest pyramid level. Res 3 cells are ~12,000 km^2: a few dozen per country.
MIN_RESOLUTION = 3


@dataclass(frozen=True)
class Source:
    """A population raster product and the H3 resolution it is binned at."""

    name: str  # the source key recorded in each pack
    base_resolution: int
    filename_pattern: str  # glob under data/raw, formatted with iso3 (upper) / iso3l (lower)

    def default_paths(self, country: str) -> list[Path]:
        iso3 = country.upper()
        return sorted(RAW_DIR.glob(self.filename_pattern.format(iso3=iso3, iso3l=iso3.lower())))


# The year of WorldPop's files. Meta's rasters are 2018-2020, so the WorldPop countries match
# them rather than show a later year beside them. The product runs 2015-2030; change this and
# rebuild to move: a cached file of another year is not read, and is left where it is.
WORLDPOP_YEAR = "2020"

# Base resolution is per source: res 9 cells (~0.1 km2) hold several source pixels.
SOURCES: dict[str, Source] = {
    "meta_hrsl": Source("meta_hrsl", 9, "meta/{iso3}/*_general_*.zip"),
    # ingest/worldpop_hub.py. Res 9 cells (~0.1 km2) hold ~10 of its 100 m pixels, and
    # match Meta's packs, so a polygon over both is summed at one resolution.
    "worldpop_100m": Source(
        "worldpop_100m", 9, f"worldpop_100m/{{iso3}}/*_pop_{WORLDPOP_YEAR}_*_100m_*.tif"
    ),
}

# Every country is built from WorldPop (Global2 R2025A, constrained, 100 m, 2020) except
# META_COUNTRIES (decided 2026-12-15, F-36). Measured against Meta's maps for all 195
# countries Meta covers, and against census counts where they exist (docs/VERIFICATION.md):
# WorldPop was closer to the census in most places it could be tested, and Meta's files had
# defects WorldPop does not (provinces misplaced in 13 countries, Alaska's towns empty, low
# totals for Greece and the USA). WorldPop's files are cut at LSIB, the US State
# Department's line, so each holds only its own country's people, and no pixel has people in
# two of them: each is counted whole, with no clip (overlaps.counted_whole, F-48), which
# keeps the islands and coastal towns an outline leaves out. Meta's "Jersey" file has no data over Jersey, and Meta has no
# file at all for 37 of these places (China, Russia, Pakistan, Canada, ...).
WORLDPOP_COUNTRIES = frozenset(
    (
        "ABW", "AFG", "AGO", "AIA", "ALA", "ALB", "AND", "ARE", "ARG", "ARM", "ASM",
        "ATG", "AUS", "AUT", "AZE", "BDI", "BEL", "BEN", "BFA", "BGD", "BGR", "BHR",
        "BHS", "BIH", "BLM", "BLR", "BLZ", "BMU", "BOL", "BRA", "BRB", "BRN", "BTN",
        "BWA", "CAF", "CAN", "CHE", "CHL", "CHN", "CIV", "CMR", "COD", "COG", "COK",
        "COL", "COM", "CPV", "CRI", "CUB", "CUW", "CYM", "CYP", "CZE", "DEU", "DJI",
        "DMA", "DNK", "DOM", "DZA", "ECU", "EGY", "ERI", "ESH", "ESP", "EST", "ETH",
        "FIN", "FJI", "FLK", "FRA", "FRO", "GAB", "GBR", "GEO", "GGY", "GHA", "GIN",
        "GLP", "GMB", "GNB", "GNQ", "GRC", "GRD", "GRL", "GTM", "GUF", "GUM", "GUY",
        "HKG", "HND", "HRV", "HTI", "HUN", "IDN", "IMN", "IND", "IRL", "IRN", "IRQ",
        "ISL", "ISR", "ITA", "JAM", "JEY", "JOR", "JPN", "KAZ", "KEN", "KGZ", "KHM",
        "KIR", "KNA", "KOR", "KOS", "KWT", "LAO", "LBN", "LBR", "LBY", "LCA", "LIE",
        "LKA", "LSO", "LTU", "LUX", "LVA", "MAC", "MAF", "MAR", "MCO", "MDA", "MDG",
        "MDV", "MEX", "MHL", "MKD", "MLI", "MLT", "MMR", "MNE", "MNG", "MNP", "MOZ",
        "MRT", "MSR", "MUS", "MWI", "MYS", "MYT", "NAM", "NCL", "NER", "NGA", "NIC",
        "NIU", "NLD", "NOR", "NPL", "NRU", "NZL", "OMN", "PAK", "PAN", "PCN", "PER",
        "PHL", "PNG", "POL", "PRI", "PRK", "PRT", "PRY", "PSE", "PYF", "QAT", "REU",
        "ROU", "RUS", "RWA", "SAU", "SDN", "SEN", "SGP", "SLB", "SLE", "SLV", "SMR",
        "SOM", "SPM", "SRB", "SSD", "STP", "SUR", "SVK", "SVN", "SWE", "SWZ", "SXM",
        "SYC", "SYR", "TCA", "TCD", "TGO", "THA", "TJK", "TKM", "TLS", "TON", "TTO",
        "TUN", "TUR", "TUV", "TWN", "TZA", "UGA", "UKR", "URY", "USA", "UZB", "VCT",
        "VEN", "VGB", "VIR", "VNM", "VUT", "WSM", "YEM", "ZAF", "ZMB", "ZWE",
    )
)  # fmt: skip

# Built from Meta's maps (30 m): islands where WorldPop is measured worse (Micronesia 33%
# under its UN total, Wallis and Futuna 28% under, Palau 62% of its people in one
# state). None has a land border, so no shape mixes the two sources there. Their clips
# are grown like WorldPop's (boundaries.CLIP_GROW_DEG): no neighbor's people are within
# reach, and their plain outlines cut off 3,454, 458 and 280 of Meta's own people.
META_COUNTRIES = frozenset(("FSM", "PLW", "WLF"))


def source_keys(source: str) -> list[str]:
    """A pack's source as SOURCES keys: one, or several joined by ", " (app.js sourceKeys)."""
    return source.split(", ")
