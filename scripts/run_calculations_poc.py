#!/usr/bin/env python3
"""Calculation layer POC — stats from processed JSON (no fetch)."""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("SOCCERDATA_DIR", str(ROOT / "soccerdata_cache"))
sys.path.insert(0, str(ROOT / "src"))

import soccer_goat  # noqa: E402,F401 — sets SOCCERDATA_DIR before soccerdata loads

from soccer_goat.analyze import _methodology_caveats, build_reference_populations  # noqa: E402
from soccer_goat.calculations import (  # noqa: E402
    comparison_players,
    load_analysis,
    load_players,
    npxg_xag_availability,
    rankings_top10,
    run_full_comparison,
    split_european_and_messi,
    statistical_rigor_report,
)
from soccer_goat.config import load_settings, project_root  # noqa: E402


def _fmt_pct(value: float) -> str:
    return f"{value:.2f}%"


def _fmt_prob(value: float) -> str:
    return f"{value:.6f}"


def _fmt_n(value) -> str:
    return f"{value:,}" if isinstance(value, int) else "n/a"


def print_rigor(rigor: dict) -> None:
    print()
    print("  ── Statistical rigor (audit fixes) ──")
    for name, r in rigor.items():
        hl = r["headline"]
        sel = r["selection_effect"]
        illus = r["illustrative_tail"]
        boot = r["bootstrap"]
        norm = r["normality"]["shapiro_wilk"]
        grubbs = r["grubbs"]
        esd = r["generalized_esd"]
        la = r["league_adjusted"]
        print(f"  • {name} ({la['league']}):")
        print(f"      HEADLINE   #{hl['empirical_rank']}/{hl['field_size']} · "
              f"empirical pct {hl['empirical_percentile']}% · z={hl['z_score']:+} "
              f"(95% CI {hl['z_ci_95'][0]:+}…{hl['z_ci_95'][1]:+})")
        print(f"      selection  E[max z]={sel['expected_max_z']:+} · "
              f"P(best of field ≥) ≈ 1 in {_fmt_n(sel['one_in_n_best_of_field'])}")
        print(f"      model 1/N  normal ≈ 1 in {_fmt_n(illus['normal_one_in_n'])} | "
              f"log-normal ≈ 1 in {_fmt_n(illus['lognormal_one_in_n'])}  (illustrative)")
        print(f"      bootstrap  '1 in N' spans ~{_fmt_n(boot['one_in_n_lo'])} … "
              f"{_fmt_n(boot['one_in_n_hi'])} (95% CI)")
        print(f"      normality  Shapiro-Wilk p={norm['p_value']} "
              f"({'normal' if norm['normal_at_alpha'] else 'non-normal'}); "
              f"Grubbs outlier={grubbs['is_outlier']}; gen-ESD outliers={esd['n_outliers']}")
        print(f"      league-adj ×{la['multiplier']} → z={la['adjusted_z']:+} · "
              f"pct {la['adjusted_empirical_percentile']}%  (assumption)")


def print_reference_populations(ref_pops: dict) -> None:
    print()
    print("  ── Reference populations (σ depends entirely on the pool) ──")
    for key in ("elite", "broad"):
        block = ref_pops.get(key, {})
        if not block:
            continue
        flt = block.get("filter")
        flt_str = (
            f"  [positions={flt['positions']}, min_minutes={flt['min_minutes']:g}]"
            if flt
            else ""
        )
        print()
        print(f"  ▸ {key.upper()}: {block['label']}{flt_str}")
        print(f"      n={block['n']}  mean={block['mean']:.3f}  std={block['std']:.3f}  "
              f"max={block['max']:.3f}")
        for name, st in block.get("comparison_players", {}).items():
            bo = st["best_of_n"]
            print(
                f"      {name:<18} z={st['z_score']:+.2f} "
                f"(95% CI {st['z_ci_95'][0]:+.2f}…{st['z_ci_95'][1]:+.2f}) · "
                f"#{st['empirical_rank']}/{st['field_size']} "
                f"({st['empirical_percentile']:.1f}%)"
            )
            print(
                f"        {'':16}  1-in-N: normal {_fmt_n(st['normal_one_in_n'])} | "
                f"log-normal {_fmt_n(st['lognormal_one_in_n'])} | "
                f"best-of-{bo['n']} {_fmt_n(bo['one_in_n'])}"
            )
        diag = block.get("statistical_rigor", {}).get("tail_count_diagnostic", {})
        if diag:
            print(f"      tail counts (fat_tailed={diag['fat_tailed']}):")
            print(f"        {'kσ':>4} {'expected':>12} {'observed':>10}")
            for b in diag["bins"]:
                print(
                    f"        {b['k']:>3}σ {b['expected_count_under_normal']:>12.5f} "
                    f"{b['observed_count']:>10}"
                )
            print(f"        → {diag['interpretation']}")
    if ref_pops.get("note"):
        print()
        print(f"  NOTE: {ref_pops['note']}")


def print_report(comparison, players, existing_analysis) -> None:
    dist = comparison.distribution
    stats = comparison.sample_stats

    print()
    print("=" * 60)
    print("  SOCCER GOAT — Calculation Layer POC")
    print("  G+A per 90: Messi MLS 2025 vs European elite sample")
    print("=" * 60)
    print()
    print(f"  Sample size (European, excl. Messi):  n = {comparison.sample_size}")
    print(f"  Total players ranked:                 n = {comparison.total_players}")
    print()
    print("  ── European distribution ──")
    print(f"  Mean G+A/90:   {stats.mean:.3f}")
    print(f"  Std dev:       {stats.std:.3f}")
    print(f"  Min / Max:     {stats.min:.3f} / {stats.max:.3f}")
    print(f"  Median:        {stats.median:.3f}")
    print(f"  IQR (p25–p75): {stats.p25:.3f} – {stats.p75:.3f}")
    print(f"  Cluster (p10–p90): {dist.cluster_range[0]:.3f} – {dist.cluster_range[1]:.3f}")
    print()
    print("  ── Messi vs sample ──")
    print(f"  Messi G+A/90:  {comparison.messi_ga_per90:.3f}")
    print(f"  Z-score:       {comparison.messi_z_score:.2f}")
    print(f"  Rank:          #{comparison.messi_rank} of {comparison.total_players}  (headline, empirical)")
    print(f"  Empirical percentile:        {_fmt_pct(comparison.empirical_percentile)}")
    print(f"  Model percentile (normal):   {_fmt_pct(comparison.model_percentile_normal)}  (illustrative)")
    print(f"  P(random elite forward >= Messi): {_fmt_prob(comparison.probability_exceeding_messi)}")
    if comparison.one_in_n_observation:
        print(f"  ~1 in {comparison.one_in_n_observation:,} under normal tail assumption (illustrative)")
    print()
    print("  ── Top 10 G+A/90 ──")
    for row in rankings_top10(players):
        marker = " ◀" if row["player"] == "Lionel Messi" else ""
        print(f"  {row['rank']:>2}. {row['player']:<22} {row['ga_per90']:.2f}  ({row['league']}){marker}")
    print()
    print("  ── Histogram bins (European sample) ──")
    max_count = max((b["count"] for b in dist.bins), default=1)
    for b in dist.bins:
        bar_len = int(30 * b["count"] / max_count) if max_count else 0
        bar = "█" * bar_len
        print(f"  [{b['low']:.2f}–{b['high']:.2f}] {b['count']:>2} {bar}")
    print()
    print("  ── Cross-check vs analysis.json ──")
    checks = [
        ("mean", comparison.european_mean_ga_per90, existing_analysis["european_mean_ga_per90"]),
        ("std", comparison.european_std_ga_per90, existing_analysis["european_std_ga_per90"]),
        ("Messi G+A/90", comparison.messi_ga_per90, existing_analysis["messi_ga_per90"]),
        ("z-score", comparison.messi_z_score, existing_analysis["messi_z_score"]),
        ("rank", comparison.messi_rank, existing_analysis["messi_rank"]),
    ]
    for label, computed, expected in checks:
        match = "✓" if computed == expected else "✗"
        print(f"  {match} {label}: {computed} (expected {expected})")
    print()
    print("=" * 60)


def main() -> int:
    players, players_payload = load_players()
    existing_analysis = load_analysis()
    comparison = run_full_comparison(players)

    settings = load_settings()
    league_multipliers = settings.get("league_multipliers", {})
    european, _messi = split_european_and_messi(players)
    european_values = [float(p["ga_per90"]) for p in european]
    field_values = [float(p["ga_per90"]) for p in players]
    rigor = {
        p["player"]: statistical_rigor_report(
            european_values,
            float(p["ga_per90"]),
            field_values=field_values,
            n=len(european),
            league=p.get("league"),
            league_multipliers=league_multipliers,
        )
        for p in comparison_players(players)
    }
    messi_rigor = next(
        (rigor[p["player"]] for p in comparison_players(players) if p.get("is_messi")),
        {},
    )

    # Two reference framings (curated-elite vs broad attacker pool), recomputed
    # independently from players.json + the cached Big-5 standard table.
    reference_populations = build_reference_populations(players, settings=settings)

    output = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": {
            "players_json": str(project_root() / "data" / "processed" / "players.json"),
            "players_generated_at": players_payload["generated_at"],
            "analysis_generated_at": existing_analysis.get("generated_at"),
        },
        "comparison": comparison.to_dict(),
        "statistical_rigor": rigor,
        "reference_populations": reference_populations,
        "secondary_metrics": {"npxg_xag_per90": npxg_xag_availability(players)},
        "rankings_top10": rankings_top10(players),
        "methodology": {
            "metric": "goals + assists per 90 minutes",
            "reference_sample": f"{len(european)} curated elite Big 5 forwards/attackers",
            "comparison": (
                "Messi (MLS 2025) & Ronaldo (SPL 2024/25) vs European reference "
                "sample (both excluded from mean/std)"
            ),
            "headline_metric": "empirical rank + percentile within the observed field",
            "caveats": _methodology_caveats(messi_rigor),
        },
    }

    out_path = project_root() / "data" / "processed" / "calculations_poc.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print_report(comparison, players, existing_analysis)
    print_rigor(rigor)
    print_reference_populations(reference_populations)
    print(f"  Full output → {out_path}")
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
