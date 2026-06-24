from __future__ import annotations

import logging
from io import StringIO
from pathlib import Path

import pandas as pd
import requests
import yaml

from .config import load_settings, project_root

logger = logging.getLogger(__name__)

FBREF_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "en-US,en;q=0.9",
}


def _compute_ga_per90(goals: float, assists: float, minutes: float) -> float:
    if not minutes or minutes <= 0:
        return 0.0
    return round((goals + assists) / minutes * 90, 3)


def load_messi_fallback(path: Path | str | None = None) -> dict:
    settings = load_settings()
    fallback_path = Path(path or project_root() / settings["messi_fallback"])
    with open(fallback_path, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    goals = float(data["goals"])
    assists = float(data["assists"])
    minutes = float(data["minutes"])
    ga_per90 = data.get("ga_per90")
    if ga_per90 is None:
        ga_per90 = _compute_ga_per90(goals, assists, minutes)
    return {
        "player": data["player"],
        "team": data.get("team", "Inter Miami"),
        "league": data.get("league", "USA-MLS"),
        "season": str(data.get("season", "2025")),
        "nation": data.get("nation", "ARG"),
        "position": data.get("position", "FW,MF"),
        "matches": int(data.get("matches", 0)),
        "minutes": minutes,
        "goals": goals,
        "assists": assists,
        "ga_total": goals + assists,
        "g_per90": round(goals / minutes * 90, 3) if minutes else 0,
        "a_per90": round(assists / minutes * 90, 3) if minutes else 0,
        "ga_per90": float(ga_per90),
        # Radar metrics (seeded — see config/messi_mls_2025.yaml).
        "sh_per90": float(data["shots90"]) if data.get("shots90") is not None else None,
        "kp_per90": float(data["key_passes90"]) if data.get("key_passes90") is not None else None,
        "drb_per90": float(data["dribbles90"]) if data.get("dribbles90") is not None else None,
        "extra_metrics_source": data.get("metrics_source", "seeded"),
        "data_source": data.get("source", "fallback_yaml"),
        "is_messi": True,
        "is_outlier": True,
    }


def fetch_messi_mls_http(url: str | None = None, season: str = "2025") -> dict | None:
    """Try direct HTTP fetch of Messi FBref page for MLS season row."""
    settings = load_settings()
    url = url or settings.get("messi_fbref_url", "")
    try:
        response = requests.get(url, headers=FBREF_HEADERS, timeout=20)
        if response.status_code != 200:
            logger.warning("Messi HTTP fetch returned %s", response.status_code)
            return None
        tables = pd.read_html(StringIO(response.text))
    except Exception as exc:
        logger.warning("Messi HTTP fetch failed: %s", exc)
        return None

    for table in tables:
        cols = [str(c) for c in table.columns]
        flat = " ".join(cols)
        if "Comp" not in flat and "Gls" not in flat:
            continue
        df = table.copy()
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = ["_".join(str(x) for x in col if str(x) != "").strip("_") for col in df.columns]
        comp_col = next((c for c in df.columns if "Comp" in c), None)
        if comp_col is None:
            continue
        mls_rows = df[df[comp_col].astype(str).str.contains("MLS|Major League", case=False, na=False)]
        if mls_rows.empty:
            continue
        season_col = next((c for c in df.columns if c in ("Season", "season", "Year")), None)
        if season_col is not None:
            mls_rows = mls_rows[mls_rows[season_col].astype(str).str.contains(season, na=False)]
        if mls_rows.empty:
            continue
        row = mls_rows.iloc[0]

        def pick(*names: str) -> float:
            for name in names:
                for col in df.columns:
                    if name.lower() in col.lower():
                        val = row[col]
                        try:
                            return float(val)
                        except (TypeError, ValueError):
                            continue
            return 0.0

        goals = pick("Gls", "Goals")
        assists = pick("Ast", "Assists")
        minutes = pick("Min", "Minutes")
        if minutes <= 0:
            continue
        return {
            "player": "Lionel Messi",
            "team": "Inter Miami",
            "league": "USA-MLS",
            "season": season,
            "nation": "ARG",
            "position": "FW,MF",
            "matches": int(pick("MP", "Matches")),
            "minutes": minutes,
            "goals": goals,
            "assists": assists,
            "ga_total": goals + assists,
            "g_per90": round(goals / minutes * 90, 3),
            "a_per90": round(assists / minutes * 90, 3),
            "ga_per90": _compute_ga_per90(goals, assists, minutes),
            "data_source": "fbref_http",
            "is_messi": True,
            "is_outlier": True,
        }
    return None


def fetch_messi_mls(settings: dict | None = None) -> dict:
    settings = settings or load_settings()
    season = "2025"
    messi = fetch_messi_mls_http(settings.get("messi_fbref_url"), season=season)
    if messi:
        # Live HTTP scrape (if it ever succeeds) still lacks the seeded radar
        # metrics, so backfill them from the seed file.
        seed = load_messi_fallback()
        for key in ("sh_per90", "kp_per90", "drb_per90", "extra_metrics_source"):
            messi.setdefault(key, seed.get(key))
        logger.info("Messi MLS stats from HTTP (G+A/90=%.3f)", messi["ga_per90"])
        return messi
    logger.info("Using Messi MLS fallback seed file")
    return load_messi_fallback()
