# ADR 003: A fixed graph with a human approval step

**Status:** accepted, implemented

**Decision.** A hand-built LangGraph graph with fixed steps, not one agent choosing its own tools.

**Why.** The order of work never changes, so letting a model choose it adds cost and new ways to fail.
Fixed steps also let approval and compliance be code that no prompt can skip, and let a stopped run
resume at the step that failed.

**Trade-off.** Up to six model calls for one draft, more if it is revised. Against a single
prompt, the judge found no unsupported claims in more letters (21 of 21, against 17; it missed at least one), but bid decisions agreed
with Gemini less often (20 of 30, against 25). Neither gap is statistically clear. The writing checks stay;
the decision step is the next thing to improve, using development jobs only.
