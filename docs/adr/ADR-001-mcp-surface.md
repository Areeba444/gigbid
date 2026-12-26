# ADR 001: Two MCP servers, split by what they can do

**Status:** accepted, implemented

**Decision.** One read-only portfolio server and one marketplace server. Only the marketplace server
can write, and its one write tool needs a signature from the approval step.

**Why.** A client that only needs evidence, such as Claude Desktop, never gets a tool that spends
money. A signature is checked by code, so it holds even if a model is tricked into calling the tool.

**Trade-off.** The app calls the simulator directly by default. Going through MCP works and is tested,
but adds a process and a network hop with no benefit when there is only one client.
