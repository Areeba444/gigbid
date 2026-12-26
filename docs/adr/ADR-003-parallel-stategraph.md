# ADR 003: Hand-Built LangGraph StateGraph with Parallel Analysis & Interrupts

## Status: Accepted, implementation incomplete

## Context:
Sequential ReAct prompting creates high token overhead and causes reasoning drift on long job posts. Furthermore, automated proposal submission violates platform policy and risks user funds (Connects).

## Decision:
1. Implemented a hand-built LangGraph StateGraph where `Job Analyst`, `Risk Assessor`, and `Fit Matcher` execute in parallel.
2. Synchronized parallel outputs at a barrier `Bid Decision` node.
3. Implemented durable `interrupt()` at the `approval_gate` before any proposal submission or Connects spend.

## Consequences:
- Parallel analysis should reduce latency, but this has not been measured.
- The compiled graph currently fails when the three parallel nodes all write `step_count`.
- Checkpoints are in memory only, so pending approvals do not survive a restart.
- The reject path must be fixed before the graph is used for real submissions.
