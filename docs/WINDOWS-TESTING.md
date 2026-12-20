# Windows Test Environment

This document describes the complete, verified test environment for the
unified cross-platform server (`server.py`) of termius-mcp on Windows. Every
step below was executed and verified
on Windows 11 with Termius 10.4.1 (MSIX / Microsoft Store build).

## 1. Software requirements

| Component | Version used for validation | Notes |
|---|---|---|
| Windows | 10 / 11 | MSIX Termius requires a Store-installed build |
| Termius | 10.4.1 (MSIX) | Installed via Microsoft Store; package `Crystalnix.Termius` |
| Python | 3.12.10 (3.11+ supported) | python.org installer; `python` on PATH |
| Git | 2.56+ | Only needed to clone / push |
| Node.js | 20+ (24 validated upstream) | **Only** for the JavaScript test suite (`npm test`); not required for the Python suite or to run the server |

Python runtime dependencies are pinned in `requirements.lock`
(`mcp==1.27.0`, `websockets==17.2`, ...); test tools in `requirements-dev.lock`
(adds `pytest==8.4.2`). All pins have Windows wheels — no build tools needed.

## 2. One-command setup

```powershell
powershell -ExecutionPolicy Bypass -File windows\setup-test-env.ps1
```

The script (idempotent):
1. checks Python 3.11+ is on PATH,
2. creates `.venv` if missing,
3. installs `requirements-dev.lock` into it,
4. runs the full offline Python suite (`pytest tests -q`).

Optional flags:
- `-SkipTests` — set up the environment only.
- `-Live` — additionally run the live functional test (`tests/live_full_retest.py`);
  requires Termius running with the debug port open (see §4). The live test
  connects to the saved host `HHost.JP` — edit the `HOST` constant in that script
  to point at one of your own saved hosts before running it.

Manual equivalent:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.lock
.\.venv\Scripts\python.exe -m pytest tests -q
```

Expected result on Windows: **300 passed, 9 skipped** (the 9 skips are POSIX
permission/symlink tests that don't apply on Windows).

## 3. Offline test suites

| Suite | Command | Needs Termius? |
|---|---|---|
| Python (tools, claims/locks, filters, packaging, auto-wake…) | `.\.venv\Scripts\python.exe -m pytest tests -q` | No |
| JavaScript (xterm buffer/parser) | `npm ci --ignore-scripts; npm test` | No (needs Node.js) |
| Windows behavior checks | `python tests\verify_win_compat2.py` | No |
| MCP stdio smoke (tool discovery) | `python tests\smoke_mcp_stdio.py python server.py` | No |

`server.py` is the single unified cross-platform server (it switches on
`sys.platform` itself); `server_win.py` is only a compatibility alias of it, so
the same suite exercises the unified server on both Windows and macOS.

## 4. Live functional test (real Termius)

Prerequisites:
1. Termius 10.4.1 MSIX installed.
2. Start Termius with the loopback debug port (quit Termius first — restarting
   disconnects existing sessions):

   ```powershell
   powershell -ExecutionPolicy Bypass -File windows\start-termius-debug.ps1
   ```

3. Verify the port: `Test-NetConnection 127.0.0.1 -Port 9222` → `True`, and
   `Invoke-RestMethod http://127.0.0.1:9222/json/version` reports a
   `Termius/10.4.1` User-Agent.

Then run the full live suite (all 16 tools, incl. a real SSH connect, a real
SFTP upload with remote verification and cleanup, cross-process claim
exclusion, and `close_terminal` on a freshly created tab — pre-existing tabs
are never closed):

```powershell
python tests\live_full_retest.py
```

Expected: **27/27 checks pass**. The script prints a PASS/FAIL line per check
and a summary at the end. It creates and deletes a small test file locally and
on the remote host, and closes only the tab it created itself.

Individual stage scripts (`tests/live_stage1..6*.py`) cover read-only tools,
dry-run planning, input tools, cross-process claims, SFTP, and upload
separately if you prefer smaller steps.

## 5. Environment notes discovered on Windows

- **venv `python.exe` may be a launch-and-wait redirector**: depending on the
  base Python installation, `.venv\Scripts\python.exe` can spawn the base
  interpreter as a child process. This adds a process layer, so
  `os.getppid()`-based labels point at the redirector. Tests assert only the
  label *shape* on win32 for this reason. Running the server with the system
  `python.exe` directly avoids the extra layer.
- **`%TEMP%` can appear as an 8.3 short name** (e.g. `C:\Users\ADMINI~1\...`)
  in some processes and the long name in others — which is why the lock
  directory defaults to `%USERPROFILE%\.termius-mcp-locks`, not `%TEMP%`.
- **Locale**: on a Chinese-locale machine the default text encoding is GBK;
  always pass `encoding="utf-8"` to `read_text()` in tests and tools.
- **Path separator**: `TERMIUS_UPLOAD_ROOTS` uses `os.pathsep` (`;` on
  Windows, `:` on POSIX); local upload paths are sent to the bridge in
  forward-slash form (`C:/Users/...`), matching Termius' own local pane.
