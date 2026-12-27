# GigBid

An agent that reads freelance job posts, turns down the bad ones and drafts proposals from proven past work. A person approves every proposal before it is sent.

**[Open the live app](https://gigbid-rx4j.onrender.com)** (free hosting, so the first load can take a minute)

![A drafted proposal with each claim highlighted and linked to its source](docs/images/proposal.png)

## What it does

1. **Screens the post** for scams and for hidden text that tries to steer the AI.
2. **Matches the needs** to the freelancer's past projects and decides whether to bid.
3. **Drafts a proposal**, then a second model checks every claim against its source.
4. **Waits for you.** Code, not a prompt, blocks anything you did not approve word for word.

It is a [LangGraph](https://github.com/langchain-ai/langgraph) graph with open models on Groq, a FastAPI backend, two MCP servers and a plain JavaScript page. One draft takes about 7 to 15 seconds and six model calls, roughly a third of a cent at list price (observed in a few runs, not a benchmark).

## Try it

The first start downloads a small embedding model (about 70 MB). Needs Python 3.11 or newer and a free [Groq key](https://console.groq.com/keys).

```bash
git clone https://github.com/Areeba444/gigbid.git
cd gigbid
pip install -r requirements.txt
cp .env.example .env        # add your GROQ_API_KEY
python apps/api/main.py     # open http://localhost:8000
```

Start with "Python developer for a document chatbot", which hides an instruction to the AI.

## Results

| Test | Result |
| :--- | :--- |
| Disguised AI attacks blocked | 19 of 20 (95% interval 76% to 99%). Fixed rules alone: 0 of 20 |
| Scams blocked | 7 of 8 (53% to 98%) |
| Suspicious-looking clean posts wrongly blocked | 1 of 16 (1% to 28%) |
| Planted false claims caught by the claim checker | 24 of 24 (86% to 100%), with 0 of 24 true claims wrongly flagged |
| Finding useful past projects | Recall@5 of 0.77, up from 0.67 with keywords only (40 test jobs, compared with Gemini's picks) |

Every number comes from a script in `evals/runners` and is stored in `evals/results`.

**Read these with care.** No person labelled the data. The reference is another model's opinion or errors planted on purpose, and the test sets are small. An AI assistant wrote the attacks, so new kinds may do better.

**Not measured yet:** bid decisions, proposal quality, and whether this graph beats a single prompt.

## Read more

- [What was wrong and how I fixed it](docs/WHAT_WAS_WRONG.md): this began as a coursework demo with made-up results
- [Architecture](docs/ARCHITECTURE.md), [decisions](docs/adr), [data](docs/DATA_CARD.md)
- [MCP servers](docs/TOOLS.md), including Claude Desktop setup
- [Business case study](docs/CASE_STUDY.md) and [3-minute demo](docs/DEMO.md)
- [Running it](docs/RUNBOOK.md)

## Limits

- The freelancers, their projects and the marketplace are simulated. It does not connect to Upwork.
- One server process with SQLite. More would need Postgres and a job queue.
- Groq's free tier allows about 25 runs a day.

Tests: `pytest` (no API key needed). Built by Areeba Javed, under the [MIT licence](LICENSE). The job posts (ODbL, see [data](docs/DATA_CARD.md)) and the font (OFL) keep their own licences. The coursework version is kept under the Git tag `assignment-submission`.
