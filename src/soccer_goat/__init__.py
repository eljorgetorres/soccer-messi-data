"""Soccer GOAT data pipeline — Messi z-score analysis."""

from __future__ import annotations

import os
from pathlib import Path

# Must set before any soccerdata import (logging writes outside project otherwise)
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("SOCCERDATA_DIR", str(_PROJECT_ROOT / "soccerdata_cache"))

__version__ = "0.1.0"
