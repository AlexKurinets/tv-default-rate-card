from __future__ import annotations

import hashlib
import os
from pathlib import Path

import yaml

ROOT = Path(os.environ.get("RATECARD_HOME", Path(__file__).resolve().parents[2]))
CONFIG = ROOT / "config" / "rate_card.yaml"
SQL = ROOT / "sql"


def load(path: Path = CONFIG) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def config_hash(path: Path = CONFIG) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]
