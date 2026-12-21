"""Live test stage 3: connect TERMIUS_LIVE_HOST, then exercise input tools on the real session."""
import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = str(Path(__file__).resolve().parent.parent / "server.py")
HOST = os.environ.get("TERMIUS_LIVE_HOST", "example-host")

async def main():
    params = StdioServerParameters(command=sys.executable, args=[SERVER])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            async def call(name, args):
                r = await session.call_tool(name, args)
                text = r.content[0].text if r.content else ''
                print(f'--- {name} {args} -> isError={r.isError}')
                print(text[:1000])
                print()
                return r, text

            # 1. real connect (user authorized host via TERMIUS_LIVE_HOST)
            r, text = await call('connect_host', {'host': HOST, 'wait': 45})

            # 2. find the new session
            r, text = await call('list_terminal_sessions', {})
            sid = None
            try:
                data = json.loads(text)
                sessions = data.get('sessions', [])
                for s in sessions:
                    print('session:', s.get('id'), s.get('name'), s.get('protocol'),
                          'connected=', s.get('connected'), 'active=', s.get('active'))
                    if s.get('protocol') == 'ssh' and not sid:
                        sid = s.get('id')
            except Exception as e:
                print('parse failed:', e, '| raw:', text[:300])

            if not sid:
                print('NO SSH SESSION FOUND - stopping here')
                return

            # 3. claim + read + run a harmless command
            await call('claim_terminal', {'session': sid})
            await call('read_terminal', {'session': sid, 'lines': 20})
            await call('run_command', {'command': 'echo TERMIUS_MCP_WIN_OK; uname -a; whoami',
                                       'session': sid, 'timeout': 30})
            await call('read_terminal', {'session': sid, 'lines': 20})
            # 4. send_key round trip (ctrl-c at an empty prompt is harmless)
            await call('send_key', {'key': 'ctrl-c', 'session': sid})
            # 5. switch away and back
            await call('switch_terminal', {'session': sid})
            # 6. release
            await call('release_terminal', {'session': sid})
            print('STAGE3 DONE, session id:', sid)

asyncio.run(main())
