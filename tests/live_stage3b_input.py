"""Live test stage 3b: input tools on the real TERMIUS_LIVE_HOST session (TSV parsing fixed)."""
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
                print(text[:1000])
                print()
                return r, text

            r, text = await call('list_terminal_sessions', {})
            sid = None
            for line in text.splitlines():
                parts = line.split('\t')
                if len(parts) >= 3 and parts[2] == 'ssh':
                    sid = parts[0]
            print('SSH session id:', sid)
            if not sid:
                print('NO SSH SESSION - stop')
                return

            await call('read_terminal', {'session': sid, 'lines': 20})
            await call('run_command', {'command': 'echo TERMIUS_MCP_WIN_OK; uname -a; whoami',
                                       'session': sid, 'timeout': 30})
            await call('read_terminal', {'session': sid, 'lines': 20})
            await call('send_key', {'key': 'ctrl-c', 'session': sid})
            await call('send_text', {'text': 'echo SEND_TEXT_OK\r', 'session': sid})
            await call('read_terminal', {'session': sid, 'lines': 20})
            await call('switch_terminal', {'session': sid})
            await call('release_terminal', {'session': sid})
            await call('claim_terminal', {'session': sid})
            await call('release_terminal', {'session': sid})
            print('STAGE3b DONE, session id:', sid)

asyncio.run(main())
