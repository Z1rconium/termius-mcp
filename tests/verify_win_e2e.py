"""End-to-end check of server_win.py on Windows: stdio MCP init, tool list, and the
CDP-closed error path (no Termius running)."""
import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = str(Path(__file__).resolve().parent.parent / "server.py")

async def main():
    params = StdioServerParameters(command=sys.executable, args=[SERVER])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            info = await session.initialize()
            print('serverInfo:', info.serverInfo)
            tools = await session.list_tools()
            names = sorted(t.name for t in tools.tools)
            print('tools (%d):' % len(names), names)
            # Call a read tool with the debug port closed: expect the clean
            # "port is not open" RuntimeError, not a platform crash.
            try:
                result = await session.call_tool('list_hosts', {})
                print('list_hosts result:', result.content[0].text[:300])
                print('isError:', result.isError)
            except Exception as e:
                print('list_hosts raised:', type(e).__name__, str(e)[:300])

asyncio.run(main())
