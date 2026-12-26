"""Build `jobs.html`, a self-contained page for labelling jobs by hand.

It shows no model output, so labels stay independent of the system being tested. The first
40 jobs are balanced across personas and splits; labelling only those is a valid first batch.

Usage: python evals/labelling/build_page.py
Then open evals/labelling/jobs.html and save the download as evals/datasets/job_labels.json.
"""
import json
import sys
from itertools import zip_longest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from agent.personas import PERSONAS_DIR, load_persona  # noqa: E402

HERE = Path(__file__).parent


def interleave(jobs: list[dict]) -> list[dict]:
    """Take turns between every (persona, split) group so any prefix is balanced."""
    groups: dict[tuple, list[dict]] = {}
    for job in jobs:
        groups.setdefault((job["target_persona"], job["split"]), []).append(job)
    rounds = zip_longest(*(groups[key] for key in sorted(groups)))
    return [job for turn in rounds for job in turn if job]


def main() -> None:
    jobs = json.loads((ROOT / "evals" / "datasets" / "jobs_v2.json").read_text(encoding="utf-8"))
    personas = {}
    for persona_id in {job["target_persona"] for job in jobs}:
        cases = json.loads((PERSONAS_DIR / persona_id / "case_studies.json").read_text(encoding="utf-8"))
        personas[persona_id] = {**load_persona(persona_id), "cases": cases}
    shown = [{key: value for key, value in job.items() if key != "split"} for job in interleave(jobs)]
    data = json.dumps({"jobs": shown, "personas": personas}, ensure_ascii=False).replace("</", "<\\/")
    page = (HERE / "template.html").read_text(encoding="utf-8").replace("/*DATA*/", data)
    (HERE / "jobs.html").write_text(page, encoding="utf-8")
    print(f"Wrote {HERE / 'jobs.html'} with {len(jobs)} jobs")


if __name__ == "__main__":
    main()
