"""Live test stage 5: real open_sftp + list_sftp_sessions + sftp_upload blocker re-confirm."""
import asyncio
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = str(Path(__file__).resolve().parent.parent / "server.py")
HOST = os.environ.get("TERMIUS_LIVE_HOST", "example-host")
TESTFILE = Path.home() / "Documents" / "termius-mcp-win-test.txt"

async def main():
    params = StdioServerParameters(command=sys.executable, args=[SERVER])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            async def call(name, args):
                r = await session.call_tool(name, args)
                text = r.content[0].text if r.content else ''
                print(f'--- {name} -> isError={r.isError}')
                print(text[:1200])
                print()
                return r, text

            await call('open_sftp', {'host': HOST, 'directory': '/root', 'wait': 45})
            r, text = await call('list_sftp_sessions', {})
            # try upload with whatever session id came back (expect the path blocker)
            import json, re
            m = re.search(r'"session_id"\s*:\s*"([^"]+)"', text)
            sid = m.group(1) if m else 'local-session'
            print('using sftp session id:', sid)
            await call('sftp_upload', {
                'local_path': str(TESTFILE),
                'sftp_session': sid,
                'remote_directory': '/root',
            })
            print('STAGE5 DONE')

asyncio.run(main())
