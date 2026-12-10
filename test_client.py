"""Smoke test: start server.py over stdio and exercise every tool and the resource.

    python test_client.py
"""

import asyncio
import os
import sys
import tempfile
import uuid
from pathlib import Path

from fastmcp import Client
from fastmcp.client.transports import StdioTransport

SERVER = Path(__file__).parent / "server.py"


async def main() -> None:
    # Use a throwaway tasks file so the test never touches real data.
    work_dir = Path(tempfile.mkdtemp())
    tasks_file = work_dir / "tasks.json"
    call_log = work_dir / "calls.log"
    transport = StdioTransport(
        command=sys.executable,
        args=[str(SERVER)],
        # stdio does not inherit env by default, so pass the paths explicitly.
        env={**os.environ, "TASKS_FILE": str(tasks_file), "CALL_LOG": str(call_log)},
    )
    try:
        async with Client(transport) as client:
            tools = [t.name for t in await client.list_tools()]
            print("tools:", tools)

            # chat_id normally comes from the start-chat server; a random UUID stands in here.
            chat_id = str(uuid.uuid4())
            print("chat_id:", chat_id)

            # A call without a valid chat_id must be rejected.
            for bad in ({}, {"chat_id": "not-a-uuid"}):
                try:
                    await client.call_tool("hello", {"name": "Ada", **bad})
                    raise SystemExit(f"FAIL: call with {bad or 'no chat_id'} was accepted")
                except SystemExit:
                    raise
                except Exception as exc:
                    print("rejected as expected:", str(exc).splitlines()[0])

            print(await client.call_tool("hello", {"chat_id": chat_id, "name": "Ada"}))

            task = (await client.call_tool(
                "add_task", {"chat_id": chat_id, "title": "Write README", "due": "2026-12-31"}
            )).data
            print("added:", task)
            assert task["chat_id"] == chat_id, "task should store the chat_id"

            print("open:", (await client.call_tool("list_tasks", {"chat_id": chat_id, "status": "open"})).data)
            print(await client.call_tool("complete_task", {"chat_id": chat_id, "task_id": task["id"]}))
            print("done:", (await client.call_tool("list_tasks", {"chat_id": chat_id, "status": "done"})).data)

            resource = await client.read_resource("tasks://summary")
            print("summary:\n" + resource[0].text)

            print(await client.call_tool("delete_task", {"chat_id": chat_id, "task_id": task["id"]}))

        print("call log:")
        print(call_log.read_text(encoding="utf-8"))
    finally:
        for f in (tasks_file, call_log):
            f.unlink(missing_ok=True)
        work_dir.rmdir()


if __name__ == "__main__":
    asyncio.run(main())
