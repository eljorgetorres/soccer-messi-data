from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import yaml

from .config import load_settings, project_root

logger = logging.getLogger(__name__)


def _per90(value: float, minutes: float) -> float:
    if not minutes or minutes <= 0:
        return 0.0
    return round(value / minutes * 90, 3)


def load_ronaldo_seed(path: Path | str | None = None) -> dict[str, Any]:
    """Build Ronaldo's record from config/ronaldo_seed.yaml.

    Ronaldo is a CROSS-LEAGUE highlighted comparison player (like Messi), NOT part
    of the 51-player European reference sample. His radar is INCOMPLETE: only
    Shots/90 is available for the Saudi Pro League on FBref, while key passes/90,
    dribbles/90 and the xG family (npxG/xAG) are null — we preserve those as null
    rather than fabricating them.
    """
    settings = load_settings()
    rel = settings.get("ronaldo_seed", "config/ronaldo_seed.yaml")
    seed_path = Path(path or project_root() / rel)
    with open(seed_path, encoding="utf-8") as f:
        data = yaml.safe_load(f)

    goals = float(data["goals"])
    assists = float(data["assists"])
    minutes = float(data["minutes"])
    radar = data.get("radar_per90", {}) or {}
    shots90 = radar.get("shots_per90")
    kp90 = radar.get("key_passes_per90")
    drb90 = radar.get("take_ons_succ_per90")

    note = data.get("comparability_note", "")
    if isinstance(note, str):
        note = " ".join(note.split())

    return {
        "player": data.get("player", "Cristiano Ronaldo"),
        "team": data.get("team", "Al-Nassr"),
        "league": data.get("league", "KSA-SPL"),
        "season": str(data.get("season", "2024-2025")),
        "nation": data.get("nation", "POR"),
        "position": data.get("position", "FW"),
        "matches": int(data.get("matches", 0)),
        "minutes": minutes,
        "goals": goals,
        "assists": assists,
        "ga_total": goals + assists,
        "g_per90": _per90(goals, minutes),
        "a_per90": _per90(assists, minutes),
        "ga_per90": _per90(goals + assists, minutes),
        # Radar metrics — only shots are available for the SPL on FBref.
        "sh_per90": round(float(shots90), 3) if shots90 is not None else None,
        "kp_per90": round(float(kp90), 3) if kp90 is not None else None,
        "drb_per90": round(float(drb90), 3) if drb90 is not None else None,
        # Expected-goals family is not published for the SPL.
        "npxg_xag_per90": None,
        "extra_metrics_source": "seeded — SPL: shots/90 only; KP/90, dribbles/90, xG/npxG/xAG null (FBref blank for SPL)",
        "data_source": data.get("source", "ronaldo_seed_yaml"),
        "is_messi": False,
        "is_outlier": bool(data.get("is_outlier", True)),
        # Cross-league highlighted comparison player (excluded from mean/std).
        "is_comparison": True,
        # Incomplete radar: key passes/dribbles/xG are null, so no full 5-axis radar.
        "radar_complete": False,
        "comparability_note": note,
    }
