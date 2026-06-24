from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Sequence

import numpy as np
from scipy import stats

from .config import project_root
from .models import (
    AnalysisPayload,
    Distribution,
    MessiComparison,
    Player,
    PlayersPayload,
    SampleStats,
)


def _round3(value: float) -> float:
    return round(float(value), 3)


def _round2(value: float) -> float:
    return round(float(value), 2)


def load_players(path: Path | str | None = None) -> tuple[list[Player], PlayersPayload]:
    root = project_root()
    players_path = Path(path) if path else root / "data" / "processed" / "players.json"
    with open(players_path, encoding="utf-8") as f:
        payload: PlayersPayload = json.load(f)
    return payload["players"], payload


def load_analysis(path: Path | str | None = None) -> AnalysisPayload:
    root = project_root()
    analysis_path = Path(path) if path else root / "data" / "processed" / "analysis.json"
    with open(analysis_path, encoding="utf-8") as f:
        return json.load(f)


def compute_sample_stats(values: Sequence[float]) -> SampleStats:
    arr = np.asarray(values, dtype=float)
    if arr.size == 0:
        raise ValueError("Cannot compute stats on empty sample")
    std = float(np.std(arr, ddof=1)) if arr.size > 1 else 0.0
    return SampleStats(
        count=int(arr.size),
        mean=_round3(float(np.mean(arr))),
        std=_round3(std),
        min=_round3(float(np.min(arr))),
        max=_round3(float(np.max(arr))),
        p10=_round3(float(np.percentile(arr, 10))),
        p25=_round3(float(np.percentile(arr, 25))),
        median=_round3(float(np.median(arr))),
        p75=_round3(float(np.percentile(arr, 75))),
        p90=_round3(float(np.percentile(arr, 90))),
    )


def is_reference_player(player: Player) -> bool:
    """True for the European reference sample (Messi/Ronaldo & any flagged
    cross-league comparison player are excluded from mean/std)."""
    return not (player.get("is_comparison") or player.get("is_messi"))


def comparison_players(players: Sequence[Player]) -> list[Player]:
    """Highlighted cross-league players (Messi, Ronaldo, ...)."""
    return [p for p in players if p.get("is_comparison") or p.get("is_messi")]


def compute_rank(player_ga: float, all_values: Sequence[float]) -> int:
    return int(sum(1 for v in all_values if v > player_ga)) + 1


def empirical_percentile(value: float, all_values: Sequence[float]) -> float:
    """Percentage of the observed field with G+A/90 <= value (data-driven, no model)."""
    arr = np.asarray(all_values, dtype=float)
    if arr.size == 0:
        return 0.0
    return _round2(float((arr <= value).mean() * 100))


def probability_beyond_z(z: float) -> float:
    """Upper-tail probability P(X > z) under standard normal."""
    return float(stats.norm.sf(z))


def cluster_range(values: Sequence[float], pct_low: float = 10.0, pct_high: float = 90.0) -> tuple[float, float]:
    arr = np.asarray(values, dtype=float)
    return (_round3(float(np.percentile(arr, pct_low))), _round3(float(np.percentile(arr, pct_high))))


def distribution_bins(values: Sequence[float], bin_count: int = 10) -> list[dict[str, float | int]]:
    arr = np.asarray(values, dtype=float)
    if arr.size == 0:
        return []
    counts, edges = np.histogram(arr, bins=bin_count)
    bins: list[dict[str, float | int]] = []
    for i, count in enumerate(counts):
        bins.append(
            {
                "bin": i + 1,
                "low": _round3(float(edges[i])),
                "high": _round3(float(edges[i + 1])),
                "count": int(count),
            }
        )
    return bins


def build_distribution(values: Sequence[float], bin_count: int = 10) -> Distribution:
    stats_obj = compute_sample_stats(values)
    low, high = cluster_range(values)
    return Distribution(
        min=stats_obj.min,
        p25=stats_obj.p25,
        median=stats_obj.median,
        p75=stats_obj.p75,
        max=stats_obj.max,
        cluster_range=(low, high),
        bins=distribution_bins(values, bin_count),
    )


def compare_messi_to_sample(
    european_players: Sequence[Player],
    messi: Player,
    *,
    all_players: Sequence[Player] | None = None,
    bin_count: int = 10,
) -> MessiComparison:
    if not european_players:
        raise ValueError("European sample cannot be empty")

    ga_values = [float(p["ga_per90"]) for p in european_players]
    arr = np.asarray(ga_values, dtype=float)
    raw_mean = float(np.mean(arr))
    raw_std = float(np.std(arr, ddof=1)) if arr.size > 1 else 0.0
    sample_stats = compute_sample_stats(ga_values)
    messi_ga = float(messi["ga_per90"])
    raw_z = (messi_ga - raw_mean) / raw_std if raw_std > 0 else 0.0
    z_score = _round2(raw_z)
    tail_prob = probability_beyond_z(raw_z)
    one_in_n = round(1 / tail_prob) if tail_prob > 0 else None

    rank_values = [float(p["ga_per90"]) for p in all_players] if all_players else ga_values + [messi_ga]
    messi_rank = compute_rank(messi_ga, rank_values)

    return MessiComparison(
        sample_size=len(european_players),
        total_players=len(all_players) if all_players else len(european_players) + 1,
        european_mean_ga_per90=sample_stats.mean,
        european_std_ga_per90=sample_stats.std,
        messi_ga_per90=_round3(messi_ga),
        messi_z_score=z_score,
        messi_rank=messi_rank,
        empirical_percentile=empirical_percentile(messi_ga, rank_values),
        model_percentile_normal=_round2(float(stats.norm.cdf(raw_z) * 100)),
        probability_exceeding_messi=tail_prob,
        one_in_n_observation=one_in_n,
        sample_stats=sample_stats,
        distribution=build_distribution(ga_values, bin_count),
    )


def split_european_and_messi(players: Sequence[Player]) -> tuple[list[Player], Player]:
    european = [p for p in players if is_reference_player(p)]
    messi = next((p for p in players if p.get("is_messi")), None)
    if not european or messi is None:
        raise ValueError("Need European sample and Messi record for comparison")
    return european, messi


def run_full_comparison(players: Sequence[Player], *, bin_count: int = 10) -> MessiComparison:
    european, messi = split_european_and_messi(players)
    return compare_messi_to_sample(european, messi, all_players=players, bin_count=bin_count)


def compute_metric_comparison(
    players: Sequence[Player], metric_key: str
) -> dict[str, Any]:
    """Per-metric sample stats + comparison-player z-scores for a per-90 metric.

    Mean/std are computed over the European reference sample (comparison players
    such as Messi & Ronaldo excluded); the rank is over the full field. Players
    whose value for this metric is null (e.g. Ronaldo's key passes/dribbles) are
    excluded from every computation rather than fabricated. Returns rounded,
    design-ready numbers.
    """
    european = [p for p in players if is_reference_player(p)]
    messi = next((p for p in players if p.get("is_messi")), None)
    if not european or messi is None:
        raise ValueError("Need European sample and Messi record for comparison")

    values = [float(p[metric_key]) for p in european if p.get(metric_key) is not None]
    if not values:
        raise ValueError(f"No values for metric {metric_key!r}")
    arr = np.asarray(values, dtype=float)
    mean = float(np.mean(arr))
    std = float(np.std(arr, ddof=1)) if arr.size > 1 else 0.0

    all_values = [float(p[metric_key]) for p in players if p.get(metric_key) is not None]

    def _standing(player: Player) -> dict[str, Any] | None:
        if player.get(metric_key) is None:
            return None  # do NOT fabricate missing axes (e.g. Ronaldo's KP/drb)
        val = float(player[metric_key])
        z = (val - mean) / std if std > 0 else 0.0
        return {"value": _round3(val), "z": _round2(z), "rank": compute_rank(val, all_values)}

    messi_val = float(messi[metric_key]) if messi.get(metric_key) is not None else None
    messi_standing = _standing(messi)
    comparison = {p["player"]: _standing(p) for p in comparison_players(players)}

    return {
        "mean": _round3(mean),
        "std": _round3(std),
        "messi": _round3(messi_val) if messi_val is not None else None,
        "z": messi_standing["z"] if messi_standing else None,
        "messi_rank": messi_standing["rank"] if messi_standing else None,
        "sample_size": len(values),
        "field_size": len(all_values),
        "comparison_players": comparison,
    }


def rankings_top10(players: Sequence[Player]) -> list[dict[str, Any]]:
    ranked = sorted(players, key=lambda p: p["ga_per90"], reverse=True)
    return [
        {"rank": i + 1, "player": p["player"], "ga_per90": p["ga_per90"], "league": p.get("league", "")}
        for i, p in enumerate(ranked[:10])
    ]


# ============================================================================
# Statistical-rigor layer (audit fixes)
# ----------------------------------------------------------------------------
# Honest measures that sit ALONGSIDE the primary G+A/90 display metric. The raw
# normal-tail "1 in N" is kept but explicitly demoted to illustrative; empirical
# rank/percentile is the headline; selection-effect, bootstrap CI, model
# sensitivity (log-normal) and formal normality/outlier tests are added so the
# uncertainty is visible rather than hidden behind a single odds figure.
# ============================================================================


def one_in_n_from_z(z: float) -> float | None:
    """Illustrative '1 in N' implied by a standard-normal upper tail at z."""
    p = float(stats.norm.sf(z))
    return float(1.0 / p) if p > 0 else None


def prob_max_exceeds(z: float, n: int) -> float:
    """P(the maximum of n iid standard-normal draws >= z) = 1 - (1 - sf(z))**n.

    Models the selection effect: Messi is the *selected maximum* of the field,
    so the relevant question is how often the best of n elite players reaches
    his level, not how often a single random draw does.
    """
    p = float(stats.norm.sf(z))
    return float(1.0 - (1.0 - p) ** int(n))


def expected_max_z(n: int) -> float:
    """Blom approximation of E[max] of n iid standard normals: Phi^-1((n-0.375)/(n+0.25))."""
    n = int(n)
    return float(stats.norm.ppf((n - 0.375) / (n + 0.25)))


def bootstrap_z_ci(
    value: float,
    values: Sequence[float],
    *,
    n_boot: int = 10000,
    seed: int = 0,
    ci: float = 95.0,
) -> dict[str, Any]:
    """Bootstrap the sampling distribution of Messi's z-score and implied '1 in N'.

    Resamples the reference sample with replacement, recomputing (value - mean)/std
    each time. Returns the median and a (100-ci) two-sided interval for both z and
    the implied normal-tail '1 in N', exposing how unstable the single odds figure is.
    """
    arr = np.asarray(values, dtype=float)
    n = arr.size
    if n < 2:
        return {"z_median": 0.0, "z_lo": 0.0, "z_hi": 0.0, "n_boot": 0}
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(n_boot, n))
    samples = arr[idx]
    means = samples.mean(axis=1)
    stds = samples.std(axis=1, ddof=1)
    valid = stds > 0
    zs = (value - means[valid]) / stds[valid]
    lo_p = (100.0 - ci) / 2.0
    hi_p = 100.0 - lo_p
    z_median = float(np.median(zs))
    z_lo = float(np.percentile(zs, lo_p))
    z_hi = float(np.percentile(zs, hi_p))
    return {
        "z_median": _round2(z_median),
        "z_lo": _round2(z_lo),
        "z_hi": _round2(z_hi),
        "ci_pct": ci,
        # Lower z -> smaller N; higher z -> larger N.
        "one_in_n_median": _safe_round_int(one_in_n_from_z(z_median)),
        "one_in_n_lo": _safe_round_int(one_in_n_from_z(z_lo)),
        "one_in_n_hi": _safe_round_int(one_in_n_from_z(z_hi)),
        "n_boot": int(zs.size),
        "seed": seed,
    }


def _safe_round_int(value: float | None) -> int | None:
    if value is None or not np.isfinite(value):
        return None
    return int(round(value))


def tail_prob_lognormal(value: float, values: Sequence[float]) -> dict[str, Any]:
    """Upper-tail probability + implied '1 in N' under a LOG-normal fit.

    Goal-contribution rates are non-negative and right-leaning, so a log-normal is
    at least as defensible as a normal. Reporting normal vs log-normal side by side
    surfaces the large model-sensitivity swing in the headline '1 in N'.
    """
    arr = np.asarray(values, dtype=float)
    arr = arr[arr > 0]
    if arr.size < 2 or value <= 0:
        return {"tail_prob": None, "one_in_n": None, "z_log": None}
    logs = np.log(arr)
    mu = float(logs.mean())
    sigma = float(logs.std(ddof=1))
    if sigma <= 0:
        return {"tail_prob": None, "one_in_n": None, "z_log": None}
    z_log = (np.log(value) - mu) / sigma
    tail = float(stats.norm.sf(z_log))
    return {
        "tail_prob": tail,
        "one_in_n": _safe_round_int(1.0 / tail) if tail > 0 else None,
        "z_log": _round2(float(z_log)),
    }


def normality_tests(values: Sequence[float], alpha: float = 0.05) -> dict[str, Any]:
    """Shapiro-Wilk + Anderson-Darling on the sample.

    The hand-written 'right-skewed' assertion is replaced by formal tests: the
    elite sample actually passes normality, so the real problem is tail
    extrapolation + estimation error, not skew.
    """
    arr = np.asarray(values, dtype=float)
    sw_stat, sw_p = stats.shapiro(arr)
    ad = stats.anderson(arr, dist="norm")
    # Anderson-Darling critical value at the requested significance level.
    sig_levels = list(ad.significance_level)
    target = min(sig_levels, key=lambda s: abs(s - alpha * 100))
    crit = float(ad.critical_values[sig_levels.index(target)])
    return {
        "shapiro_wilk": {
            "statistic": _round3(float(sw_stat)),
            "p_value": _round3(float(sw_p)),
            "normal_at_alpha": bool(sw_p > alpha),
        },
        "anderson_darling": {
            "statistic": _round3(float(ad.statistic)),
            "critical_value": _round3(crit),
            "significance_level_pct": float(target),
            "normal_at_alpha": bool(float(ad.statistic) < crit),
        },
        "skewness": _round3(float(stats.skew(arr))),
        "kurtosis_excess": _round3(float(stats.kurtosis(arr))),
        "alpha": alpha,
    }


def grubbs_test(values: Sequence[float], alpha: float = 0.05) -> dict[str, Any]:
    """Two-sided Grubbs test for a single outlier (tests the extreme furthest from the mean)."""
    arr = np.asarray(values, dtype=float)
    n = arr.size
    mean = float(arr.mean())
    std = float(arr.std(ddof=1))
    if std <= 0 or n < 3:
        return {"G": None, "G_critical": None, "is_outlier": False, "n": int(n)}
    abs_dev = np.abs(arr - mean)
    g_idx = int(np.argmax(abs_dev))
    G = float(abs_dev[g_idx] / std)
    t = stats.t.ppf(1 - alpha / (2 * n), n - 2)
    g_crit = ((n - 1) / np.sqrt(n)) * np.sqrt(t**2 / (n - 2 + t**2))
    return {
        "G": _round3(G),
        "G_critical": _round3(float(g_crit)),
        "is_outlier": bool(G > g_crit),
        "extreme_value": _round3(float(arr[g_idx])),
        "alpha": alpha,
        "n": int(n),
    }


def generalized_esd_test(
    values: Sequence[float], *, max_outliers: int = 5, alpha: float = 0.05
) -> dict[str, Any]:
    """Generalized ESD (Rosner) test for up to ``max_outliers`` outliers."""
    arr = np.asarray(values, dtype=float).copy()
    n = arr.size
    work = arr.tolist()
    detected = 0
    details: list[dict[str, Any]] = []
    for i in range(1, max_outliers + 1):
        m = len(work)
        if m < 3:
            break
        a = np.asarray(work, dtype=float)
        mean = a.mean()
        std = a.std(ddof=1)
        if std <= 0:
            break
        dev = np.abs(a - mean)
        j = int(np.argmax(dev))
        R = float(dev[j] / std)
        p = 1 - alpha / (2 * (m - i + 1))
        t = stats.t.ppf(p, m - i - 1)
        lam = ((m - i) * t) / np.sqrt((m - i - 1 + t**2) * (m - i + 1))
        is_out = R > lam
        details.append(
            {"i": i, "value": _round3(float(a[j])), "R": _round3(R), "lambda": _round3(float(lam)), "outlier": bool(is_out)}
        )
        if is_out:
            detected = i
        work.pop(j)
    return {"n_outliers": detected, "max_tested": max_outliers, "alpha": alpha, "steps": details}


def tail_count_diagnostic(
    values: Sequence[float], ks: Sequence[int] = (2, 3, 4, 5, 6)
) -> dict[str, Any]:
    """Observed-vs-expected tail counts — the most intuitive fat-tail proof.

    Standardizes the pool within itself (z_i = (x_i - mean) / std) and, for each
    threshold k, compares how many members actually exceed kσ against how many a
    Gaussian of the same n would predict (n * Phi-bar(k)). Under normality you
    expect ~0 players beyond 4σ; a pool that nonetheless shows several beyond 3-4σ
    cannot be normal, so its σ-based "1 in N" odds are invalid.
    """
    arr = np.asarray(values, dtype=float)
    n = arr.size
    mean = float(arr.mean()) if n else 0.0
    std = float(arr.std(ddof=1)) if n > 1 else 0.0
    z = (arr - mean) / std if std > 0 else np.zeros_like(arr)

    bins: list[dict[str, Any]] = []
    fat_tailed = False
    for k in ks:
        expected = float(n * stats.norm.sf(k))
        observed = int((z > k).sum())
        # Excess in any >=3σ bin (and at least a couple of bodies) signals fat tails.
        if k >= 3 and observed >= 2 and observed > expected:
            fat_tailed = True
        bins.append(
            {
                "k": int(k),
                "expected_count_under_normal": round(expected, 5),
                "observed_count": observed,
            }
        )

    def _at(k: int) -> dict[str, Any]:
        return next((b for b in bins if b["k"] == k), {"expected_count_under_normal": 0.0, "observed_count": 0})

    b3, b4 = _at(3), _at(4)
    max_z = float(z.max()) if n else 0.0
    if fat_tailed:
        interpretation = (
            f"Observed {b4['observed_count']} player(s) beyond 4σ vs "
            f"{b4['expected_count_under_normal']:g} expected under normal, and "
            f"{b3['observed_count']} beyond 3σ vs {b3['expected_count_under_normal']:g} "
            f"expected (max observed {round(max_z, 2)}σ) → distribution is fat-tailed; "
            "σ-based '1 in N' odds are not valid for this pool."
        )
    else:
        interpretation = (
            f"Observed {b3['observed_count']} player(s) beyond 3σ vs "
            f"{b3['expected_count_under_normal']:g} expected (max observed "
            f"{round(max_z, 2)}σ) → tail counts are broadly consistent with a normal; "
            "the issue here is elite-sample distance + estimation error, not fat tails."
        )

    return {
        "n": int(n),
        "mean": _round3(mean),
        "std": _round3(std),
        "max_observed_z": _round2(max_z),
        "fat_tailed": bool(fat_tailed),
        "bins": bins,
        "interpretation": interpretation,
    }


def population_comparison_stats(
    pool_values: Sequence[float],
    value: float,
    *,
    n_boot: int = 10000,
    seed: int = 0,
) -> dict[str, Any]:
    """Stats for one comparison player against a reference POPULATION.

    Reuses the existing helpers (bootstrap CI, log-normal tail, max-of-N selection
    effect). The "field" for the empirical rank/percentile is the pool plus this
    single player, so the player is ranked strictly within the population it is
    being compared against. Returns empirical percentile + rank, z (with bootstrap
    CI), normal-tail "1 in N" vs log-normal "1 in N", and best-of-N P(max >= value).
    """
    arr = np.asarray(pool_values, dtype=float)
    n = int(arr.size)
    mean = float(arr.mean()) if n else 0.0
    std = float(arr.std(ddof=1)) if n > 1 else 0.0
    z = (value - mean) / std if std > 0 else 0.0
    raw_tail = float(stats.norm.sf(z))

    field = np.append(arr, value)
    emp_rank = int((field > value).sum()) + 1
    emp_pct = float((field <= value).mean() * 100)

    boot = bootstrap_z_ci(value, arr, n_boot=n_boot, seed=seed)
    lognorm = tail_prob_lognormal(value, arr)
    pmax = prob_max_exceeds(z, n)

    return {
        "value": _round3(value),
        "empirical_rank": emp_rank,
        "field_size": int(field.size),
        "empirical_percentile": _round2(emp_pct),
        "z_score": _round2(z),
        "z_ci_95": [boot["z_lo"], boot["z_hi"]],
        "normal_tail_prob": raw_tail,
        "normal_one_in_n": _safe_round_int(1.0 / raw_tail) if raw_tail > 0 else None,
        "lognormal_tail_prob": lognorm["tail_prob"],
        "lognormal_one_in_n": lognorm["one_in_n"],
        "best_of_n": {
            "n": n,
            "expected_max_z": _round2(expected_max_z(n)) if n else None,
            "prob_max_exceeds": pmax,
            "one_in_n": _safe_round_int(1.0 / pmax) if pmax > 0 else None,
        },
        "bootstrap": boot,
    }


def build_reference_population(
    label: str,
    description: str,
    pool_values: Sequence[float],
    comparison_records: Sequence[Player],
    *,
    n_boot: int = 10000,
    seed: int = 0,
) -> dict[str, Any]:
    """Assemble one labelled reference-population block.

    Bundles the pool's descriptive stats, per-comparison-player stats (Messi,
    Ronaldo, ...) and a pool-level ``statistical_rigor`` sub-block carrying the
    formal normality/outlier tests plus the observed-vs-expected tail diagnostic.
    """
    stats_obj = compute_sample_stats(pool_values)
    players = {
        rec["player"]: population_comparison_stats(
            pool_values, float(rec["ga_per90"]), n_boot=n_boot, seed=seed
        )
        for rec in comparison_records
    }
    return {
        "label": label,
        "description": description,
        "n": stats_obj.count,
        "mean": stats_obj.mean,
        "std": stats_obj.std,
        "min": stats_obj.min,
        "max": stats_obj.max,
        "median": stats_obj.median,
        "comparison_players": players,
        "statistical_rigor": {
            "normality": normality_tests(pool_values),
            "grubbs": grubbs_test(pool_values),
            "generalized_esd": generalized_esd_test(pool_values),
            "tail_count_diagnostic": tail_count_diagnostic(pool_values),
        },
    }


def league_adjusted_comparison(
    value: float,
    league: str | None,
    european_values: Sequence[float],
    multipliers: dict[str, float] | None,
) -> dict[str, Any]:
    """League-strength sensitivity row (ASSUMPTION, not headline).

    Scales a cross-league rate by a configurable multiplier, then recomputes z
    and the empirical percentile of the adjusted value within the reference field.
    """
    multipliers = multipliers or {}
    default = float(multipliers.get("default", 1.0))
    mult = float(multipliers.get(league, default)) if league else default
    arr = np.asarray(european_values, dtype=float)
    mean = float(arr.mean())
    std = float(arr.std(ddof=1)) if arr.size > 1 else 0.0
    adj = value * mult
    z = (adj - mean) / std if std > 0 else 0.0
    pct = float((arr <= adj).mean() * 100)
    return {
        "league": league,
        "multiplier": mult,
        "adjusted_value": _round3(adj),
        "adjusted_z": _round2(z),
        "adjusted_empirical_percentile": _round2(pct),
        "note": "Assumption-based league-strength sensitivity, not a like-for-like figure.",
    }


def statistical_rigor_report(
    european_values: Sequence[float],
    value: float,
    *,
    field_values: Sequence[float] | None = None,
    n: int | None = None,
    league: str | None = None,
    league_multipliers: dict[str, float] | None = None,
    n_boot: int = 10000,
    seed: int = 0,
) -> dict[str, Any]:
    """Bundle every audit fix for one highlighted player vs the reference sample."""
    arr = np.asarray(european_values, dtype=float)
    n_ref = n if n is not None else int(arr.size)
    mean = float(arr.mean())
    std = float(arr.std(ddof=1)) if arr.size > 1 else 0.0
    z = (value - mean) / std if std > 0 else 0.0
    raw_tail = float(stats.norm.sf(z))

    field = np.asarray(field_values if field_values is not None else list(arr) + [value], dtype=float)
    emp_rank = int((field > value).sum()) + 1
    emp_pct = float((field <= value).mean() * 100)

    boot = bootstrap_z_ci(value, arr, n_boot=n_boot, seed=seed)
    lognorm = tail_prob_lognormal(value, arr)
    pmax = prob_max_exceeds(z, n_ref)
    emax = expected_max_z(n_ref)

    return {
        "value": _round3(value),
        "reference_n": n_ref,
        "reference_mean": _round3(mean),
        "reference_std": _round3(std),
        # ---- HEADLINE (empirical, data-driven) ----
        "headline": {
            "empirical_rank": emp_rank,
            "field_size": int(field.size),
            "empirical_percentile": _round2(emp_pct),
            "z_score": _round2(z),
            "z_ci_95": [boot["z_lo"], boot["z_hi"]],
            "statement": (
                f"#{emp_rank} of {int(field.size)}; "
                f"~{_round2(z)}sigma above an elite-sample mean (not a population)."
            ),
        },
        # ---- Selection effect / max-of-N ----
        "selection_effect": {
            "expected_max_z": _round2(emax),
            "prob_best_of_field_exceeds": pmax,
            "one_in_n_best_of_field": _safe_round_int(1.0 / pmax) if pmax > 0 else None,
            "note": (
                "Messi is the selected maximum of the field; P(best of n elite "
                "players >= his level) is far larger than the single-draw tail."
            ),
        },
        # ---- Model sensitivity (illustrative only) ----
        "illustrative_tail": {
            "normal_tail_prob": raw_tail,
            "normal_one_in_n": _safe_round_int(1.0 / raw_tail) if raw_tail > 0 else None,
            "lognormal_tail_prob": lognorm["tail_prob"],
            "lognormal_one_in_n": lognorm["one_in_n"],
            "note": (
                "Single 'odds' figures are unreliable. Normal vs log-normal models "
                "swing the '1 in N' by orders of magnitude; treat as illustrative."
            ),
        },
        # ---- Bootstrap CI on z and '1 in N' ----
        "bootstrap": boot,
        # ---- Formal tests on the reference sample ----
        "normality": normality_tests(european_values),
        "grubbs": grubbs_test(european_values),
        "generalized_esd": generalized_esd_test(european_values),
        # ---- League-strength sensitivity (assumption) ----
        "league_adjusted": league_adjusted_comparison(
            value, league, european_values, league_multipliers
        ),
    }


def npxg_xag_availability(records: Sequence[Player]) -> dict[str, Any]:
    """Report whether npxG+xAG is usable as a secondary metric.

    The cached 2024/25 Big 5 standard/shooting tables expose NO expected-goals
    columns to scrapers (xG/npxG absent; passing's xG-assist cells served blank),
    so npxg_xag_per90 cannot be computed for the Europeans. We surface the gap
    honestly rather than block or fabricate.
    """
    with_values = [r for r in records if r.get("npxg_xag_per90") is not None]
    available = len(with_values) > 0
    return {
        "available": available,
        "players_with_value": len(with_values),
        "note": (
            "npxG+xAG/90 would be a more stable secondary metric than raw G+A/90, "
            "but FBref serves the expected-goals columns blank to scrapers for the "
            "cached 2024/25 standard/shooting tables (and the Saudi/MLS seeds have "
            "no xG family), so it is unavailable for this dataset."
        ),
    }
