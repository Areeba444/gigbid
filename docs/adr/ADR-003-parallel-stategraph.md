# ADR 003: A fixed graph with a human approval step

**Status:** accepted, implemented

**Decision.** A hand-built LangGraph graph with fixed steps, not one agent choosing its own tools.

**Why.** The order of work never changes, so letting a model choose it adds cost and new ways to fail.
Fixed steps also let approval and compliance be code that no prompt can skip, and let a stopped run
resume at the step that failed.

**Trade-off.** Up to six model calls for one draft, more if it is revised. Whether that beats a single
prompt is an open question that `evals/runners/decision_eval.py` is built to answer.
