#!/usr/bin/env python3
"""Run the full Messi z-score data pipeline."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("SOCCERDATA_DIR", str(ROOT / "soccerdata_cache"))
sys.path.insert(0, str(ROOT / "src"))

import soccer_goat  # noqa: E402 — sets SOCCERDATA_DIR before soccerdata loads

from soccer_goat.analyze import analyze_players
from soccer_goat.config import ensure_soccerdata_dir, load_settings
from soccer_goat.export import export_design_data, export_results
from soccer_goat.process import build_player_records

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def main() -> int:
    parser = argparse.ArgumentParser(description="Soccer GOAT data pipeline")
    parser.add_argument("--verbose", "-v", action="store_true")
    args = parser.parse_args()
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    settings = load_settings()
    ensure_soccerdata_dir(settings["soccerdata_dir"])

    logger.info("Building player records...")
    records, missing = build_player_records()
    if missing:
        logger.warning("Missing %d players from Big 5 cache: %s", len(missing), ", ".join(missing))

    logger.info("Running analysis...")
    analysis = analyze_players(records)

    paths = export_results(records, analysis, missing)
    design_path = export_design_data(records, season="2024/25")
    paths["design_json"] = design_path
    logger.info("Exported:")
    for name, path in paths.items():
        logger.info("  %s → %s", name, path)

    print("\n=== Analysis Summary ===")
    print(f"European reference sample (n={analysis['sample_size']}): mean G+A/90 = {analysis['european_mean_ga_per90']}, std = {analysis['european_std_ga_per90']}")
    print(f"Total field (incl. comparison players): {analysis['total_players']}")
    for cp in analysis.get("comparison_players", []):
        ci = cp.get("z_ci_95", [None, None])
        print(
            f"  {cp['player']} ({cp['league']}): G+A/90 = {cp['ga_per90']}, "
            f"#{cp['empirical_rank']}/{cp['field_size']}, z = {cp['z_score']:+} "
            f"(95% CI {ci[0]:+}…{ci[1]:+}), league-adj pct "
            f"{cp['league_adjusted']['adjusted_empirical_percentile']}%"
        )
    if analysis.get("one_in_n_observation"):
        print(f"Illustrative normal tail: ~1 in {analysis['one_in_n_observation']:,} (NOT a headline figure)")
    npxg = analysis.get("secondary_metrics", {}).get("npxg_xag_per90", {})
    print(f"npxG+xAG/90 available: {npxg.get('available')}")

    print("\n=== Design metrics (per 90) — mean / std / Messi / z / rank ===")
    with open(design_path, encoding="utf-8") as f:
        design = json.load(f)
    for key, m in design["metrics"].items():
        print(f"  {key:12s} μ={m['mean']:.3f}  σ={m['std']:.3f}  messi={m['messi']:.3f}  z={m['z']:+.2f}  #{m['messi_rank']}")
    print(f"design_data.json players: {design['meta']['player_count']}")

    if missing:
        print(f"\nMissing from cache ({len(missing)}): {', '.join(missing)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
