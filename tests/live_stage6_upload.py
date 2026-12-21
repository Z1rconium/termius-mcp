"""Live regression + real sftp_upload test after the Windows fix round."""
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = str(Path(__file__).resolve().parent.parent / "server.py")
HOST = os.environ.get("TERMIUS_LIVE_HOST", "example-host")
TESTFILE = Path(os.environ.get('USERPROFILE', tempfile.gettempdir())) / 'Documents' / 'termius-mcp-win-test.txt'
REMOTE = '/root'

async def main():
    TESTFILE.parent.mkdir(parents=True, exist_ok=True)
    TESTFILE.write_text('hello from the fixed termius-mcp windows port\n')
    print('local test file:', TESTFILE)

    params = StdioServerParameters(command=sys.executable, args=[SERVER])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            async def call(name, args):
                r = await session.call_tool(name, args)
                text = r.content[0].text if r.content else ''
                print(f'--- {name} -> isError={r.isError}')
                print(text[:900])
                print()
                return r, text

            print('===== 1. bridge regression (modified native.js must still install) =====')
            await call('list_hosts', {})

            print('===== 2. terminal session =====')
            r, text = await call('list_terminal_sessions', {})
            term_id = None
            for line in text.splitlines():
                parts = line.split('\t')
                if len(parts) >= 3 and parts[2] == 'ssh':
                    term_id = parts[0]
            print('terminal session:', term_id)

            print('===== 3. sftp session =====')
            r, text = await call('list_sftp_sessions', {})
            sftp_id = None
            try:
                data = json.loads(text)
                for s in data.get('sessions', []):
                    if not s.get('local'):
                        sftp_id = s['id']
                        print('remote sftp session:', sftp_id, s.get('label'), s.get('directory'))
            except Exception as e:
                print('parse:', e)
            if not sftp_id:
                r, text = await call('open_sftp', {'host': HOST, 'directory': REMOTE, 'wait': 45})
                try:
                    sftp_id = json.loads(text)['session_id']
                except Exception as e:
                    print('open_sftp parse failed:', e, text[:300])
                    return

            print('===== 4. REAL sftp_upload (the P0 fix) =====')
            r, text = await call('sftp_upload', {
                'local_path': str(TESTFILE),
                'sftp_session': sftp_id,
                'remote_directory': REMOTE,
                'timeout': 60,
            })

            print('===== 5. verify on the remote host via the terminal =====')
            if term_id:
                await call('claim_terminal', {'session': term_id})
                await call('run_command', {'command': f'ls -la {REMOTE}/termius-mcp-win-test.txt; cat {REMOTE}/termius-mcp-win-test.txt',
                                            'session': term_id, 'timeout': 30})
                print('===== 6. cleanup remote file =====')
                await call('run_command', {'command': f'rm -f {REMOTE}/termius-mcp-win-test.txt && echo REMOTE_CLEANED',
                                            'session': term_id, 'timeout': 30})
                await call('release_terminal', {'session': term_id})

    try:
        TESTFILE.unlink()
        print('local test file removed')
    except OSError:
        pass

asyncio.run(main())
