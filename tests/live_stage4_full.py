"""Live test stage 4: full input chain in one process + cross-process claim exclusion."""
import asyncio
import subprocess
import sys
import time

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = r'D:\Backup\Documents\coding\termius-mcp\server_win.py'
SID = '9f46942a'

CHILD = r'''
import asyncio, sys, time
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
async def main():
    params = StdioServerParameters(command=sys.executable, args=[r"D:\Backup\Documents\coding\termius-mcp\server_win.py"])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as s:
            await s.initialize()
            r = await s.call_tool("claim_terminal", {"session": "9f46942a"})
            print("CHILD claim:", r.content[0].text[:200], flush=True)
            time.sleep(25)
            r = await s.call_tool("release_terminal", {"session": "9f46942a"})
            print("CHILD release:", r.content[0].text[:200], flush=True)
asyncio.run(main())
'''

async def main():
    params = StdioServerParameters(command=sys.executable, args=[SERVER])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            async def call(name, args):
                r = await session.call_tool(name, args)
                text = r.content[0].text if r.content else ''
                print(f'--- {name} -> isError={r.isError}')
                print(text[:800])
                print()
                return r, text

            print('===== part 1: full input chain in ONE process =====')
            await call('claim_terminal', {'session': SID})
            await call('run_command', {'command': 'echo TERMIUS_MCP_WIN_OK; uname -a; whoami',
                                       'session': SID, 'timeout': 30})
            await call('send_text', {'text': 'echo SEND_TEXT_OK', 'session': SID})
            await call('send_key', {'key': 'enter', 'session': SID})
            await asyncio.sleep(1)
            await call('read_terminal', {'session': SID, 'lines': 15})
            await call('release_terminal', {'session': SID})

            print('===== part 2: cross-process claim exclusion =====')
            child = subprocess.Popen([sys.executable, '-c', CHILD],
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            time.sleep(6)  # let the child claim and hold
            print('parent tries to claim while child holds it:')
            await call('claim_terminal', {'session': SID})
            print('waiting for child to exit (claim should die with its process)...')
            out, _ = child.communicate(timeout=60)
            print('child output:', out.strip())
            time.sleep(1)
            print('parent claims after child process died:')
            await call('claim_terminal', {'session': SID})
            await call('release_terminal', {'session': SID})
            print('STAGE4 DONE')

asyncio.run(main())
