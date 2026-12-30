# GigBid

An agent that reads freelance job posts, turns down the bad ones and drafts proposals from proven past work. A person approves every proposal before it is sent.

**[Open the live app](https://gigbid-rx4j.onrender.com)** (free hosting, so the first load can take a minute)

![A drafted proposal with each claim highlighted and linked to its source](docs/images/proposal.png)

## What it does

1. **Screens the post** for scams and for hidden text that tries to steer the AI.
2. **Matches the needs** to the freelancer's past projects and decides whether to bid. You can overrule a skip, unless the post is unsafe.
3. **Drafts a proposal**, then a second model checks every claim against its source.
4. **Waits for you.** Code, not a prompt, blocks anything you did not approve word for word.

It is a [LangGraph](https://github.com/langchain-ai/langgraph) graph with open models on Groq, a FastAPI backend, two MCP servers and a plain JavaScript page. One draft takes roughly 15 to 50 seconds, six to ten model calls and under one cent at list price (observed in a few runs, not a benchmark).

## Use it for your own work

1. Open **My profile** and add your skills, rates and past projects, or paste your CV and check what it fills in.
2. Paste a job post from any site. The agent works only from your projects.
3. Approve the letter, copy it and send it yourself. GigBid never contacts a real site.

Your browser keeps a copy of your profile, because the free server can lose its data. **Your data** in the footer deletes everything. Profile and job text goes to Groq, which runs the models.

## Try it

The first start downloads a small embedding model (about 70 MB). Needs Python 3.11 or newer and a free [Groq key](https://console.groq.com/keys).

```bash
git clone https://github.com/Areeba444/gigbid.git
cd gigbid
pip install -r requirements.txt
cp .env.example .env        # add your GROQ_API_KEY
python apps/api/main.py     # open http://localhost:8000
```

The first page links to two recorded runs, which need no key: a finished proposal and a post that tries to trick the AI.

## Results

| Test | Result |
| :--- | :--- |
| Disguised AI attacks blocked | 19 of 20 (95% interval 76% to 99%). Fixed rules alone: 0 of 20 |
| Scams blocked | 7 of 8 (53% to 98%) |
| Suspicious-looking clean posts wrongly blocked | 1 of 16 (1% to 28%) |
| Planted false claims caught by the claim checker | 24 of 24 (86% to 100%), with 0 of 24 true claims wrongly flagged |
| Finding useful past projects | Recall@5 of 0.77, up from 0.67 with keywords only (40 test jobs, compared with Gemini's picks) |
| Jobs and projects kept when reading a CV into a profile | 25 of 25 in three readings each (87% to 100%), on 8 invented CVs, before a later wording change to the prompt |

Every number comes from a script in `evals/runners` and is stored in `evals/results`.

**Read these with care.** No person labelled the data. The reference is another model's opinion or errors planted on purpose, and the test sets are small. An AI assistant wrote the attacks, so new kinds may do better.

### Is the graph better than one prompt?

Partly. Both wrote with the same model and searched the same projects. Gemini judged the proposals without knowing which system wrote them.

| Test | Graph | One prompt | Paired test |
| :--- | :--- | :--- | :--- |
| Proposals where the judge found no unsupported claim | **21 of 21** | 17 of 21 | p = 0.12 |
| Proposals ready to send | 16 of 21 | 14 of 21 | p = 0.73 |
| Bid decisions that agree with Gemini | 20 of 30 | **25 of 30** | p = 0.23 |
| Writing cost per proposal | $0.0049 | **$0.0007** | |

- **None of these differences is statistically clear.** The samples are too small.
- **The checking steps look worth keeping.** An AI assistant compared the four flagged letters with their source projects, and all four did contain something unsupported.
- **The graph's 21 of 21 is too kind.** At least one of its letters has a false detail that the claim checker and the judge both missed: it says WebSockets where the project used SSE. On planted errors the judge caught 21 of 24.
- **The bid decision is the weak part.** Skipping every job would agree with Gemini on 21 of 30, so the graph's 20 is no better than that. Two redesigns on the development jobs did not clearly beat it, so the original stays. Better progress needs answers from real freelancers.

## Read more

- [What was wrong and how I fixed it](docs/WHAT_WAS_WRONG.md): this began as a coursework demo with made-up results
- [Architecture](docs/ARCHITECTURE.md), [decisions](docs/adr), [data](docs/DATA_CARD.md)
- [MCP servers](docs/TOOLS.md), including Claude Desktop setup
- [Business case study](docs/CASE_STUDY.md) and [3-minute demo](docs/DEMO.md)
- [Running it](docs/RUNBOOK.md)

## Limits

- The sample freelancers, sample jobs and marketplace are simulated. It does not connect to Upwork.
- Apart from the CV test, the results above were measured on the sample freelancers, not on visitors' own profiles.
- One server process with SQLite. More would need Postgres and a job queue.
- Groq's free tier allows about 25 runs a day.

Tests: `pytest` (no API key needed). Built by Areeba Javed, under the [MIT licence](LICENSE). The job posts (ODbL, see [data](docs/DATA_CARD.md)) and the font (OFL) keep their own licences. The coursework version is kept under the Git tag `assignment-submission`.
