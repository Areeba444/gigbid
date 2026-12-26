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


def labelled_jobs(split: str) -> list[dict[str, Any]]:
    """Jobs from one split, joined with the hand labels. Jobs without a label are left out."""
    path = DATASETS / "job_labels.json"
    if not path.exists():
        sys.exit(
            "No labels yet. Label jobs in evals/labelling/jobs.html, then save the download as "
            "evals/datasets/job_labels.json."
        )
    labels = {label["job_id"]: label for label in json.loads(path.read_text(encoding="utf-8"))}
    return [
        {**job, "label": labels[job["job_id"]]}
        for job in load_dataset("jobs_v2.json")
        if job["split"] == split and job["job_id"] in labels
    ]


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
