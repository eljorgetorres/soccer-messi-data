from __future__ import annotations

import logging
from typing import Any

import pandas as pd

from .config import load_extra_metrics_seed, load_players_config, load_settings
from .fetch_big5 import fetch_big5_europe
from .fetch_messi import _compute_ga_per90, fetch_messi_mls
from .fetch_ronaldo import load_ronaldo_seed

logger = logging.getLogger(__name__)


def _round3(value: float) -> float:
    return round(float(value), 3)


def _seed_full_record(name: str, seed: dict) -> dict[str, Any]:
    """Build a fully-seeded record for a player absent from the Big 5 table."""
    goals90 = float(seed.get("goals90", 0.0))
    assists90 = float(seed.get("assists90", 0.0))
    return {
        "player": name,
        "team": _clean_str(seed.get("team", "")),
        "league": _clean_str(seed.get("league", "")),
        "season": "2024-2025",
        "nation": _clean_str(seed.get("nation", "")),
        "position": _clean_str(seed.get("position", "FW")),
        "matches": int(seed.get("matches", 0)),
        "minutes": float(seed.get("minutes", 0.0)),
        "goals": float(seed.get("goals", 0.0)),
        "assists": float(seed.get("assists", 0.0)),
        "ga_total": float(seed.get("goals", 0.0)) + float(seed.get("assists", 0.0)),
        "g_per90": _round3(goals90),
        "a_per90": _round3(assists90),
        "ga_per90": _round3(goals90 + assists90),
        "sh_per90": _round3(float(seed["shots90"])) if seed.get("shots90") is not None else None,
        "kp_per90": _round3(float(seed["kp90"])) if seed.get("kp90") is not None else None,
        "drb_per90": _round3(float(seed["drb90"])) if seed.get("drb90") is not None else None,
        "npxg_xag_per90": None,
        "data_source": "seed_2425_full",
        "extra_metrics_source": "seeded",
        "is_messi": False,
        "is_outlier": False,
        "is_comparison": False,
        "radar_complete": True,
    }


def _clean_str(value: Any) -> str:
    """Return a clean string, mapping missing/NaN values to "" instead of "nan"."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    text = str(value)
    return "" if text.lower() == "nan" else text


def _match_player(df: pd.DataFrame, search: str, name: str) -> pd.Series | None:
    hits = df[df["player"].astype(str).str.contains(search, case=False, na=False, regex=False)]
    if hits.empty:
        return None
    if len(hits) == 1:
        return hits.iloc[0]
    # Prefer exact name match
    exact = hits[hits["player"].astype(str).str.fullmatch(name, case=False)]
    if len(exact) == 1:
        return exact.iloc[0]
    # Prefer row with most minutes (main league stint)
    return hits.sort_values("minutes", ascending=False).iloc[0]


def build_player_records(
    big5_df: pd.DataFrame | None = None,
    messi_record: dict | None = None,
    ronaldo_record: dict | None = None,
    min_minutes: int | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    settings = load_settings()
    players_cfg = load_players_config()
    extra_seed = load_extra_metrics_seed(settings)
    min_minutes = min_minutes if min_minutes is not None else settings["min_minutes"]

    if big5_df is None:
        big5_df = fetch_big5_europe(settings)
    if messi_record is None:
        messi_record = fetch_messi_mls(settings)
    if ronaldo_record is None:
        ronaldo_record = load_ronaldo_seed()

    # Messi is the primary highlighted comparison player; flag him consistently so
    # he is excluded from the European reference mean/std alongside Ronaldo.
    messi_record.setdefault("is_comparison", True)
    messi_record.setdefault("radar_complete", True)
    messi_record.setdefault("npxg_xag_per90", None)

    records: list[dict[str, Any]] = []
    missing: list[str] = []
    seeded_full: list[str] = []

    for entry in players_cfg["players"]:
        name = entry["name"]
        search = entry.get("search", name)
        seed = extra_seed.get(name, {})
        row = _match_player(big5_df, search, name)

        usable = row is not None and pd.notna(row.get("minutes")) and row["minutes"] >= min_minutes
        if usable:
            records.append(_row_to_record(row, is_messi=False, seed=seed))
            continue

        # Not available from Big 5 (transferred out of the Big 5, or too few
        # minutes) — fall back to a fully-seeded line if one is provided.
        if seed.get("full_seed"):
            records.append(_seed_full_record(name, seed))
            seeded_full.append(name)
            continue

        if row is not None:
            logger.warning("%s below min minutes (%.0f < %d) — skipped", name, row["minutes"], min_minutes)
        missing.append(name)

    if seeded_full:
        logger.info("Fully seeded (outside Big 5 in 2024/25): %s", ", ".join(seeded_full))
    # Highlighted cross-league comparison players (excluded from the reference sample).
    records.append(messi_record)
    records.append(ronaldo_record)
    return records, missing


def _row_to_record(row: pd.Series, is_messi: bool, seed: dict | None = None) -> dict[str, Any]:
    seed = seed or {}
    goals = float(row["goals"]) if pd.notna(row["goals"]) else 0.0
    assists = float(row["assists"]) if pd.notna(row["assists"]) else 0.0
    minutes = float(row["minutes"]) if pd.notna(row["minutes"]) else 0.0
    ga_per90 = float(row["ga_per90"]) if pd.notna(row["ga_per90"]) else 0.0
    if minutes > 0 and ga_per90 == 0:
        ga_per90 = _compute_ga_per90(goals, assists, minutes)

    # Shots/90 is real (scraped FBref shooting table); key passes & dribbles are
    # seeded because FBref serves those advanced columns blank to scrapers.
    sh_per90 = float(row["sh_per90"]) if pd.notna(row.get("sh_per90")) else None
    kp_per90 = float(seed["kp90"]) if seed.get("kp90") is not None else None
    drb_per90 = float(seed["drb90"]) if seed.get("drb90") is not None else None

    return {
        "player": _clean_str(row["player"]),
        "team": _clean_str(row.get("team", "")),
        "league": _clean_str(row.get("league", "")),
        "season": _clean_str(row.get("season", "")),
        "nation": _clean_str(row.get("nation", "")),
        "position": _clean_str(row.get("position", "")),
        "matches": int(row["matches"]) if pd.notna(row.get("matches")) else 0,
        "minutes": minutes,
        "goals": goals,
        "assists": assists,
        "ga_total": goals + assists,
        "g_per90": round(float(row["g_per90"]), 3) if pd.notna(row.get("g_per90")) else round(goals / minutes * 90, 3) if minutes else 0,
        "a_per90": round(float(row["a_per90"]), 3) if pd.notna(row.get("a_per90")) else round(assists / minutes * 90, 3) if minutes else 0,
        "ga_per90": ga_per90,
        "sh_per90": round(sh_per90, 3) if sh_per90 is not None else None,
        "kp_per90": round(kp_per90, 3) if kp_per90 is not None else None,
        "drb_per90": round(drb_per90, 3) if drb_per90 is not None else None,
        # npxG/xAG are served blank by FBref for the cached 2024/25 tables.
        "npxg_xag_per90": None,
        "data_source": str(row.get("data_source", "fbref_big5_cache")),
        "extra_metrics_source": "shots:fbref_2425;key_passes,dribbles:seeded",
        "is_messi": is_messi,
        "is_outlier": is_messi,
        "is_comparison": is_messi,
        "radar_complete": True,
    }
