"""Live test stage 1: read-only tools against the real Windows Termius on :9222."""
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
            await session.initialize()

            async def call(name, args):
                r = await session.call_tool(name, args)
                text = r.content[0].text if r.content else ''
                print(f'--- {name} {args} -> isError={r.isError}')
                print(text[:1200])
                print()
                return r

            await call('list_hosts', {})
            r = await call('list_terminal_sessions', {})
            await call('list_sftp_sessions', {})

            # read the first terminal session
            import json
            try:
                data = json.loads(r.content[0].text)
                sessions = data.get('sessions') or data.get('terminals') or []
                if sessions:
                    sid = sessions[0].get('id') or sessions[0].get('session_id')
                    print('first session id:', sid, 'protocol:', sessions[0].get('protocol'))
                    await call('read_terminal', {'session_id': sid})
            except Exception as e:
                print('parse sessions failed:', e)

asyncio.run(main())
