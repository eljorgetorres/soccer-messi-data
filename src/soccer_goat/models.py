from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, TypedDict


class Player(TypedDict, total=False):
    player: str
    team: str
    league: str
    season: str
    nation: str
    position: str
    matches: int
    minutes: float
    goals: float
    assists: float
    ga_total: float
    g_per90: float
    a_per90: float
    ga_per90: float
    sh_per90: float
    kp_per90: float
    drb_per90: float
    npxg_xag_per90: float
    data_source: str
    extra_metrics_source: str
    is_messi: bool
    is_outlier: bool
    is_comparison: bool
    radar_complete: bool
    comparability_note: str


class PlayersPayload(TypedDict):
    generated_at: str
    player_count: int
    missing_players: list[str]
    players: list[Player]


class AnalysisPayload(TypedDict, total=False):
    generated_at: str
    sample_size: int
    reference_sample_size: int
    total_players: int
    european_mean_ga_per90: float
    european_std_ga_per90: float
    messi_ga_per90: float
    messi_z_score: float
    messi_rank: int
    empirical_percentile: float
    model_percentile_normal: float
    probability_exceeding_messi: float
    one_in_n_observation: int | None
    headline: dict[str, Any]
    comparison_players: list[dict[str, Any]]
    statistical_rigor: dict[str, Any]
    reference_populations: dict[str, Any]
    secondary_metrics: dict[str, Any]
    distribution: dict[str, Any]
    methodology: dict[str, Any]
    rankings_top10: list[dict[str, Any]]


@dataclass(frozen=True)
class SampleStats:
    count: int
    mean: float
    std: float
    min: float
    max: float
    p10: float
    p25: float
    median: float
    p75: float
    p90: float

    def to_dict(self) -> dict[str, float | int]:
        return asdict(self)


@dataclass(frozen=True)
class Distribution:
    min: float
    p25: float
    median: float
    p75: float
    max: float
    cluster_range: tuple[float, float]
    bins: list[dict[str, float | int]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "min": self.min,
            "p25": self.p25,
            "median": self.median,
            "p75": self.p75,
            "max": self.max,
            "cluster_range": list(self.cluster_range),
            "bins": self.bins,
        }


@dataclass(frozen=True)
class MessiComparison:
    sample_size: int
    total_players: int
    european_mean_ga_per90: float
    european_std_ga_per90: float
    messi_ga_per90: float
    messi_z_score: float
    messi_rank: int
    empirical_percentile: float
    model_percentile_normal: float
    probability_exceeding_messi: float
    one_in_n_observation: int | None
    sample_stats: SampleStats
    distribution: Distribution

    def to_dict(self) -> dict[str, Any]:
        return {
            "sample_size": self.sample_size,
            "total_players": self.total_players,
            "european_mean_ga_per90": self.european_mean_ga_per90,
            "european_std_ga_per90": self.european_std_ga_per90,
            "messi_ga_per90": self.messi_ga_per90,
            "messi_z_score": self.messi_z_score,
            "messi_rank": self.messi_rank,
            "empirical_percentile": self.empirical_percentile,
            "model_percentile_normal": self.model_percentile_normal,
            "probability_exceeding_messi": self.probability_exceeding_messi,
            "one_in_n_observation": self.one_in_n_observation,
            "sample_stats": self.sample_stats.to_dict(),
            "distribution": self.distribution.to_dict(),
        }
