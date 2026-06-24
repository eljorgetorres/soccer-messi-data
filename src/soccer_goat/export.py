from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from .calculations import compute_metric_comparison, is_reference_player, npxg_xag_availability
from .config import project_root

# FBref 3-letter nation codes → ISO 3166-1 alpha-2 (only codes seen in the sample).
_FIFA3_TO_ISO2 = {
    "ARG": "AR", "BRA": "BR", "COD": "CD", "COL": "CO", "CRO": "HR", "CZE": "CZ",
    "EGY": "EG", "ESP": "ES", "FRA": "FR", "GAB": "GA", "GEO": "GE", "GER": "DE",
    "GNB": "GW", "GUI": "GN", "NED": "NL", "NOR": "NO", "POL": "PL", "POR": "PT",
    "SEN": "SN", "SRB": "RS", "SWE": "SE", "TUR": "TR", "USA": "US",
}
# UK home nations have dedicated tag-sequence flag emoji.
_SPECIAL_FLAGS = {
    "ENG": "\U0001F3F4\U000E0067\U000E0062\U000E0065\U000E006E\U000E0067\U000E007F",
    "SCO": "\U0001F3F4\U000E0067\U000E0062\U000E0073\U000E0063\U000E0074\U000E007F",
    "WAL": "\U0001F3F4\U000E0067\U000E0062\U000E0077\U000E006C\U000E0073\U000E007F",
}

# Design metric key → internal per-90 record key.
DESIGN_METRICS = {
    "goals90": "g_per90",
    "assists90": "a_per90",
    "keyPasses90": "kp_per90",
    "shots90": "sh_per90",
    "dribbles90": "drb_per90",
    "ga90": "ga_per90",
}


def _flag_for_nation(code: str) -> str:
    """Return a flag emoji for an FBref 3-letter nation code, or '' if unknown."""
    code = (code or "").strip().upper()
    if code in _SPECIAL_FLAGS:
        return _SPECIAL_FLAGS[code]
    iso2 = _FIFA3_TO_ISO2.get(code)
    if not iso2:
        return ""
    return "".join(chr(0x1F1E6 + (ord(ch) - ord("A"))) for ch in iso2)


def export_results(
    records: list[dict[str, Any]],
    analysis: dict[str, Any],
    missing: list[str],
    output_dir: Path | str | None = None,
) -> dict[str, Path]:
    root = project_root()
    out_dir = Path(output_dir) if output_dir else root / "data" / "processed"
    raw_dir = root / "data" / "raw"
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now(timezone.utc).isoformat()
    players_payload = {
        "generated_at": timestamp,
        "player_count": len(records),
        "missing_players": missing,
        "players": records,
    }
    analysis_payload = {
        "generated_at": timestamp,
        **analysis,
    }

    players_json = out_dir / "players.json"
    analysis_json = out_dir / "analysis.json"
    players_csv = out_dir / "players.csv"
    raw_csv = raw_dir / "players_combined.csv"

    with open(players_json, "w", encoding="utf-8") as f:
        json.dump(players_payload, f, indent=2, ensure_ascii=False)
    with open(analysis_json, "w", encoding="utf-8") as f:
        json.dump(analysis_payload, f, indent=2, ensure_ascii=False)

    df = pd.DataFrame(records)
    df.to_csv(players_csv, index=False)
    df.to_csv(raw_csv, index=False)

    return {
        "players_json": players_json,
        "analysis_json": analysis_json,
        "players_csv": players_csv,
        "raw_csv": raw_csv,
    }


def export_design_data(
    records: list[dict[str, Any]],
    output_dir: Path | str | None = None,
    *,
    season: str = "2024/25",
    caveats: list[str] | None = None,
) -> Path:
    """Emit data/processed/design_data.json for the radar/distribution mockup.

    Shape:
      {
        "players": [{name, team, nation, flag, goals90, assists90,
                     keyPasses90, shots90, dribbles90, radar_complete,
                     is_messi, is_comparison}, ...],  # 51 ref + Messi + Ronaldo
        "metrics": {"<metricKey>": {mean, std, messi, z, messi_rank}, ...},
        "meta": {season, source, messi_source, generated_at, caveats}
      }
    """
    root = project_root()
    out_dir = Path(output_dir) if output_dir else root / "data" / "processed"
    out_dir.mkdir(parents=True, exist_ok=True)

    players: list[dict[str, Any]] = []
    for rec in records:
        nation = rec.get("nation", "")
        flag = _flag_for_nation(nation)
        entry: dict[str, Any] = {
            "name": rec["player"],
            "team": rec.get("team", ""),
            "nation": nation,
            "goals90": rec.get("g_per90"),
            "assists90": rec.get("a_per90"),
            # Null radar axes are PRESERVED as null (e.g. Ronaldo's KP/dribbles) —
            # never fabricated. The UI omits/greys incomplete radars.
            "keyPasses90": rec.get("kp_per90"),
            "shots90": rec.get("sh_per90"),
            "dribbles90": rec.get("drb_per90"),
            # Flags so the UI can treat highlighted/partial players correctly.
            "is_messi": bool(rec.get("is_messi", False)),
            "is_comparison": bool(rec.get("is_comparison", False)),
            "radar_complete": bool(rec.get("radar_complete", True)),
            # Extra (non-required) fields the viz may use to annotate small samples.
            "minutes": int(rec.get("minutes", 0) or 0),
        }
        if rec.get("comparability_note"):
            entry["comparability_note"] = rec["comparability_note"]
        if flag:
            entry["flag"] = flag
        players.append(entry)

    # Surface players whose per-90 rates come from small samples (<900 min).
    low_minute = sorted(
        (p["name"], p["minutes"]) for p in players if 0 < p["minutes"] < 900
    )

    metrics = {
        design_key: compute_metric_comparison(records, internal_key)
        for design_key, internal_key in DESIGN_METRICS.items()
    }

    messi = next((r for r in records if r.get("is_messi")), {})
    ronaldo = next((r for r in records if r.get("player") == "Cristiano Ronaldo"), {})
    reference = [r for r in records if is_reference_player(r)]
    comparison_names = [r["player"] for r in records if r.get("is_comparison") or r.get("is_messi")]
    field_size = len(players)
    default_caveats = [
        "Goals/90, assists/90, G+A/90 and shots/90 are scraped from FBref Big 5 "
        "2024/25; key passes/90 and dribbles/90 (successful take-ons) are SEEDED "
        "estimates because FBref serves those advanced columns blank to scrapers.",
        "Viktor Gyökeres (Sporting CP) and Pierre-Emerick Aubameyang (Al-Qadsiah) "
        "were outside the Big 5 in 2024/25; their full lines are seeded.",
        "Messi's MLS 2025 figures are seeded; key passes/shots/dribbles per 90 are "
        "estimates aligned with his profile. Cross-league comparison is indicative.",
        "Cristiano Ronaldo (Al-Nassr, Saudi Pro League 2024/25) is a second "
        "cross-league highlighted comparison player. His radar is INCOMPLETE: only "
        "shots/90 is published for the SPL on FBref, so key passes/90, dribbles/90 "
        "and the xG family are null (radar_complete=false) — not fabricated.",
        f"Per-metric mean/std are computed over the {len(reference)} European "
        f"reference players (Messi & Ronaldo excluded); rank is over the full "
        f"{field_size}-player field, and players are ranked only on metrics they have.",
    ]
    if low_minute:
        default_caveats.append(
            "Small-sample per-90 (under 900 Big 5 minutes, rates are noisy): "
            + ", ".join(f"{n} ({m}')" for n, m in low_minute)
            + "."
        )

    payload = {
        "players": players,
        "metrics": metrics,
        "meta": {
            "season": season,
            "source": "FBref Big 5 European Leagues Combined (2024/25)",
            "messi_source": messi.get("data_source", "seed"),
            "ronaldo_source": ronaldo.get("data_source", "seed"),
            "player_count": field_size,
            "reference_sample_size": len(reference),
            "comparison_players": comparison_names,
            "npxg_xag": npxg_xag_availability(records),
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "caveats": caveats if caveats is not None else default_caveats,
        },
    }

    design_json = out_dir / "design_data.json"
    with open(design_json, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
    return design_json
