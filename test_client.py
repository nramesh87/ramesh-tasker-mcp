"""Smoke test: start server.py over stdio and exercise every tool and the resource.

    python test_client.py
"""

import asyncio
import os
import sys
import tempfile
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

            print(await client.call_tool("hello", {"name": "Ada"}))

            task = (await client.call_tool("add_task", {"title": "Write README", "due": "2026-12-31"})).data
            print("added:", task)

            print("open:", (await client.call_tool("list_tasks", {"status": "open"})).data)
            print(await client.call_tool("complete_task", {"task_id": task["id"]}))
            print("done:", (await client.call_tool("list_tasks", {"status": "done"})).data)

            resource = await client.read_resource("tasks://summary")
            print("summary:\n" + resource[0].text)

            print(await client.call_tool("delete_task", {"task_id": task["id"]}))

        print("call log:")
        print(call_log.read_text(encoding="utf-8"))
    finally:
        for f in (tasks_file, call_log):
            f.unlink(missing_ok=True)
        work_dir.rmdir()


if __name__ == "__main__":
    asyncio.run(main())
