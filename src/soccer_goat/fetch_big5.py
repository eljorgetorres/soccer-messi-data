from __future__ import annotations

import logging
import os
import re
from pathlib import Path

# Ensure project-local cache before soccerdata configures logging paths
if "SOCCERDATA_DIR" not in os.environ:
    _root = Path(__file__).resolve().parents[2]
    os.environ["SOCCERDATA_DIR"] = str(_root / "soccerdata_cache")

import pandas as pd
from lxml import html

from soccerdata.fbref import BIG_FIVE_DICT, _fix_nation_col, _parse_table
from soccerdata._common import standardize_colnames

from .config import ensure_soccerdata_dir, load_settings, project_root

logger = logging.getLogger(__name__)

# soccerdata 1.9.0's BIG_FIVE_DICT keys the German league on "Fußball-Bundesliga",
# but FBref now returns "Bundesliga", so the raw .map() yields NaN. Override so the
# current FBref label maps correctly while keeping the upstream keys as fallback.
LEAGUE_OVERRIDES = {**BIG_FIVE_DICT, "Bundesliga": "GER-Bundesliga"}

COLUMN_MAP = {
    "player": ("Unnamed: 1_level_0", "player"),
    "team": ("Unnamed: 4_level_0", "team"),
    "league": ("Unnamed: league", "league"),
    "season": ("Unnamed: season", "season"),
    "nation": ("Unnamed: 2_level_0", "nation"),
    "position": ("Unnamed: 3_level_0", "pos"),
    "matches": ("Playing Time", "MP"),
    "minutes": ("Playing Time", "Min"),
    "goals": ("Performance", "Gls"),
    "assists": ("Performance", "Ast"),
    "ga_total": ("Performance", "G+A"),
    "g_per90": ("Per 90 Minutes", "Gls"),
    "a_per90": ("Per 90 Minutes", "Ast"),
    "ga_per90": ("Per 90 Minutes", "G+A"),
}


def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame()
    for name, col in COLUMN_MAP.items():
        if col in df.columns:
            out[name] = df[col]
        else:
            out[name] = None
    for col in ("minutes", "goals", "assists", "ga_total", "g_per90", "a_per90", "ga_per90", "matches"):
        out[col] = pd.to_numeric(out[col], errors="coerce")
    return out


def parse_big5_cache(cache_path: Path) -> pd.DataFrame:
    """Parse cached FBref Big 5 combined standard stats HTML (no Selenium)."""
    logger.info("Parsing cached Big 5 data from %s", cache_path)
    tree = html.parse(str(cache_path))
    tables = tree.xpath("//table[@id='stats_standard']")
    if not tables:
        raise FileNotFoundError(f"No stats_standard table in {cache_path}")

    season_key = _season_key_from_filename(cache_path.name)
    df_table = _parse_table(tables[0])
    df_table[("Unnamed: league", "league")] = (
        df_table.xs("Comp", axis=1, level=1).squeeze().map(LEAGUE_OVERRIDES)
    )
    df_table[("Unnamed: season", "season")] = season_key
    df_table.drop("Comp", axis=1, level=1, inplace=True)
    df_table = _fix_nation_col(df_table)

    df = (
        df_table.drop("Matches", axis=1, level=0, errors="ignore")
        .drop("Rk", axis=1, level=0, errors="ignore")
        .rename(columns={"Squad": "team"})
        .pipe(standardize_colnames, cols=["Player", "Nation", "Pos", "Age", "Born"])
    )
    return _normalize_columns(df)


def _season_key_from_filename(filename: str) -> str:
    match = re.search(r"_(\d{4})_standard\.html$", filename)
    return match.group(1) if match else "unknown"


def _data_stat_rows(cache_path: Path, table_id: str) -> pd.DataFrame:
    """Robustly parse an FBref stats table by data-stat attributes.

    More reliable than positional column parsing for tables whose single-column
    spanned headers confuse pandas/_parse_table (e.g. passing/possession).
    """
    tree = html.parse(str(cache_path))
    tables = tree.xpath(f"//table[@id='{table_id}']")
    if not tables:
        raise FileNotFoundError(f"No {table_id} table in {cache_path}")
    rows: list[dict] = []
    for tr in tables[0].xpath(".//tbody/tr[not(contains(@class,'thead'))]"):
        cells = {c.get("data-stat"): c.text_content().strip() for c in tr.xpath("./*[@data-stat]")}
        player = cells.get("player", "")
        if not player or player == "Player":
            continue
        rows.append(cells)
    return pd.DataFrame(rows)


def parse_shooting_cache(cache_path: Path) -> pd.DataFrame:
    """Parse cached FBref Big 5 shooting HTML → [player, team, sh_per90]."""
    logger.info("Parsing cached Big 5 shooting data from %s", cache_path)
    df = _data_stat_rows(cache_path, "stats_shooting")
    out = pd.DataFrame(
        {
            "player": df["player"],
            "team": df["team"],
            "sh_per90": pd.to_numeric(df["shots_per90"], errors="coerce"),
        }
    )
    return out


def extra_cache_path(settings: dict, stat_type: str) -> Path:
    """Path to a cached Big 5 page for an auxiliary stat type (e.g. 'shooting')."""
    settings = settings or load_settings()
    ensure_soccerdata_dir(settings.get("soccerdata_dir"))
    season_key = settings["european_season_key"]
    league = settings["european_league_label"]
    return (
        project_root()
        / settings["soccerdata_dir"]
        / "data"
        / "FBref"
        / f"players_{league}_{season_key}_{stat_type}.html"
    )


def big5_cache_path(settings: dict | None = None) -> Path:
    settings = settings or load_settings()
    ensure_soccerdata_dir(settings.get("soccerdata_dir"))
    season_key = settings["european_season_key"]
    league = settings["european_league_label"]
    return project_root() / settings["soccerdata_dir"] / "data" / "FBref" / f"players_{league}_{season_key}_standard.html"


def fetch_big5_europe(settings: dict | None = None) -> pd.DataFrame:
    settings = settings or load_settings()
    cache_path = big5_cache_path(settings)
    if not cache_path.exists():
        raise FileNotFoundError(
            f"Big 5 cache not found at {cache_path}. "
            "Run once with network to populate cache, or copy FBref HTML into soccerdata_cache/data/FBref/."
        )
    df = parse_big5_cache(cache_path)
    df = _merge_shots_per90(df, settings)
    logger.info("Loaded %d players from Big 5 cache", len(df))
    return df


def build_broad_pool(
    settings: dict | None = None, big5_df: pd.DataFrame | None = None
) -> dict:
    """Build the BROAD attacker reference pool from the cached Big-5 standard table.

    Unlike the curated 51 elite forwards, this pool is every player in the cached
    2024/25 Big-5 table whose position tokens intersect ``broad_pool.positions``
    (default ``[FW]``) above ``broad_pool.min_minutes`` (default 600). Its mean is
    much lower than the elite sample because non-elite attackers drag it down,
    which is exactly why it INFLATES the z-score of a comparison player — the
    framing behind the viral tweet. Returns the filter, the resulting G+A/90
    values, pool size, and the top contributors (for transparency).
    """
    settings = settings or load_settings()
    cfg = settings.get("broad_pool", {}) or {}
    positions = [str(p).strip().upper() for p in cfg.get("positions", ["FW"])]
    min_minutes = float(cfg.get("min_minutes", 600))

    if big5_df is None:
        big5_df = fetch_big5_europe(settings)
    df = big5_df.dropna(subset=["ga_per90", "minutes", "position"])

    def _matches(pos: object) -> bool:
        tokens = [t.strip().upper() for t in str(pos).split(",")]
        return any(t in positions for t in tokens)

    mask = df["position"].apply(_matches) & (df["minutes"] >= min_minutes)
    sub = df[mask]
    values = [float(v) for v in sub["ga_per90"].tolist()]
    top = (
        sub.sort_values("ga_per90", ascending=False)
        .head(10)[["player", "team", "league", "position", "minutes", "ga_per90"]]
    )
    top_contributors = [
        {
            "player": _clean_for_json(r["player"]),
            "team": _clean_for_json(r["team"]),
            "league": _clean_for_json(r["league"]),
            "position": _clean_for_json(r["position"]),
            "minutes": int(r["minutes"]) if pd.notna(r["minutes"]) else None,
            "ga_per90": round(float(r["ga_per90"]), 3),
        }
        for _, r in top.iterrows()
    ]
    logger.info(
        "Broad pool (positions=%s, min_minutes=%g): %d players",
        positions,
        min_minutes,
        len(values),
    )
    return {
        "positions": positions,
        "min_minutes": min_minutes,
        "n": len(values),
        "values": values,
        "top_contributors": top_contributors,
    }


def _clean_for_json(value: object) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    text = str(value)
    return "" if text.lower() == "nan" else text


def _merge_shots_per90(df: pd.DataFrame, settings: dict) -> pd.DataFrame:
    """Attach real Shots/90 from the cached shooting table (joined on player+team)."""
    shooting_path = extra_cache_path(settings, "shooting")
    if not shooting_path.exists():
        logger.warning("Shooting cache not found at %s — sh_per90 will be NaN", shooting_path)
        df["sh_per90"] = pd.NA
        return df
    shots = parse_shooting_cache(shooting_path)
    merged = df.merge(shots, on=["player", "team"], how="left")
    return merged
