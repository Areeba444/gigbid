"""Freelancer profiles used for matching, pricing and drafting."""
import json
from functools import lru_cache
from typing import Any

from agent.config import ROOT

PERSONAS_DIR = ROOT / "data" / "personas"


@lru_cache
def load_persona(persona_id: str) -> dict[str, Any]:
    available = {path.name: path for path in PERSONAS_DIR.iterdir() if path.is_dir()}
    if persona_id not in available:  # also blocks path tricks such as "../"
        raise KeyError(f"Unknown persona: {persona_id}")
    return json.loads((available[persona_id] / "persona.json").read_text(encoding="utf-8"))
