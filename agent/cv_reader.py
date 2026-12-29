"""Turns pasted CV text into profile fields for the person to check."""
import re
from typing import Any

from agent.handoffs import CvFacts
from agent.llm_client import complete
from agent.personas import without_repeats


def numbers_in(text: str) -> set[str]:
    return {number.replace(",", "") for number in re.findall(r"\d+(?:[.,]\d+)*", text)}


def read_cv(cv: str) -> dict[str, Any]:
    """Return suggested fields, plus a warning for each number the CV does not contain.

    Saved projects become the evidence claims are checked against, so an invented number here
    would later pass as proof. Code looks for that instead of trusting the model.
    """
    marked = "<<<CV>>>\n" + cv.replace("<<<", "").replace(">>>", "") + "\n<<<END_CV>>>"
    facts, _ = complete("cv_reader", marked, CvFacts, max_tokens=3500)

    def known(skills: list[str], limit: int) -> list[str]:
        found = [skill.strip()[:50] for skill in skills if skill.strip().casefold() in cv.casefold()]
        return without_repeats([skill for skill in found if skill])[:limit]

    warnings, projects = [], []
    in_cv = numbers_in(cv)
    for project in facts.projects[:20]:
        fields = [project.title, project.description, project.result]
        if new := numbers_in(" ".join(fields)) - in_cv:
            warnings.append(f"{project.title}: {', '.join(sorted(new))} is not in your CV.")
        projects.append(
            {
                "title": project.title.strip()[:120],
                "description": project.description.strip()[:1200],
                "result": project.result.strip()[:300],
                "skills": known(project.skills, 15),
            }
        )
    if new := numbers_in(f"{facts.headline} {facts.bio}") - in_cv:
        warnings.append(f"Summary: {', '.join(sorted(new))} is not in your CV.")
    return {
        "profile": {
            "display_name": facts.display_name.strip()[:80],
            "headline": facts.headline.strip()[:120],
            "bio": facts.bio.strip()[:1500],
            "skills": known(facts.skills, 30),
            "projects": projects,
        },
        "warnings": warnings,
    }
