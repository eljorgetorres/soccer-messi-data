from __future__ import annotations

import os
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def project_root() -> Path:
    return PROJECT_ROOT


def load_yaml(path: Path | str) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def ensure_soccerdata_dir(cache_dir: Path | str | None = None) -> Path:
    root = project_root()
    cache = Path(cache_dir) if cache_dir else root / "soccerdata_cache"
    cache = cache if cache.is_absolute() else root / cache
    cache.mkdir(parents=True, exist_ok=True)
    (cache / "config").mkdir(parents=True, exist_ok=True)
    os.environ["SOCCERDATA_DIR"] = str(cache)
    return cache


def load_settings() -> dict:
    return load_yaml(project_root() / "config" / "settings.yaml")


def load_players_config() -> dict:
    return load_yaml(project_root() / "config" / "players.yaml")


def load_extra_metrics_seed(settings: dict | None = None) -> dict[str, dict]:
    """Load seeded per-90 metrics keyed by player name.

    Returns an empty dict if no seed is configured/present.
    """
    settings = settings or load_settings()
    rel = settings.get("extra_metrics_seed")
    if not rel:
        return {}
    path = project_root() / rel
    if not path.exists():
        return {}
    data = load_yaml(path) or {}
    return {entry["name"]: entry for entry in data.get("players", [])}
