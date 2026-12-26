"""Project settings: `agent/config.yaml` plus environment variables from `.env`."""
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]


def load_env_file(path: Path = ROOT / ".env") -> None:
    """Load KEY=VALUE lines into the environment. Variables already set win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        key, separator, value = line.strip().partition("=")
        if separator and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("'\""))


@lru_cache
def settings() -> dict[str, Any]:
    return yaml.safe_load((ROOT / "agent" / "config.yaml").read_text(encoding="utf-8"))


@lru_cache
def load_prompt(name: str) -> str:
    return (ROOT / "agent" / "prompts" / f"{name}.md").read_text(encoding="utf-8")
