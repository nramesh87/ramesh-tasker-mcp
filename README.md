# hw-mcp: Hello World FastMCP server

A minimal [FastMCP](https://gofastmcp.com) server you can connect to Claude Desktop or claude.ai.

It exposes:

| Kind     | Name              | What it does                                      |
|----------|-------------------|---------------------------------------------------|
| Tool     | `start_chat`      | Returns a new `chat_id` (UUID) for a conversation |
| Tool     | `hello`           | Returns `Hello, <name>!`                          |
| Tool     | `add_task`        | Adds a task with an optional ISO due date         |
| Tool     | `list_tasks`      | Lists `open`, `done`, or `all` tasks              |
| Tool     | `complete_task`   | Marks a task done                                 |
| Tool     | `delete_task`     | Deletes a task                                    |
| Resource | `tasks://summary` | Open / done / total counts                        |

## chat_id

Every tool except `start_chat` requires a `chat_id` argument, which must be a UUID.

- claude.ai has no conversation ID of its own, so Claude calls `start_chat` once at the start of a conversation and passes the returned `chat_id` on every later call.
- Your own apps and agents can generate a UUID themselves and pass it.
- A missing or malformed `chat_id` is rejected with "No valid chat_id. Call start_chat first…".
- `chat_id` is for tracking, not authentication: any well-formed UUID is accepted.

Tasks store the `chat_id` they were created under, and each call is logged with it.

Tasks are stored in `tasks.json` next to `server.py` (override with the `TASKS_FILE` env var).

## Setup

```powershell
cd C:\D-Data\AI-Code\hw-mcp
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe test_client.py     # smoke test, uses a temp file
```

## Option A: Claude Desktop (stdio, local)

Claude Desktop starts the server itself over stdio. Edit the config file at
`%APPDATA%\Claude\claude_desktop_config.json` (Settings > Developer > Edit Config):

```json
{
  "mcpServers": {
    "hello-world": {
      "command": "C:\\D-Data\\AI-Code\\hw-mcp\\.venv\\Scripts\\python.exe",
      "args": ["C:\\D-Data\\AI-Code\\hw-mcp\\server.py"]
    }
  }
}
```

Use absolute paths and the venv's Python so Claude Desktop does not depend on your shell `PATH`.
Fully quit Claude Desktop (tray icon > Quit) and reopen it. The tools appear under the tools (hammer) icon in a new chat.

## Option B: claude.ai (remote, streamable HTTP)

claude.ai connects from Anthropic's cloud, so it cannot reach `localhost`. You need to run the
server over HTTP and expose it at a public HTTPS URL.

1. Start the server:

   ```powershell
   .\.venv\Scripts\python.exe server.py --http --port 8000
   ```

2. In another terminal, open a tunnel to it. Either of these works:

   ```powershell
   ngrok http 8000
   # or
   cloudflared tunnel --url http://127.0.0.1:8000
   ```

   Copy the `https://...` forwarding URL it prints.

3. In claude.ai go to **Settings > Connectors > Add custom connector** and enter:

   ```
   https://<your-tunnel-host>/mcp
   ```

   Custom connectors are available on the Free plan (one custom connector), Pro, Max, Team, and
   Enterprise, but plan limits and availability change, so check Anthropic's help center. Once
   added, enable the connector in a chat through the tools menu. After changing the tools, disconnect
   and re-add the connector so claude.ai picks up the new tool list.

### Security warning

This demo has **no authentication**. Anyone who learns the tunnel URL can read and change your
`tasks.json`. Use it only for testing, stop the tunnel when you are done, and do not point it at
real data. Before exposing an MCP server for real use, add authentication (FastMCP supports OAuth
providers); claude.ai custom connectors do not send a static bearer token you set yourself.

## Notes

- With stdio, never `print()` to stdout inside the server. The protocol uses stdout. Logs go to stderr.
- Restart the server (or Claude Desktop) after changing `server.py`.
