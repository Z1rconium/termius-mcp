"""Live test stage 2: dry-run tools + sftp_upload blocker confirmation."""
import asyncio
import os
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = str(Path(__file__).resolve().parent.parent / "server.py")
HOST = os.environ.get("TERMIUS_LIVE_HOST", "example-host")

async def main():
    # a real, neutral local file for the upload test
    testfile = Path(tempfile.gettempdir()) / 'termius-mcp-win-test.txt'
    testfile.write_text('hello from termius-mcp windows live test\n')
    print('test file:', testfile)

    params = StdioServerParameters(command=sys.executable, args=[SERVER])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            async def call(name, args):
                r = await session.call_tool(name, args)
                text = r.content[0].text if r.content else ''
                print(f'--- {name} {args} -> isError={r.isError}')
                print(text[:900])
                print()
                return r

            # dry-run connect planning (no connection is made)
            await call('connect_host', {'host': HOST, 'dry_run': True})
            # dry-run sftp planning
            await call('open_sftp', {'host': HOST, 'dry_run': True})
            # claim on a nonexistent tab: exercises the claim/lock path safely
            await call('claim_terminal', {'session_id': 'no-such-tab'})
            # sftp_upload: server-side checks pass, bridge should reject the
            # Windows path at native.js:402 BEFORE any session lookup/transfer
            await call('sftp_upload', {
                'local_path': str(testfile),
                'sftp_session': 'no-such-session',
                'remote_directory': '/tmp',
            })

asyncio.run(main())
