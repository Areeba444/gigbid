"""Ask Gemini for reference answers on the 60 test jobs: should they bid, and which projects help?

These are a model's opinions, not the truth. Results based on them must say "agrees with Gemini".
Gemini sees the whole portfolio and none of the system's output, and no Groq model takes part.

Usage: python evals/runners/reference_labels.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from agent.handoffs import ReferenceLabel
from agent.llm_client import LLMError, complete
from agent.nodes.common import quote_untrusted
from evals.common import (
    REFERENCE_LABELS,
    budget_text,
    full_record,
    load_dataset,
    prepare,
    record_text,
)


def main() -> int:
    prepare()
    labels = []
    for job in load_dataset("jobs_v2.json"):
        if job["split"] != "test":
            continue
        persona_id = job["target_persona"]
        content = "\n\n".join([quote_untrusted(job), budget_text(job), record_text(persona_id)])
        try:
            answer, _ = complete("reference", content, ReferenceLabel, max_tokens=4000)
        except LLMError as error:
            print(f"Stopped after {len(labels)} jobs. Run again to continue: {error}")
            return 1
        known = {item["chunk_id"] for item in full_record(persona_id)}
        useful = [i for i in (raw.strip("[] ") for raw in answer.useful_projects) if i in known]
        labels.append(
            {"job_id": job["job_id"], "bid": answer.bid, "evidence_ids": useful[:3], "reason": answer.reason}
        )
    REFERENCE_LABELS.write_text(
        json.dumps(labels, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"{len(labels)} jobs, {sum(label['bid'] for label in labels)} worth a bid, "
          f"{sum(bool(label['evidence_ids']) for label in labels)} with useful projects")
    return 0


if __name__ == "__main__":
    sys.exit(main())
