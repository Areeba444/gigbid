# Runbook

## Start

```bash
pip install -r requirements.txt
cp .env.example .env        # then add GROQ_API_KEY
python apps/api/main.py     # http://localhost:8000
```

With Docker: `docker compose -f infra/docker-compose.yml up --build`

## Settings

| Variable | Meaning |
| :--- | :--- |
| `GROQ_API_KEY` | Required for runs |
| `GIGSIM_API_URL` | Use a separate simulator (`python gigsim/server.py`, port 8001). Empty means inside the app |
| `MARKETPLACE_MCP_URL`, `APPROVAL_SECRET` | Use the marketplace MCP server, see [TOOLS.md](TOOLS.md) |
| `DATA_DIR` | Where the two SQLite files live. Default `data/` |
| `ENVIRONMENT=production` | Sends the session cookie over HTTPS only |

Models, thresholds and daily run limits are in `agent/config.yaml`.

## When something fails

| What you see | Cause | What to do |
| :--- | :--- | :--- |
| "The daily model quota is used up" | Groq's free tier allows 100 requests per model per day | Press Retry later; finished steps are not repeated. Evaluations with the live site's key use the same quota, so do not run them on a day the site needs it |
| "The server restarted" | The process stopped during a run | Press Retry |
| "Today's run limit is reached" | The limits in `config.yaml` | Wait, or raise them with a paid key |
| "GigSim is unreachable" | `GIGSIM_API_URL` is set but nothing runs there | Start the simulator or clear the variable |

Render's free plan has no permanent disk, so a redeploy there clears runs and sessions.
A visitor's own profile comes back from the copy in their browser.

The two examples linked from the first page are recorded runs in `apps/web/public/examples`. They work when the quota is used up.
