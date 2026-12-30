"""How well does the CV reader turn a CV into profile projects?

Each invented CV lists the work it contains, so code can check the answer without a judge. Work the
reader drops can never be used as evidence, which makes the agent turn down jobs the person can do.

The model answers differently each time, so every CV is read three times and a piece of work
counts only if it survived all three.

Usage: python evals/runners/cv_eval.py dev|test
Change the prompt using dev only, then run test once.
"""
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from agent.config import settings
from agent.cv_reader import read_cv
from agent.llm_client import LLMError
from evals.common import load_dataset, prepare, rate_row, write_result

READINGS = 3
KEPT = ("found", "tool_kept", "figure_kept", "team_kept")
SHARED = re.compile(
    r"\b(team|group|together|collaborat\w+|colleagues?|classmates?|with (\w+ ){0,3}(student|architects|consultant))\b",
    re.IGNORECASE,
)

GENDERED = re.compile(r"\b(he|she|him|her|his|hers|himself|herself)\b", re.IGNORECASE)


def project_text(project: dict[str, Any]) -> str:
    return " ".join([project["title"], project["description"], project["result"], *project["skills"]])


def guesses_gender(profile: dict[str, Any]) -> bool:
    """None of the CVs state pronouns, so "he" or "she" can only be a guess from the name."""
    written = [profile["headline"], profile["bio"], *map(project_text, profile["projects"])]
    return bool(GENDERED.search(" ".join(written)))


def mentions(text: str, wanted: str) -> bool:
    """Whole words only, so "4" is not found in "48,000". Commas in numbers do not matter."""
    text, wanted = (value.replace(",", "").casefold() for value in (text, wanted))
    return bool(re.search(rf"(?<!\w){re.escape(wanted)}(?!\d)", text))


def check(cv: dict[str, Any], result: dict[str, Any]) -> list[dict[str, Any]]:
    """Look for each piece of work in a project of its own."""
    left = [project_text(project) for project in result["profile"]["projects"]]
    rows = []
    for work in cv["work"]:
        text = next((text for text in left if any(mentions(text, marker) for marker in work["markers"])), None)
        if text is not None:
            left.remove(text)
        rows.append(
            {
                "cv_id": cv["cv_id"],
                **work,
                "found": text is not None,
                "tool_kept": bool(text and mentions(text, work["tool"])),
                "figure_kept": bool(text and work["figure"] and mentions(text, work["figure"])),
                "team_kept": bool(text and work["team"] and SHARED.search(text)),
            }
        )
    return rows


def main() -> int:
    split = sys.argv[1] if len(sys.argv) > 1 else ""
    if split not in ("dev", "test"):
        sys.exit(__doc__)
    prepare()
    cvs = [cv for cv in load_dataset("cvs.json") if cv["split"] == split]
    cache = Path(os.environ["LLM_CACHE_DIR"])
    readings = []
    for number in range(READINGS):
        os.environ["LLM_CACHE_DIR"] = str(cache / f"cv-reading-{number + 1}")
        try:
            with ThreadPoolExecutor(2) as pool:
                readings.append(list(pool.map(read_cv, [cv["text"] for cv in cvs])))
        except LLMError as error:
            print(f"Stopped in reading {number + 1}. Run again to continue: {error}")
            return 1
    rows, leaks, invented, contacts = [], set(), set(), 0
    gendered = sum(guesses_gender(result["profile"]) for reading in readings for result in reading)
    for cv, *results in zip(cvs, *readings, strict=True):
        for result in results:
            invented |= set(result["warnings"])
            leaks |= {detail for detail in cv["contacts"] if detail in str(result["profile"])}
        rows += [
            {**same[0], **{key: all(row[key] for row in same) for key in KEPT}}
            for same in zip(*(check(cv, result) for result in results), strict=True)
        ]
        contacts += len(cv["contacts"])
    for row in rows:
        expected = {"found", "tool_kept"} | ({"figure_kept"} if row["figure"] else set())
        expected |= {"team_kept"} if row["team"] else set()
        if lost := [key for key in KEPT if key in expected and not row[key]]:
            print("LOST", row["cv_id"], row["markers"][0], lost)
    print("INVENTED NUMBERS", invented, "LEAKS", leaks)

    figures, team = [row for row in rows if row["figure"]], [row for row in rows if row["team"]]
    jobs = [row for row in rows if row["is_job"]]
    summary = [
        rate_row("Jobs and projects found", sum(row["found"] for row in rows), len(rows)),
        rate_row("Paid jobs found", sum(row["found"] for row in jobs), len(jobs)),
        rate_row("Main tool kept with the right project", sum(row["tool_kept"] for row in rows), len(rows)),
        rate_row("Key figures kept", sum(row["figure_kept"] for row in figures), len(figures)),
        rate_row("Shared work still described as shared", sum(row["team_kept"] for row in team), len(team)),
        rate_row("Contact details copied into the profile", len(leaks), contacts),
        rate_row("Readings that guess he or she", gendered, READINGS * len(cvs)),
    ]
    if split == "test":
        write_result(
            "cv_reader",
            f"Reading a CV into a profile ({len(cvs)} test CVs)",
            summary,
            model=settings()["llm"]["nodes"]["cv_reader"]["model"],
            limits="An AI assistant invented the CVs. They are short, in English and pasted as clean text, "
            "so real ones may do worse.",
            readings=READINGS,
            invented_numbers=sorted(invented),
            work=rows,
        )
    else:
        for row in summary:
            print(f"{row['label']}: {row['value']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
