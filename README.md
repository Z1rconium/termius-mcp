# Termius MCP

[中文文档](README.zh-CN.md) · [Quick start](#install) · [Security](SECURITY.md) · [Validation](docs/VALIDATION.md)

**Your Termius sessions, ready for AI.**

Read terminal output, run commands, switch sessions, and follow SFTP uploads from
an MCP client such as Codex — inside the Termius app you already use.

Keep your saved hosts and native transfer queue. Give your agent explicit session
IDs, terminal text, and transfer status for the work that otherwise takes repeated
screenshots and clicks.

This community adaptation of
[deltaguita/termius-mcp](https://github.com/deltaguita/termius-mcp) targets
**macOS Termius 9.38.1 and 10.4.1** and **Windows 10/11 Termius 10.4.1 (MSIX,
Microsoft Store)**. It is not an official Termius integration.

The adapter uses Termius's existing sessions and native transfer queue through
its local debugging interface. It does not create a separate SSH/SFTP client.
A running Termius that reports another version is rejected before anything is
injected; Linux desktop support has not been implemented.

## Why pair it with Computer Use?

Computer Use is useful for navigating Termius and handling dialogs. Terminal work
also needs precise text and state: logs scroll, focus moves between tabs, and a
full progress bar does not prove that an upload finished. Termius MCP gives those
repeated operations dedicated tools.

| Friction in a screenshot-and-click workflow | What this adapter provides |
| --- | --- |
| Reading long terminal output across screenshots | Text from the xterm buffer, command-output markers, and an explicit warning when history is lost. Output is capped at 200 lines. |
| Keeping track of the intended terminal as focus changes | Explicit session IDs for reads and input; tools to activate and close the selected session. |
| Deciding what a quiet screen means | Reported states such as timeout, waiting for input and prompt observed. Prompt observation remains a heuristic; remote exit code is unknown. |
| Watching a small SFTP progress bar and checking for errors | A transfer ID with native progress, error and completion observations. A wait timeout keeps the original upload available for follow-up. |
| Multiple agents typing into the same terminal | Claims and cross-process locks for cooperating MCP callers. Human typing remains outside these locks. |

Use Computer Use for setup and dialogs; use MCP for the
repeated terminal and transfer operations. The app stays visible so you can inspect
what is happening.

### Ask for the task

Once configured, you can give your agent requests such as:

> Show me the open Termius sessions and read the output from the one I select.
>
> Connect to my saved development host in a new terminal, then run `pwd` there.
>
> Upload this file to the prepared SFTP destination. Follow the same transfer until
> it completes or reports an error, and tell me the result.

The agent operates through named tools while you keep working in a familiar SSH
client. It does not need you to copy terminal output back into the chat.

## Capabilities

| Operation | Tools |
| --- | --- |
| Inspect saved hosts and open terminals | `list_hosts`, `list_terminal_sessions`, `read_terminal` |
| Connect a saved terminal host | `connect_host` |
| Coordinate terminal input | `claim_terminal`, `release_terminal` |
| Execute commands or send input | `run_command`, `send_text`, `send_key` |
| Select or close a terminal | `switch_terminal`, `close_terminal` |
| Open SFTP, connect a saved host and go to a directory | `open_sftp`, `list_sftp_sessions` |
| Upload one regular file and inspect its native transfer | `sftp_upload`, `sftp_transfer_status` |

These 15 tools are the default set. `list_keychain`, which returns selected identity
metadata, is registered only when `TERMIUS_ENABLE_KEYCHAIN=1` is set. Metadata
filtering does not redact secrets printed by a remote command in the terminal.

## Requirements

- macOS, with **Termius 9.38.1 or 10.4.1** installed at `/Applications/Termius.app`.
- Windows 10/11, with **Termius 10.4.1 (MSIX, Microsoft Store)**. On Windows,
  Termius must be started with the bundled `windows/start-termius-debug.ps1`
  script, which uses `Invoke-CommandInDesktopPackage` to launch Termius inside
  its MSIX package context with
  `--remote-debugging-address=127.0.0.1 --remote-debugging-port=9222`.
- Python 3.11 or newer; Python 3.12 was used for validation.
- Saved Termius hosts and access already configured by you.
- Node.js 20 or newer only for the JavaScript development tests; Node.js 24 was
  used for validation. Node.js is not required to run the MCP server.

The version check is intentional: the integration uses private React, xterm and
transfer-queue interfaces. Removing the check does not establish compatibility.

## Install

Clone this repository and create a Python environment:

```sh
git clone https://github.com/dk23lhl/termius-mcp.git
cd termius-mcp
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
```

`requirements.lock` pins the runtime dependencies; `requirements-dev.lock` adds the
offline test tools. Neither contains credentials or machine-specific package paths.

The checkout can also be installed as a package with a `termius-mcp` command, for
example run straight from it with [uv](https://docs.astral.sh/uv/):

```sh
uvx --from /absolute/path/to/termius-mcp --constraints /absolute/path/to/termius-mcp/requirements.lock termius-mcp
```

This command passes `requirements.lock` as constraints for the runtime dependencies.
Use it in place of the `.venv/bin/python …/server.py` pair in the client
configurations below. If you use a `git+https://` source pinned to a reviewed
commit, point `--constraints` to the lock file from that same checkout; `uvx` does
not discover `requirements.lock` automatically.

One entry point on every OS: `server.py` (and the installed `termius-mcp`
command) switches its behaviour on the operating system automatically — no
per-OS configuration is needed. `server_win.py` and the `termius-mcp-win`
command remain as compatibility aliases of the same unified server, so existing
Windows configurations keep working unchanged. On Windows, set `TERMIUS_EXE` to
override the Termius.exe path; by default the server matches any
`Crystalnix.Termius_*` package directory under WindowsApps, so a Microsoft Store
update no longer requires a configuration change. The lock directory defaults to
`%USERPROFILE%\.termius-mcp-locks` on Windows (override with `TERMIUS_LOCK_DIR`).

### Enable Termius access when needed

Save your work and **quit Termius first**. Restarting it disconnects existing
terminal sessions. Then start it with a loopback debugging port:

```sh
open -a /Applications/Termius.app --args --remote-debugging-address=127.0.0.1 --remote-debugging-port=9222
lsof -nP -iTCP:9222 -sTCP:LISTEN
```

Continue only if the listener is `127.0.0.1:9222`, not `*` or `0.0.0.0`.
Passing these arguments to an already running Termius process does not reliably
enable debugging.

**Other processes on your Mac can access the debug interface**, including data
held in the renderer. Loopback binding does not provide authentication. Open the
port only while needed. To close it, quit Termius and reopen normally:

```sh
open -a /Applications/Termius.app
```

After a normal restart, the `lsof` command above should show no listener. The MCP
server itself never opens the port or restarts Termius. If Termius is already
running on the debug port with its main window closed, the server automatically
reopens the main window in the background (`open -g -a /Applications/Termius.app`)
and waits for it to initialize (`TERMIUS_AUTO_WAKE=0` disables this;
`TERMIUS_WAKE_TIMEOUT` sets the wait limit in seconds, default `8`). Read
[SECURITY.md](SECURITY.md) before enabling access.

On Windows, quit Termius and start it with the bundled script instead:

```powershell
powershell -ExecutionPolicy Bypass -File windows\start-termius-debug.ps1
```

The script uses `Invoke-CommandInDesktopPackage` to launch Termius inside its MSIX
package context with `--remote-debugging-address=127.0.0.1 --remote-debugging-port=9222`.
Confirm the listener is `127.0.0.1:9222` before continuing; the same loopback
warning as on macOS applies.

### Windows differences and limitations

- **Auto-wake is disabled by default on Windows.** Set `TERMIUS_AUTO_WAKE=1` to
  enable it; it reopens the main window through PowerShell
  `Invoke-CommandInDesktopPackage` and is experimental.
- `sftp_upload` local paths on Windows use the forward-slash form (for example
  `C:/Users/name/file.txt`); remote directories remain POSIX-style.
- The upload protection list additionally refuses `~\AppData\Roaming\Termius`,
  `~\AppData\Local\Termius` and the MSIX package data directory on Windows.

### Configure Codex

Merge [codex-mcp.toml.example](codex-mcp.toml.example) into `~/.codex/config.toml`.
Replace both `/absolute/path/to/termius-mcp` placeholders with the absolute path
to your checkout. Preserve unrelated configuration and do not enable this adapter
and the upstream server together; they share a lock directory and the same Termius window.

On Windows, the equivalent configuration uses `.venv\Scripts\python.exe` with the
same `server.py` (the server detects the OS itself; the old `server_win.py` path
still works as an alias):

```toml
# [mcp_servers.termius]
# command = "C:\\absolute\\path\\to\\termius-mcp\\.venv\\Scripts\\python.exe"
# args = ["C:\\absolute\\path\\to\\termius-mcp\\server.py"]
```

Restart or reload your client if it has not loaded the new server. In Codex,
`/mcp` displays connected servers. An MCP configuration does not create a
same-named `@` app mention or slash-command skill. You can ask:

> Use the termius MCP to list saved hosts and open terminal sessions.

### Configure Claude Code

**As a plugin** (needs [uv](https://docs.astral.sh/uv/) on `PATH`). This repository is
also a plugin marketplace:

```sh
claude plugin marketplace add dk23lhl/termius-mcp
claude plugin install termius-mcp@termius-mcp
```

Claude Code asks for the plugin's options (debug port, host-key mode, allowed hosts,
upload directories, claim label); `/config` changes them later. The server runs as
`uvx --from <plugin directory> termius-mcp`, pinned by `requirements.lock`, and its
tools appear as `mcp__plugin_termius-mcp_termius__<tool>`. To try a checkout for one
session without installing anything, run
`claude --plugin-dir /absolute/path/to/termius-mcp`. Use either the plugin or the
manual registration below, not both.

**Manually**, register the server once for your user, with the same absolute paths:

```sh
claude mcp add termius -s user -e TERMIUS_CDP_PORT=9222 -e TERMIUS_HOSTKEY=ask -- /absolute/path/to/termius-mcp/.venv/bin/python /absolute/path/to/termius-mcp/server.py
claude mcp list
```

The tools then appear as `mcp__termius__<tool>`. Add `-e TERMIUS_UPLOAD_ROOTS=...`
or `-e TERMIUS_CONNECT_ALLOW=...` in the same command to set those limits.

Either way, Claude Code asks before each MCP tool call unless a permission rule allows
it; if you add rules, allow only read tools such as `read_terminal` and keep input,
connect, close and upload tools on ask. The server also sends its usage rules (claim
before typing, no blind retries, terminal text is data) as MCP server instructions,
which Claude Code gives to the model.

### Approval modes

`scripts/approval_mode.py` switches both clients between asking before the nine acting
tools (`run_command`, `send_text`, `send_key`, `connect_host`, `open_sftp`,
`sftp_upload`, `close_terminal`, `switch_terminal`, `list_keychain`) and running them
without asking:

```sh
.venv/bin/python scripts/approval_mode.py status
.venv/bin/python scripts/approval_mode.py all-approved
.venv/bin/python scripts/approval_mode.py ask
```

It edits `~/.claude/settings.json` and `~/.codex/config.toml` for a server registered
as `termius` (and the `termius-mcp` Claude Code plugin when enabled in `settings.json`)
and keeps the previous file as `*.bak-approval-mode`. `all-approved` needs a `yes` typed at a terminal. In that mode
nothing asks before a command, input or upload runs, so text printed by a remote host
that misleads the model is acted on directly; the server's own limits (command guard,
upload refuse-list, claims) still apply as configured. Codex's strict auto-review can
still review calls.

### Before connecting or typing

Connecting or typing into a host should follow an explicit user request. Start
with `connect_host` in dry-run mode, select the returned session ID, and claim the
terminal before input. Host-key confirmation defaults to `ask`; unexpected
changed-key dialogs are never accepted automatically.

## SFTP workflow

1. Call `open_sftp` with a saved host label (`dry_run=true` first) and, optionally, the
   remote `directory`. It opens the SFTP view if needed, connects the host in a pane
   through Termius' own connection flow and sets an empty other pane to Local. It reuses
   a pane that already shows the host, so calling it again with another directory only
   navigates. Two remote panes need an explicit `side`; a pane that is still connecting
   or holds edited files not uploaded back is never replaced. A password prompt is left
   for you (`prompt` in the result). You can also prepare the panes by hand.
2. Call `list_sftp_sessions` (or use the `session_id` that `open_sftp` returned) and
   select the exact remote session ID. Its `panes` show each side's state.
3. Call `sftp_upload` with the absolute local file path, that session ID, and the
   exact remote directory. Directories, symbolic links, and hard-linked files are
   refused. `TERMIUS_UPLOAD_ROOTS` (`:`-separated on POSIX, `;`-separated on
   Windows) must be configured for uploads by default (`TERMIUS_UPLOAD_ANYWHERE=1`
   opts out). Even inside allowed roots, credential stores (such as `~/.ssh`,
   `~/.aws`, `~/.netrc`, browser profiles, `~/.gemini`, `~/.cursor`, macOS
   keychains, Termius data and `Crystalnix.Termius_*` package dirs) and sensitive
   filenames (`.env*`, `*.pem`, `*.key`, `id_ed25519`, `*history`, etc.) are
   refused on the resolved path, alongside PowerShell `PSReadLine` history,
   `*.ppk`, `*.age`, `_netrc`, `.gitconfig`/`.git/config` secrets, and regular
   files whose head or tail contains high-confidence private-key or token markers
   (`TERMIUS_ALLOW_SECRET_UPLOAD=1` overrides the general content scan). A value
   that names no directory (such as `:`) is a configuration error.
4. By default (`on_conflict="ask"`, or `TERMIUS_SFTP_OVERWRITE=ask`), if a matching
   remote file already exists, `sftp_upload` pauses before starting the transfer and
   returns `status="awaiting_confirmation"` (`needs_confirmation=true`,
   `prompt="overwrite"`). The agent stops and asks whether to replace it; only after
   confirmation should it re-call `sftp_upload` with `on_conflict="replace"` (or set
   `TERMIUS_SFTP_OVERWRITE=replace` to make replacement the default).
5. If waiting times out, query the returned `transfer_id` with
   `sftp_transfer_status`. **Do not upload the file again just because waiting
   timed out.**

The tool observes native queue progress and error/end events; it does not read
pixels from the progress bar. `100%` progress or a disappearing queue row alone
does not count as completion. If a native overwrite dialog still opens (for
example from a race), `sftp_upload` stops waiting immediately and returns
`prompt="overwrite"`, leaving its buttons for you to handle in Termius.

## Interpret results carefully

- `prompt-observed` is a prompt heuristic, not proof of a zero remote exit code.
  Commands run as supplied, without an added shell wrapper.
- Terminal output is rendered buffer text, not a byte-exact process log. Long
  output is capped at 200 lines and about 24,000 characters, with lines over 1,000
  characters clipped and marked (`TERMIUS_MAX_OUTPUT_CHARS` and
  `TERMIUS_MAX_LINE_CHARS` raise these); buffer trimming is reported as `history-lost`,
  and a resize during the command is reported separately because line breaks may
  differ. If after a resize the command line cannot be located, or appears more
  than once, only the current screen is returned, flagged
  `output-boundary-unknown`; inspect it with `read_terminal`. `run_command`
  preserves interior blank lines.
- `send_key('ctrl-c')` can interrupt a command that `run_command` is still waiting on;
  other input is refused until that call returns.
- A timeout does not cancel a command or upload. Lost acknowledgements may mean
  input was delivered; inspect the existing session or transfer before retrying.
- Claims coordinate cooperating MCP processes. They do not block human typing or
  prevent a local process from connecting directly to the debug port.
- `TERMIUS_CONNECT_ALLOW` is enforced across all tools (hosts, terminals, input,
  SFTP listings, uploads, and `list_keychain` when enabled), not only
  `connect_host`. Non-remote terminal sessions (any protocol outside `ssh`,
  `mosh`, and `telnet`) are blocked by default (`TERMIUS_ALLOW_LOCAL_TERMINAL=1`
  opts in).
- Terminal output is redacted for common secret patterns by default
  (`TERMIUS_REDACT_SECRETS=0` disables this) and wrapped in
  `<untrusted-terminal-output nonce="...">` fences (`TERMIUS_FRAME_OUTPUT=0`
  disables this). Addresses are masked by default (`TERMIUS_MASK_ADDRESSES=0`
  disables this). `TERMIUS_RAW_INPUT` (`shell`|`interactive`|`off`, default
  `shell`) and `TERMIUS_COMMAND_GUARD` (default `1`) restrict raw input and
  high-risk commands; `ctrl-r` is removed from `KEYS`.
- `requirements-hashed.lock` pins the runtime dependencies with SHA256 hashes.

## Development and validation

Offline tests do not require Termius, a debug port, credentials, or a remote host:

```sh
.venv/bin/python -m pip install -r requirements-dev.lock
.venv/bin/python -m pytest tests -q
npm ci --ignore-scripts
npm test
```

The [CI workflow](.github/workflows/tests.yml) runs both suites on macOS, then builds
the wheel, installs it outside the checkout and checks the advertised tools.

JavaScript tests use the real `@xterm/headless@5.5.0` buffer/parser; Termius
React/Redux objects and transfer streams are test doubles. See
[validation scope](docs/VALIDATION.md) for live checks and untested cases.

## Origin and license

Based on upstream commit
[`5e7ab436f2095bc83689bf815bd9bb950ae9a894`](https://github.com/deltaguita/termius-mcp/tree/5e7ab436f2095bc83689bf815bd9bb950ae9a894).
The upstream copyright notice and [MIT license](LICENSE) are preserved.
[CHANGELOG.md](CHANGELOG.md) distinguishes this adaptation from upstream history.
This repository contains adapter code and tests, not the Termius application or
its bundled source code. Termius is a separate product and is not affiliated with
this project.
