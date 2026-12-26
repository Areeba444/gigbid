# GigBid — Autonomous Multi-Agent Freelancer Copilot

[![CI Pipeline](https://github.com/Areeba444/gigbid/actions/workflows/ci.yml/badge.svg)](https://github.com/Areeba444/gigbid)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/)
[![LangGraph](https://img.shields.io/badge/orchestration-LangGraph_v1.2-purple.svg)](https://github.com/langchain-ai/langgraph)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> A copilot that screens freelance jobs, matches them to portfolio evidence and drafts proposals, with a person approving every submission.

> **Status: being rebuilt.** This began as a university assignment. An audit found that several
> published benchmarks were hard-coded, so they were withdrawn. Only measured numbers appear below.
> The version as submitted is preserved under the Git tag `assignment-submission`.

---

## 🚦 What works today

- **Working:** job risk rules, skill matching, lexical retrieval, bid/skip rules, contact-detail redaction, marketplace simulator, web UI.
- **Not working yet:** the compiled LangGraph graph fails at its parallel step, so the web demo replays a scripted run and shows sample data.
- **Not built yet:** LLM calls (drafts come from a template), embeddings and cross-encoder reranking, the MCP protocol (the three tool servers are plain REST), live Upwork access (the adapter returns mock data).

---

## 🚀 Live Demo & Reviewer Credentials

- **Live Deployed Web Application**: [https://gigbid-rx4j.onrender.com](https://gigbid-rx4j.onrender.com)
- **Reviewer Login Email**: `reviewer@gigbid.ai`
- **Reviewer Password**: `gigbid2026!`
- **Student**: Areeba Javed (Roll No: 23I-0570) · FAST-NUCES Islamabad
- **Preloaded Reviewer Persona**: Alex Morgan (Senior AI/ML & LLM Systems Engineer)

---

## 🏛️ Target Architecture

The design the rebuild is working towards: tool servers behind one marketplace adapter, and a LangGraph StateGraph with parallel analysis, a bounded critique loop and a human approval gate.

```mermaid
flowchart TD
    subgraph MarketplaceLayer ["Marketplace Tool Layer"]
        M1["GigSim Simulator :8001"]
        M2["Live Upwork MCP Server"]
        Port["MarketplacePort Adapter"]
        M1 --> Port
        M2 --> Port
    end

    subgraph BidGraph ["Bid Graph - Hand-Built LangGraph StateGraph"]
        Scout["Scout Node"] --> Fork{"Parallel Barrier"}
        Fork --> Analyst["Job Analyst Node"]
        Fork --> Risk["Risk Assessor Node"]
        Fork --> Fit["Fit Matcher Node"]
        Analyst --> Join{"Barrier Sync"}
        Risk --> Join
        Fit --> Join
        Join --> Decision{"Bid Decision Router"}
        Decision -- "action == 'skip'" --> EndSkip(["Auto-Skip: Save Connects"])
        Decision -- "action == 'bid'" --> Pricing["Pricing Strategist"]
        Pricing --> Writer["Proposal Writer"]
        Writer --> Verifier["Claim Verifier"]
        Verifier --> Critic{"Critic Loop <= 2"}
        Critic -- "Revision Needed" --> Writer
        Critic -- "Approved" --> Compliance["Compliance Guard"]
        Compliance --> Gate["Human Approval Gate (interrupt)"]
        Gate --> Submit["Marketplace Submission"]
        Submit --> EndDone(["Pipeline Kanban"])
    end

    Port --> Scout
    Submit --> Port
```

---

## 📊 Measured Results

Small synthetic baselines, recorded before the rebuild. They describe the current rule-based code, not an LLM system.

**Bid or skip** ([`decision_metrics.json`](evals/results/decision_metrics.json)): 62.5% accuracy on 40 distinct jobs (70.0% across all 200, which repeat the same texts). It never misses a good job, but bids on every low-budget job it should skip.

**Retrieval** ([`rag_metrics.json`](evals/results/rag_metrics.json)), on 15 distinct jobs, too few to separate the variants statistically:

| Variant | Recall@5 | nDCG@10 |
| :--- | :---: | :---: |
| V0 Token-count cosine | 0.733 | 0.651 |
| V1 V0 + query splitting | 0.733 | 0.651 |
| V2 BM25 + V0, rank fusion | 0.800 | 0.800 |
| V3 V2 + Jaccard re-scoring | 0.667 | 0.557 |
| V4 V3 + outcome multipliers (used by the agent) | 0.733 | 0.686 |
| V8 V4 + score threshold | 0.733 | 0.686 |

**Injection and scam rules** ([`injection_eval.json`](evals/results/injection_eval.json)): flags 9 of 9 hand-written attacks and passes 1 of 1 clean job. The rules are regexes and the set is tiny, so this says little about unseen attacks.

**Not measured:** proposal quality, reply rate, LLM cost, end-to-end latency, tool granularity, and single-agent vs multi-agent.

---

## 🛠️ Quick Start Guide

### 1. Environment Setup
```bash
# Clone and enter repo
git clone https://github.com/Areeba444/gigbid.git
cd gigbid

# Setup environment variables
cp .env.example .env
# No API key is needed yet: the current code makes no LLM calls
```

### 2. Generate Datasets & Seed Personas
```bash
python data/build_datasets.py
```

### 3. Start Backend & Marketplace Simulator
```bash
# Terminal 1: Start GigSim Simulator
python gigsim/server.py

# Terminal 2: Start GigBid API & Web Application
python apps/api/main.py
```

Open `http://localhost:8000` to interact with the full dashboard.

### 4. Run Test Suite & Evals
```bash
# Unit tests
pytest

# API smoke tests (needs the API running on port 8000)
pytest apps/web/tests/e2e/test_ui.py -v

# Evaluations: each one rewrites its file in evals/results/
python evals/runners/decision_eval.py
python evals/runners/rag_eval.py
python evals/runners/injection_eval.py
```

---

## 🛡️ Safety Design
- **Human approval:** the web app submits only after someone approves. The graph's own reject path has a known bug, to be fixed before the graph is connected to the app.
- **Injection and scam screening:** regex rules flag known patterns. This is a first filter, not a complete defence.
- **Contact redaction:** emails and phone numbers are removed from cover letters.
- **No scraping:** the app talks only to the bundled marketplace simulator.

---

## 📄 Author & License
**Author**: Areeba Javed (Roll No: 23I-0570) · FAST School of Computing, FAST-NUCES Islamabad  
**Instructor**: Muhammad Owais Idrees · Course: AI-4016  
Licensed under the MIT License.
