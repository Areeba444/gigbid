# MCP servers

Both use the official Python SDK. `tests/contract/` calls them through a real MCP client and
fails if a tool's schema changes by accident.

| Server | Tool | Access |
| :--- | :--- | :--- |
| Portfolio | `search_evidence`, `get_case_study`, `get_profile` | read only |
| Marketplace | `search_jobs`, `get_job`, `get_client_history`, `get_connects_balance` | read only |
| Marketplace | `submit_proposal` | write, needs a signed human approval |

The portfolio server also offers the resource `portfolio://case/{case_id}` and the prompt
`answer_screening_question`.

## Use it from Claude Desktop

Add this to `claude_desktop_config.json`, with your own path:

```json
{
  "mcpServers": {
    "gigbid-portfolio": {
      "command": "python",
      "args": ["C:/path/to/gigbid/mcp_servers/portfolio/server.py"]
    }
  }
}
```

Then ask: "Which past projects show experience with legal documents?"

## Run the agent through MCP

Set the same `APPROVAL_SECRET` in both terminals:

```bash
python mcp_servers/marketplace/server.py --http
MARKETPLACE_MCP_URL=http://127.0.0.1:8003/mcp python apps/api/main.py
```

Pasting your own job is not available in this mode, because the server has no tool for posting jobs.
The app uses the simulator directly by default: MCP adds a process and a network hop, and is worth
it only when another client needs the same tools.
