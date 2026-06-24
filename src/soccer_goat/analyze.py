from __future__ import annotations

from typing import Any

from .calculations import (
    build_reference_population,
    compare_messi_to_sample,
    comparison_players,
    is_reference_player,
    npxg_xag_availability,
    rankings_top10,
    split_european_and_messi,
    statistical_rigor_report,
)
from .config import load_settings


def build_reference_populations(
    records: list[dict[str, Any]],
    *,
    settings: dict[str, Any] | None = None,
    big5_df: Any | None = None,
) -> dict[str, Any]:
    """Two honest framings of the SAME comparison, side by side.

    ``elite`` is the curated 51 elite Big-5 forwards (the existing headline
    reference); ``broad`` is the wide attacker pool from the cached Big-5 table
    (config: ``broad_pool``). The broad pool's lower mean inflates each comparison
    player's z-score — neither pool is "the" answer; they answer different
    questions, which is the whole point of reporting both.
    """
    # Imported lazily so the pure-calculation modules stay free of fetch/IO deps.
    from .fetch_big5 import build_broad_pool

    settings = settings or load_settings()
    elite_records = [p for p in records if is_reference_player(p)]
    elite_values = [_ga_value(p) for p in elite_records]
    comp = comparison_players(records)

    broad = build_broad_pool(settings, big5_df=big5_df)
    broad_values = broad["values"]

    elite_block = build_reference_population(
        "Curated elite Big-5 forwards",
        (
            f"{len(elite_values)} hand-picked elite Big-5 forwards/attackers. High "
            "mean → the most demanding, like-for-like reference. This is the headline "
            "framing."
        ),
        elite_values,
        comp,
    )
    broad_block = build_reference_population(
        "Broad Big-5 attacker pool",
        (
            f"All Big-5 2024/25 players with position in {broad['positions']} and "
            f">= {broad['min_minutes']:g} minutes ({broad['n']} players). Mean is "
            "dragged down by non-elite attackers, which INFLATES z-scores; this is "
            "the framing behind the viral tweet."
        ),
        broad_values,
        comp,
    )
    broad_block["filter"] = {
        "positions": broad["positions"],
        "min_minutes": broad["min_minutes"],
        "source": "FBref Big 5 European Leagues Combined 2024/25 (cached standard table)",
    }
    broad_block["top_contributors"] = broad["top_contributors"]

    return {
        "elite": elite_block,
        "broad": broad_block,
        "note": (
            "The broad pool inflates z because its mean is dragged down by non-elite "
            "attackers; the elite pool is a far more demanding reference. Neither is "
            "'the' answer — they answer different questions, and the σ value depends "
            "entirely on which reference population you choose."
        ),
    }


def _ga_value(player: dict[str, Any]) -> float:
    return float(player["ga_per90"])


def analyze_players(records: list[dict[str, Any]]) -> dict[str, Any]:
    settings = load_settings()
    league_multipliers = settings.get("league_multipliers", {})

    european, messi = split_european_and_messi(records)
    comparison = compare_messi_to_sample(european, messi, all_players=records)

    european_values = [_ga_value(p) for p in european]
    field_values = [_ga_value(p) for p in records]

    # Canonical statistical-rigor bundle for each highlighted comparison player.
    rigor = {
        p["player"]: statistical_rigor_report(
            european_values,
            _ga_value(p),
            field_values=field_values,
            n=len(european),
            league=p.get("league"),
            league_multipliers=league_multipliers,
        )
        for p in comparison_players(records)
    }
    messi_rigor = rigor.get(messi["player"], {})

    # Compact per-player comparison summary (G+A/90 headline + league-adjusted row).
    comparison_summary = []
    for p in comparison_players(records):
        r = rigor[p["player"]]
        comparison_summary.append(
            {
                "player": p["player"],
                "league": p.get("league"),
                "ga_per90": _ga_value(p),
                "empirical_rank": r["headline"]["empirical_rank"],
                "field_size": r["headline"]["field_size"],
                "empirical_percentile": r["headline"]["empirical_percentile"],
                "z_score": r["headline"]["z_score"],
                "z_ci_95": r["headline"]["z_ci_95"],
                "league_adjusted": r["league_adjusted"],
                "radar_complete": bool(p.get("radar_complete", True)),
            }
        )

    distribution = comparison.distribution
    return {
        "sample_size": comparison.sample_size,
        "reference_sample_size": len(european),
        "total_players": comparison.total_players,
        "european_mean_ga_per90": comparison.european_mean_ga_per90,
        "european_std_ga_per90": comparison.european_std_ga_per90,
        "messi_ga_per90": comparison.messi_ga_per90,
        "messi_z_score": comparison.messi_z_score,
        "messi_rank": comparison.messi_rank,
        "empirical_percentile": comparison.empirical_percentile,
        "model_percentile_normal": comparison.model_percentile_normal,
        "probability_exceeding_messi": comparison.probability_exceeding_messi,
        "one_in_n_observation": comparison.one_in_n_observation,
        # ---- HEADLINE: empirical, data-driven (normal tail is demoted below) ----
        "headline": {
            "metric": "goals + assists per 90 minutes",
            "empirical_rank": messi_rigor.get("headline", {}).get("empirical_rank"),
            "field_size": messi_rigor.get("headline", {}).get("field_size"),
            "empirical_percentile": messi_rigor.get("headline", {}).get("empirical_percentile"),
            "z_score": comparison.messi_z_score,
            "z_ci_95": messi_rigor.get("headline", {}).get("z_ci_95"),
            "statement": (
                f"Messi is #{comparison.messi_rank} of {comparison.total_players}; "
                f"~{comparison.messi_z_score}σ above an elite-sample mean (not a "
                "population). Single 'odds' figures are illustrative only."
            ),
        },
        "comparison_players": comparison_summary,
        "statistical_rigor": rigor,
        # Two side-by-side reference framings (curated-elite vs broad attacker pool)
        # so the σ value is shown to depend entirely on the chosen population.
        "reference_populations": build_reference_populations(records, settings=settings),
        "secondary_metrics": {"npxg_xag_per90": npxg_xag_availability(records)},
        "distribution": {
            "min": distribution.min,
            "p25": distribution.p25,
            "median": distribution.median,
            "p75": distribution.p75,
            "max": distribution.max,
            "cluster_range": list(distribution.cluster_range),
        },
        "methodology": {
            "metric": "goals + assists per 90 minutes",
            "european_sample": f"{len(european)} curated elite Big 5 forwards/attackers (reference sample)",
            "messi_source": messi.get("data_source", "unknown"),
            "comparison": (
                "Messi (MLS 2025) and Ronaldo (Saudi Pro League 2024/25) vs the "
                "European reference sample (both excluded from mean/std)"
            ),
            "headline_metric": "empirical rank + empirical percentile within the observed field",
            "caveats": _methodology_caveats(messi_rigor),
        },
        "rankings_top10": rankings_top10(records),
    }


def _methodology_caveats(messi_rigor: dict[str, Any]) -> list[str]:
    boot = messi_rigor.get("bootstrap", {})
    lo = boot.get("one_in_n_lo")
    hi = boot.get("one_in_n_hi")
    sel = messi_rigor.get("selection_effect", {})
    best_of = sel.get("one_in_n_best_of_field")
    illus = messi_rigor.get("illustrative_tail", {})
    norm_n = illus.get("normal_one_in_n")
    log_n = illus.get("lognormal_one_in_n")
    norm = messi_rigor.get("normality", {})
    sw = norm.get("shapiro_wilk", {})
    la = messi_rigor.get("league_adjusted", {})

    def _fmt(v: Any) -> str:
        return f"{v:,}" if isinstance(v, int) else "n/a"

    return [
        "Headline is empirical: Messi is #1 of the field, ~3.5–3.6σ above an ELITE "
        "sample mean — this is distance from an elite group, NOT population rarity.",
        "Selection effect: Messi is the SELECTED MAXIMUM of the field. P(best of the "
        f"reference field ≥ Messi) ≈ ~1 in {_fmt(best_of)} — far more likely than the "
        "single-draw tail suggests.",
        "Estimation error: the z-score's 95% bootstrap CI implies '1 in N' anywhere "
        f"from ~{_fmt(lo)} to ~{_fmt(hi)}. A single 'odds' figure is therefore unreliable.",
        "Model sensitivity: the normal tail gives ~1 in "
        f"{_fmt(norm_n)} while a log-normal fit gives ~1 in {_fmt(log_n)} — an "
        "orders-of-magnitude swing, so these tail odds are ILLUSTRATIVE ONLY.",
        "Normality: the sample PASSES formal normality tests (Shapiro-Wilk "
        f"p={sw.get('p_value')}), so the old 'right-skewed' claim is wrong; the real "
        "issue is tail extrapolation + estimation error, not skew.",
        "League adjustment (assumption, not headline): scaling Messi's MLS rate by "
        f"×{la.get('multiplier')} still leaves him ~top 1–3% of the European field "
        f"(adjusted percentile ≈ {la.get('adjusted_empirical_percentile')}%).",
        "Cross-league, unadjusted: MLS/SPL vs Big 5 are compared without league-"
        "strength adjustment in the headline, so comparisons are indicative.",
    ]
