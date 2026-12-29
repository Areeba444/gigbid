"""Freelancer profiles used for matching, pricing and drafting: three samples, or the visitor's own."""
import json
from functools import lru_cache
from typing import Annotated, Any

from pydantic import BaseModel, Field, StringConstraints, field_validator

from agent.config import ROOT

PERSONAS_DIR = ROOT / "data" / "personas"
OWN = "own"  # the persona ID of a visitor's own profile


def text(low: int, high: int) -> Any:
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=low, max_length=high)]


def without_repeats(skills: list[str]) -> list[str]:
    first = {}
    for skill in skills:
        first.setdefault(skill.casefold(), skill)
    return list(first.values())


class Project(BaseModel):
    title: text(3, 120)
    description: text(20, 1200)
    result: text(0, 300) = ""
    skills: list[text(1, 50)] = Field(default_factory=list, max_length=15)

    _unique = field_validator("skills")(without_repeats)


class Profile(BaseModel):
    """A visitor's own profile. The field names match the sample personas."""

    display_name: text(2, 80)
    headline: text(3, 120)
    bio: text(0, 1500) = ""
    skills: list[text(1, 50)] = Field(min_length=1, max_length=30)
    hourly_rate_usd: float = Field(gt=0, le=1000)
    minimum_project_budget_usd: float = Field(gt=0, le=100_000)
    projects: list[Project] = Field(min_length=1, max_length=20)

    _unique = field_validator("skills")(without_repeats)


@lru_cache
def load_persona(persona_id: str) -> dict[str, Any]:
    available = {path.name: path for path in PERSONAS_DIR.iterdir() if path.is_dir()}
    if persona_id not in available:  # also blocks path tricks such as "../"
        raise KeyError(f"Unknown persona: {persona_id}")
    return json.loads((available[persona_id] / "persona.json").read_text(encoding="utf-8"))


def persona_of(state: dict[str, Any]) -> dict[str, Any]:
    """The run's own copy of a visitor's profile, or the sample it names.

    A copy means that editing a profile never changes the facts behind a run in progress.
    """
    return state.get("profile") or load_persona(state["persona_id"])
