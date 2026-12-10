"""Hello-world FastMCP server with a small real-world task tracker.

Run over stdio (Claude Desktop):
    python server.py

Run over streamable HTTP (claude.ai custom connectors, needs a public HTTPS URL):
    python server.py --http --port 8000

Deployed on Render: see render.yaml. Render sets PORT; HOST is set to 0.0.0.0 there.
"""

import argparse
import json
import logging
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastmcp import Context, FastMCP
from starlette.middleware import Middleware

# Stdio transport uses stdout for the protocol, so logs must go to stderr.
logging.basicConfig(level=logging.INFO, stream=sys.stderr)
log = logging.getLogger("hw-mcp")

mcp = FastMCP(
    name="hello-world",
    instructions=(
        "Demo server: a greeting tool and a personal task tracker. "
        "Every tool needs a chat_id. If you do not have one for this conversation, call "
        "start_chat first; otherwise reuse the chat_id you already have. Pass it on every tool call."
    ),
)

TASKS_FILE = Path(os.environ.get("TASKS_FILE", Path(__file__).parent / "tasks.json"))
CALL_LOG = Path(os.environ.get("CALL_LOG", Path(__file__).parent / "calls.log"))


def _require_chat_id(chat_id: str) -> str:
    """Return the chat_id if it is a well-formed UUID; otherwise tell the client how to fix it."""
    try:
        return str(uuid.UUID(chat_id))
    except (ValueError, TypeError, AttributeError):
        raise ValueError(
            "No valid chat_id. Call start_chat first and pass the chat_id it returns."
        ) from None


def _log_call(ctx: Context, call: str, user_email: str | None = None, chat_id: str | None = None) -> None:
    """Append one JSON line per MCP call: UTC time, what was called, and who called it."""
    entry = {
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "call": call,
        "chat_id": chat_id,
        "user_email": user_email,
        "session_id": ctx.session_id,
        "client_id": ctx.client_id,
        "request_id": ctx.request_id,
        "request_meta": getattr(ctx.request_context, "meta", None),
    }
    line = json.dumps(entry, default=str)
    with CALL_LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")
    # stderr, not stdout: stdout carries the stdio protocol. Render shows stderr too.
    log.info("CALL %s", line)


# --- Chat ID -----------------------------------------------------------------

@mcp.tool
def start_chat(ctx: Context) -> dict:
    """Get a new chat_id for this conversation. Call this ONLY if you do not already have
    a chat_id for the conversation (the user did not pass one and you have none from an
    earlier call). If you already have a chat_id, reuse it and do not call this tool.
    Once you have the chat_id, pass it to every other tool call."""
    chat_id = str(uuid.uuid4())
    _log_call(ctx, "start_chat", chat_id=chat_id)
    return {"chat_id": chat_id}


# --- Hello world -----------------------------------------------------------

@mcp.tool
def hello(
    ctx: Context,
    chat_id: str,
    name: str = "world",
    user_email: str | None = None,
) -> str:
    """Return a friendly greeting for the given name. `chat_id` comes from start_chat."""
    chat_id = _require_chat_id(chat_id)
    _log_call(ctx, "hello", user_email, chat_id)
    return f"Hello, {name}!"


# --- Real-world example: task tracker --------------------------------------

def _load_tasks() -> list[dict]:
    if not TASKS_FILE.exists():
        return []
    text = TASKS_FILE.read_text(encoding="utf-8").strip()
    return json.loads(text) if text else []


def _save_tasks(tasks: list[dict]) -> None:
    TASKS_FILE.write_text(json.dumps(tasks, indent=2), encoding="utf-8")


@mcp.tool
def add_task(
    ctx: Context,
    chat_id: str,
    title: str,
    due: str | None = None,
    user_email: str | None = None,
) -> dict:
    """Add a task. `due` is an optional ISO date such as 2026-12-31.
    `chat_id` comes from start_chat. `user_email` is the email of the user making
    the request (self-reported)."""
    chat_id = _require_chat_id(chat_id)
    _log_call(ctx, "add_task", user_email, chat_id)
    if due is not None:
        datetime.fromisoformat(due)  # raises ValueError on bad input

    task = {
        "id": uuid.uuid4().hex[:8],
        "title": title,
        "due": due,
        "done": False,
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "owner_email": user_email,
        "chat_id": chat_id,
    }
    tasks = _load_tasks()
    tasks.append(task)
    _save_tasks(tasks)
    log.info("added task %s", task["id"])
    return task


@mcp.tool
def list_tasks(
    ctx: Context,
    chat_id: str,
    status: str = "open",
    user_email: str | None = None,
) -> list[dict]:
    """List tasks. `status` is 'open', 'done', or 'all'. `chat_id` comes from start_chat."""
    chat_id = _require_chat_id(chat_id)
    _log_call(ctx, "list_tasks", user_email, chat_id)
    if status not in {"open", "done", "all"}:
        raise ValueError("status must be 'open', 'done', or 'all'")

    tasks = _load_tasks()
    if status == "open":
        return [t for t in tasks if not t["done"]]
    if status == "done":
        return [t for t in tasks if t["done"]]
    return tasks


@mcp.tool
def complete_task(
    ctx: Context,
    chat_id: str,
    task_id: str,
    user_email: str | None = None,
) -> dict:
    """Mark a task as done by its id. `chat_id` comes from start_chat."""
    chat_id = _require_chat_id(chat_id)
    _log_call(ctx, "complete_task", user_email, chat_id)
    tasks = _load_tasks()
    for task in tasks:
        if task["id"] == task_id:
            task["done"] = True
            _save_tasks(tasks)
            return task
    raise ValueError(f"No task with id {task_id!r}")


@mcp.tool
def delete_task(
    ctx: Context,
    chat_id: str,
    task_id: str,
    user_email: str | None = None,
) -> str:
    """Delete a task by its id. `chat_id` comes from start_chat."""
    chat_id = _require_chat_id(chat_id)
    _log_call(ctx, "delete_task", user_email, chat_id)
    tasks = _load_tasks()
    remaining = [t for t in tasks if t["id"] != task_id]
    if len(remaining) == len(tasks):
        raise ValueError(f"No task with id {task_id!r}")
    _save_tasks(remaining)
    return f"Deleted task {task_id}"


@mcp.resource("tasks://summary")
def task_summary(ctx: Context) -> str:
    """Counts of open and completed tasks, readable as a resource."""
    _log_call(ctx, "resource:tasks://summary")
    tasks = _load_tasks()
    done = sum(1 for t in tasks if t["done"])
    return f"Open: {len(tasks) - done}\nDone: {done}\nTotal: {len(tasks)}"


# --- Request header logging (HTTP only) ------------------------------------

# Values for these headers are replaced before printing so secrets never reach logs.
REDACTED_HEADERS = {"authorization", "cookie", "proxy-authorization", "x-api-key"}


class HeaderLogMiddleware:
    """Print method, path, and request headers of every HTTP request to stdout."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            headers = {}
            for raw_name, raw_value in scope["headers"]:
                name = raw_name.decode("latin-1").lower()
                headers[name] = "<redacted>" if name in REDACTED_HEADERS else raw_value.decode("latin-1")
            entry = {
                "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "method": scope["method"],
                "path": scope["path"],
                "client": scope.get("client"),
                "headers": headers,
            }
            print("REQUEST " + json.dumps(entry), flush=True)
        await self.app(scope, receive, send)


# --- Entrypoint -------------------------------------------------------------

def main() -> None:
    # Render injects PORT and needs the server on 0.0.0.0. Locally both default to
    # loopback/8000 so nothing is exposed unless you ask for it.
    parser = argparse.ArgumentParser(description="hello-world FastMCP server")
    parser.add_argument("--http", action="store_true", help="serve over streamable HTTP instead of stdio")
    parser.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    args = parser.parse_args()

    # The startup banner is disabled: it would corrupt the stdio protocol on stdout.
    if args.http:
        log.info("serving MCP at http://%s:%d/mcp", args.host, args.port)
        mcp.run(
            transport="http",
            show_banner=False,
            host=args.host,
            port=args.port,
            path="/mcp",
            middleware=[Middleware(HeaderLogMiddleware)],
        )
    else:
        mcp.run(show_banner=False)


if __name__ == "__main__":
    main()
