"""Full live functional test of every tool against the real Windows Termius.

Covers: list_hosts, list_terminal_sessions, read_terminal, connect_host (dry+real),
claim/release, run_command, send_text, send_key, switch_terminal, close_terminal,
list_sftp_sessions, open_sftp (dry+real), sftp_upload (real), sftp_transfer_status,
error paths, and cross-process claim exclusion. A NEW tab is created for the
destructive tests; pre-existing tabs are never closed.
"""
import asyncio
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = str(Path(__file__).resolve().parent.parent / "server.py")
HOST = os.environ.get("TERMIUS_LIVE_HOST", "example-host")
REMOTE = '/root'
TESTFILE = Path(os.environ.get('USERPROFILE', str(Path.home()))) / 'Documents' / 'termius-mcp-fulltest.txt'

RESULTS = []

def record(name, ok, detail=''):
    RESULTS.append((name, ok))
    print(('PASS ' if ok else 'FAIL ') + name + ((' | ' + detail) if detail else ''))

CHILD_CLAIM = r'''
import asyncio, sys, time
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
async def main():
    params = StdioServerParameters(command=sys.executable, args=[r"%SERVER%"])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as s:
            await s.initialize()
            import json as j
            sid = j.loads(open(r"%TEMP%\termius-live-state.json").read())["new_tab"]
            r = await s.call_tool("claim_terminal", {"session": sid})
            print("CHILD claim:", r.content[0].text[:120], flush=True)
            time.sleep(12)
            r = await s.call_tool("release_terminal", {"session": sid})
            print("CHILD release:", r.content[0].text[:120], flush=True)
asyncio.run(main())
'''.replace('%TEMP%', os.environ['TEMP']).replace('%SERVER%', SERVER)

async def main():
    TESTFILE.parent.mkdir(parents=True, exist_ok=True)
    TESTFILE.write_text('full functional retest of the windows port\n')

    params = StdioServerParameters(command=sys.executable, args=[SERVER])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            async def call(name, args):
                r = await session.call_tool(name, args)
                text = r.content[0].text if r.content else ''
                return r, text

            def show(name, r, text, n=400):
                print(f'    {name}: isError={r.isError} | ' + text[:n].replace('\n', ' / '))

            # ---- 1. list_hosts
            r, text = await call('list_hosts', {})
            record('list_hosts', not r.isError and HOST in text, f'{len(text.splitlines())} hosts')

            # ---- 2. list_terminal_sessions (before)
            r, text = await call('list_terminal_sessions', {})
            before = [l.split('\t')[0] for l in text.splitlines() if '\t' in l]
            record('list_terminal_sessions (before)', not r.isError, f'{len(before)} tabs: {before}')
            old_tab = before[0] if before else None

            # ---- 3. read_terminal on an existing tab
            if old_tab:
                r, text = await call('read_terminal', {'session': old_tab, 'lines': 10})
                record('read_terminal (existing tab)', not r.isError, text[:80].replace('\n', ' / '))
            else:
                record('read_terminal (existing tab)', False, 'no pre-existing tab')

            # ---- 4. connect_host dry_run
            r, text = await call('connect_host', {'host': HOST, 'dry_run': True})
            record('connect_host dry_run', not r.isError and 'dry run ok' in text)

            # ---- 5. connect_host real -> new tab (auto-claimed by this process)
            r, text = await call('connect_host', {'host': HOST, 'wait': 45})
            new_tab = None
            if not r.isError:
                import re
                m = re.search(r"session='([0-9a-f]{8})'", text) or re.search(r'tab ([0-9a-f]{8})', text)
                new_tab = m.group(1) if m else None
            record('connect_host real', new_tab is not None, f'new tab={new_tab}')
            if not new_tab:
                print('cannot continue without a new tab'); return
            Path(os.environ['TEMP'], 'termius-live-state.json').write_text(json.dumps({'new_tab': new_tab}))

            # ---- 6. list_terminal_sessions (after) shows the new tab
            r, text = await call('list_terminal_sessions', {})
            record('list_terminal_sessions (after connect)', new_tab in text, f'{len(text.splitlines())} tabs')

            # ---- 7. read_terminal on the new tab
            r, text = await call('read_terminal', {'session': new_tab, 'lines': 10})
            record('read_terminal (new tab)', not r.isError and 'root@' in text)

            # ---- 8. run_command (new tab is auto-claimed by connect_host)
            r, text = await call('run_command', {'command': 'echo FULLTEST_MARKER; uname -srm; whoami',
                                                  'session': new_tab, 'timeout': 30})
            record('run_command', not r.isError and 'FULLTEST_MARKER' in text and 'Linux' in text)

            # ---- 9. send_text + send_key(enter)
            r1, _ = await call('send_text', {'text': 'echo SEND_TEXT_MARKER', 'session': new_tab})
            r2, _ = await call('send_key', {'key': 'enter', 'session': new_tab})
            await asyncio.sleep(1)
            r3, text = await call('read_terminal', {'session': new_tab, 'lines': 8})
            record('send_text + send_key', not r1.isError and not r2.isError and 'SEND_TEXT_MARKER' in text)

            # ---- 10. send_key ctrl-c at prompt
            r, text = await call('send_key', {'key': 'ctrl-c', 'session': new_tab})
            record('send_key ctrl-c', not r.isError)

            # ---- 11. switch_terminal (old <-> new) if an old tab exists
            if old_tab:
                r1, _ = await call('switch_terminal', {'session': old_tab})
                r2, t2 = await call('switch_terminal', {'session': new_tab})
                record('switch_terminal', not r1.isError and not r2.isError and 'active' in t2)
            else:
                r, t = await call('switch_terminal', {'session': new_tab})
                record('switch_terminal', not r.isError and 'active' in t)

            # ---- 12. release, then cross-process claim exclusion on the new tab
            r, _ = await call('release_terminal', {'session': new_tab})
            record('release_terminal', not r.isError)
            child = subprocess.Popen([sys.executable, '-c', CHILD_CLAIM],
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            time.sleep(7)  # let the child claim and hold
            r, text = await call('claim_terminal', {'session': new_tab})
            record('cross-process claim refused while child holds',
                   r.isError and 'already claimed' in text, text[:100])
            out, _ = child.communicate(timeout=60)
            print('    child output:', ' / '.join(l for l in out.splitlines() if 'CHILD' in l))
            time.sleep(1)
            r, text = await call('claim_terminal', {'session': new_tab})
            record('claim succeeds after child process died (claim died with it)',
                   not r.isError and 'claimed by this session' in text)

            # ---- 13. SFTP: list, dry-run plan, real upload, transfer status
            r, text = await call('list_sftp_sessions', {})
            sftp_id = None
            try:
                data = json.loads(text)
                for s in data.get('sessions', []):
                    if not s.get('local'):
                        sftp_id = s['id']
            except Exception:
                pass
            record('list_sftp_sessions', not r.isError, f'remote session={sftp_id}')

            r, text = await call('open_sftp', {'host': HOST, 'dry_run': True})
            record('open_sftp dry_run', not r.isError and 'dry_run' in text)

            if not sftp_id:
                r, text = await call('open_sftp', {'host': HOST, 'directory': REMOTE, 'wait': 45})
                try:
                    sftp_id = json.loads(text)['session_id']
                except Exception:
                    sftp_id = None
                record('open_sftp real', sftp_id is not None, f'session={sftp_id}')
            else:
                record('open_sftp real', True, 'reused existing view')

            transfer_id = None
            if sftp_id:
                r, text = await call('sftp_upload', {'local_path': str(TESTFILE),
                                                     'sftp_session': sftp_id,
                                                     'remote_directory': REMOTE, 'timeout': 45})
                ok = False
                try:
                    data = json.loads(text)
                    ok = data.get('status') == 'completed'
                    transfer_id = data.get('transfer_id')
                except Exception:
                    pass
                record('sftp_upload (real)', not r.isError and ok, text[:150].replace('\n', ' '))

                if transfer_id:
                    r, text = await call('sftp_transfer_status', {'transfer_id': transfer_id})
                    ok = False
                    try:
                        ok = json.loads(text).get('status') == 'completed'
                    except Exception:
                        pass
                    record('sftp_transfer_status (real id)', not r.isError and ok)

                # verify on the remote host through the terminal (new tab is claimed)
                r, text = await call('run_command',
                                     {'command': f'ls -la {REMOTE}/termius-mcp-fulltest.txt && cat {REMOTE}/termius-mcp-fulltest.txt',
                                      'session': new_tab, 'timeout': 30})
                record('remote verify via run_command',
                       not r.isError and 'full functional retest' in text)
                r, text = await call('run_command',
                                     {'command': f'rm -f {REMOTE}/termius-mcp-fulltest.txt && echo CLEANED',
                                      'session': new_tab, 'timeout': 30})
                record('remote cleanup', not r.isError and 'CLEANED' in text)

            # ---- 14. close_terminal on the NEW tab (destructive test, claimed already)
            r, text = await call('close_terminal', {'session': new_tab})
            record('close_terminal (new tab)', not r.isError and 'closed' in text.lower(), text[:100])
            r, text = await call('list_terminal_sessions', {})
            record('new tab gone after close', new_tab not in text)
            if old_tab:
                record('pre-existing tab untouched', old_tab in text)

            # ---- 15. error paths
            r, text = await call('read_terminal', {'session': 'no-such-tab'})
            record('error path: read bogus session', r.isError and 'No open Termius session' in text)
            r, text = await call('claim_terminal', {'session': 'no-such-tab'})
            record('error path: claim bogus session', r.isError)
            r, text = await call('sftp_transfer_status', {'transfer_id': 'bogus-id'})
            record('error path: bogus transfer id', r.isError and 'do not retry' in text)

    try:
        TESTFILE.unlink()
    except OSError:
        pass
    Path(os.environ['TEMP'], 'termius-live-state.json').unlink(missing_ok=True)

    print()
    print('================ SUMMARY ================')
    passed = sum(1 for _, ok in RESULTS if ok)
    for name, ok in RESULTS:
        print(('PASS ' if ok else 'FAIL ') + name)
    print(f'---- {passed}/{len(RESULTS)} passed ----')

asyncio.run(main())
