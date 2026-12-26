"""Shared helpers for the evaluation runners."""
import json
import math
import os
import random
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DATASETS = ROOT / "evals" / "datasets"
RESULTS = ROOT / "evals" / "results"
REFERENCE_LABELS = DATASETS / "reference_labels.json"

sys.path.insert(0, str(ROOT))

from agent.nodes.common import format_evidence, format_profile
from agent.personas import load_persona
from rag.retriever import get_retriever


def prepare() -> None:
    """Load API keys and cache every model reply, so a stopped run resumes where it left off."""
    from agent.config import load_env_file

    load_env_file()
    os.environ.setdefault("LLM_CACHE_DIR", str(ROOT / "evals" / ".cache"))
    sys.stdout.reconfigure(encoding="utf-8")


def load_dataset(name: str) -> list[dict[str, Any]]:
    return json.loads((DATASETS / name).read_text(encoding="utf-8"))


def wilson(successes: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """95% interval for a proportion. Unlike the simple formula it stays honest near 0% and 100%."""
    if not total:
        return 0.0, 1.0
    rate = successes / total
    centre = rate + z * z / (2 * total)
    margin = z * math.sqrt(rate * (1 - rate) / total + z * z / (4 * total * total))
    scale = 1 + z * z / total
    return max(0.0, (centre - margin) / scale), min(1.0, (centre + margin) / scale)


def rate_row(label: str, successes: int, total: int) -> dict[str, Any]:
    low, high = wilson(successes, total)
    return {
        "label": label,
        "value": f"{successes} of {total}",
        "note": f"95% interval {low:.0%} to {high:.0%}",
        "rate": round(successes / total, 4) if total else None,
        "interval": [round(low, 4), round(high, 4)],
    }


def write_result(name: str, experiment: str, summary: list[dict[str, Any]], **details: Any) -> None:
    content = {
        "experiment": experiment,
        "measured_at": datetime.now(UTC).strftime("%Y-%m-%d"),
        "summary": summary,
        **details,
    }
    path = RESULTS / f"{name}.json"
    path.write_text(json.dumps(content, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for row in summary:
        print(f"{row['label']}: {row['value']} ({row.get('note', '')})")


def labelled_jobs() -> list[dict[str, Any]]:
    """The test jobs, taking turns between freelancers, each with Gemini's reference answer."""
    if not REFERENCE_LABELS.exists():
        sys.exit("No reference answers yet. Run: python evals/runners/reference_labels.py")
    labels = {label["job_id"]: label for label in load_dataset(REFERENCE_LABELS.name)}
    return [{**job, "label": labels[job["job_id"]]} for job in test_jobs()]


def test_jobs(per_freelancer: int | None = None) -> list[dict[str, Any]]:
    """Held-out jobs in turns between freelancers, so any first part of the list is balanced."""
    groups: dict[str, list[dict]] = {}
    for job in load_dataset("jobs_v2.json"):
        if job["split"] == "test":
            groups.setdefault(job["target_persona"], []).append(job)
    turns = zip(*(groups[name][:per_freelancer] for name in sorted(groups)), strict=True)
    return [job for turn in turns for job in turn]


def full_record(persona_id: str) -> list[dict[str, Any]]:
    """Every past project of a freelancer."""
    return [chunk.to_dict() for chunk in get_retriever("v0_naive", persona_id, True).chunks]


def record_text(persona_id: str) -> str:
    persona = load_persona(persona_id)
    return "\n\n".join(
        [
            "FREELANCER'S COMPLETE RECORD\n" + format_profile(persona),
            minimum_text(persona),
            format_evidence(full_record(persona_id)),
        ]
    )


def minimum_text(persona: dict[str, Any]) -> str:
    return (
        f"FREELANCER'S MINIMUM: ${persona['hourly_rate_usd']} per hour or "
        f"${persona['minimum_project_budget_usd']} per project"
    )


def budget_text(job: dict[str, Any]) -> str:
    unit = "per hour" if job["is_hourly"] else "for the project"
    return f"BUDGET: up to ${job['budget']['max']} {unit}"


def paired_p_value(only_first: int, only_second: int) -> float:
    """Exact McNemar test: how surprising is this split of disagreements if both are equally good?"""
    total, smaller = only_first + only_second, min(only_first, only_second)
    if not total:
        return 1.0
    return min(1.0, 2 * sum(math.comb(total, i) for i in range(smaller + 1)) / 2**total)


def bootstrap_mean(values: list[float], rounds: int = 5000) -> tuple[float, float]:
    """95% interval for a mean, by resampling. The seed is fixed so results repeat."""
    rng = random.Random(0)
    means = sorted(sum(rng.choices(values, k=len(values))) / len(values) for _ in range(rounds))
    return means[int(0.025 * rounds)], means[int(0.975 * rounds)]
