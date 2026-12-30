# Architecture

## The bid graph

```mermaid
flowchart TD
    Scout[Scout: load the job] --> Analyst[Analyst: read requirements]
    Scout --> Risk[Risk: scams and AI manipulation]
    Analyst --> Fit[Fit: match past projects]
    Risk --> Decision{Decision}
    Fit --> Decision
    Decision -- skip or borderline --> End([End])
    End -. "person overrules, if safe" .-> Pricing
    Decision -- bid --> Pricing[Pricing] --> Writer[Writer]
    Writer --> Verifier[Verifier: check each claim] --> Critic{Critic}
    Critic -- revise, at most twice --> Writer
    Critic -- ready --> Compliance[Compliance]
    Compliance --> Gate{{Person approves, edits or rejects}}
    Gate -- edit --> Compliance
    Gate -- reject --> End
    Gate -- approve --> Submit[Submission] --> End
```

Risk runs in parallel with analysis and matching. Matching waits for the analyst, because real
posts have no reliable skill list.

| Step | Model or code | Why |
| :--- | :--- | :--- |
| Analyst, Risk, Fit | small model (`gpt-oss-20b`) | Reading and classifying short text |
| Decision, Pricing, Compliance | code | Rules must be explainable and testable |
| Writer | `gpt-oss-20b` | Drafting |
| Verifier, Critic | larger model (`gpt-oss-120b`) | A different model from the writer checks its work |

Models are set in `agent/config.yaml`. Every call goes through `agent/llm_client.py`, which
requires output that matches a schema, retries temporary failures and records tokens and cost.

## Where trust ends

Job posts are written by strangers, so the design assumes a model can be fooled:

1. Post text is wrapped in markers it cannot forge, and prompts call it data.
2. Fixed rules and a model both check for risk. The model can add risk but never clear a rule.
3. Code checks that every evidence ID a model cites exists, and works out the fit score.
4. **No model can submit.** Approval stores a fingerprint of the exact text and price, and
   submission refuses anything else. An edited proposal needs a new approval.
5. The marketplace MCP server checks a signature only the approval step can create, so another
   MCP client cannot submit either.

## State

- **Graph state** is saved to SQLite after every step. A restart, crash or used-up model quota
  resumes from the last finished step, and a pending approval survives.
- **App data** (guest sessions, profiles, runs, style rules) is in a second SQLite file. Every query is
  limited to the visitor's own rows. The session cookie is random, HttpOnly and stored hashed.
- **A visitor's own profile** is copied into the graph state when a run starts. Editing or deleting
  it later cannot change the facts a finished or paused draft was checked against. Its projects are
  searched the same way as the samples and are not cached. The browser keeps a copy and restores it
  if the server loses its data.
- **Reading a CV** is one model call outside the graph. Code drops skills the CV never names and
  flags numbers it does not contain, because saved projects later count as evidence.
- **Pasted jobs** are real, so approval ends with a letter to copy. Nothing goes to the simulator.
- **Deletion.** Visitors can erase everything they saved, including saved graph states. The same happens
  after 30 days, when their cookie has expired. Blank rows remain for a day so that deleting data cannot reset the daily limit.
- **Style rules** change only when the person adds or deletes one.

SQLite fits one server process. Several would need Postgres and a shared job queue.
