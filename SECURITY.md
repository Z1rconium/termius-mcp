# Security notes

## Debugging access

Termius must be started with a debugging port for this adapter to work. Any local
process that can reach that port can execute JavaScript in its renderer, including
accessing decrypted data held in memory. The adapter's metadata filters do not
protect against direct CDP access. Bind to `127.0.0.1`, verify the listener, use
the port only when needed, then quit and restart Termius normally. Do not expose
or forward the port to other hosts or make debugging a default login service.

The MCP server uses stdio and opens no inbound network listener of its own. Its
CDP client accepts only the configured `ws://127.0.0.1:<port>` endpoint and a
Termius primary renderer URL, and it never uses a configured proxy for that traffic.
It rejects a running Termius whose CDP User-Agent reports a version other than 9.38.1 or
10.4.1 (or the one build named by `TERMIUS_VERSION`), before injecting anything.
If the debug port is already open on macOS and passes both the version check and
Termius-origin check, but the main window was closed, it can reopen the main window in
the background (`TERMIUS_AUTO_WAKE=0` disables this) without opening the port or
restarting Termius. These checks are compatibility and targeting checks, not
authentication of other same-user processes.

## Tool permissions and data

- Host/keychain listings return selected metadata, not password or private-key
  fields. `list_keychain` is not registered unless `TERMIUS_ENABLE_KEYCHAIN=1`; when
  `TERMIUS_CONNECT_ALLOW` is set, `list_keychain` scopes identities, keys, and
  `known_hosts` to allowed hosts.
  Addresses in host, session, SFTP and `known_hosts` listings are masked by default
  (`TERMIUS_MASK_ADDRESSES=0` disables this). Terminal output is redacted for
  common secret patterns (PEM keys, API keys, JWTs, Bearer headers, URL passwords,
  secret assignments, password flags and hashes, cookies) by default
  (`TERMIUS_REDACT_SECRETS=0` disables this) and wrapped in
  `<untrusted-terminal-output nonce="...">` fences with a new nonce per result
  (`TERMIUS_FRAME_OUTPUT=0` disables this and the `notice` field of SFTP results).
  Private keys whose `BEGIN` line scrolled above the read window or into the omitted
  middle are redacted via renderer buffer tracking and headless `END`-block matching;
  an isolated middle fragment printed without either marker ever entering the buffer
  cannot be recognised as a key.
  `list_hosts(query=...)` matches a masked address only in full. Redaction is defense-in-depth, not a
  guarantee; review output before sharing transcripts.
- Non-remote terminal sessions (any protocol outside `ssh`, `mosh`, and `telnet`,
  including `local`, `serial`, and unlabelled sessions without a host/address) are
  blocked by default to avoid escaping an agent sandbox
  (`TERMIUS_ALLOW_LOCAL_TERMINAL=1` opts in).
- `sftp_upload` refuses uploads unless `TERMIUS_UPLOAD_ROOTS` is configured (set
  `TERMIUS_UPLOAD_ROOTS` to `:`-separated absolute directories on POSIX or
  `;`-separated on Windows; `TERMIUS_UPLOAD_ANYWHERE=1` opts out of roots). Even
  inside allowed roots, credential stores (`~/.ssh`, `~/.gnupg`, `~/.aws`,
  `~/.kube`, `~/.netrc`, `~/_netrc`, `~/.codex`, `~/.claude`, `~/.gemini`, `~/.cursor`,
  browser profiles, macOS keychains, Termius data and `Crystalnix.Termius_*`
  package directories, Windows PowerShell `PSReadLine` history, and
  `AppData/Roaming|Local/gcloud`, `gh`, `op`, `rclone`, `solana`, `postgresql`),
  sensitive filenames (`.env*`, `*.pem`, `*.key`, `*.ppk`, `*.age`, `id_ed25519`,
  `*history`, `*history.txt`, `_netrc`, `*.env`, `secrets.yaml`, etc.), AI client,
  cloud CLI and database client configurations, shell profiles and `.gitconfig` /
  `.git/config` whose content matches a secret pattern, regular files whose head or
  tail matches high-confidence private-key or token patterns (override with
  `TERMIUS_ALLOW_SECRET_UPLOAD=1`), and hard-linked files (`st_nlink > 1`;
  `TERMIUS_ALLOW_HARDLINK_UPLOAD=1` overrides) are refused. A roots value naming
  no directory is refused as a configuration error. None of this replaces the
  client's own approval of each upload.
- `TERMIUS_CONNECT_ALLOW` (comma-separated saved host labels) is enforced across
  all tools: `list_hosts`, `list_terminal_sessions`, `read_terminal`,
  `claim_terminal`, `run_command`, `send_text`, `send_key`, `switch_terminal`,
  `close_terminal`, `list_sftp_sessions`, `open_sftp`, `connect_host`,
  `sftp_upload`, and `list_keychain` (when enabled). Unset means any saved host is
  eligible; a comma-only value fails closed.
- Multiple open sessions require an explicit `session` parameter for reads as
  well as input (`TERMIUS_ALLOW_ACTIVE_FALLBACK=1` restores read fallback to the
  active tab). `switch_terminal` requires an active claim on the target tab.
- `send_text` and `send_key` remove `ctrl-r` and refuse password prompts, REPLs,
  confirmation prompts, and alternate-screen TUIs by default
  (`TERMIUS_RAW_INPUT=shell|interactive|off`). `run_command` (and shell-mode
  `send_text` / `send_key('enter')` on a shell prompt line, no-space prompts such as
  `C:\Users\me>` / `router#`, or shell PS2 continuation lines such as `>` and
  `dquote>`, in every raw-input mode) blocks high-risk command patterns by default
  (including POSIX shell/script pipes, `find / -delete`, and Windows/PowerShell
  `iwr ... | iex`, recursive drive deletion, and `format`; `TERMIUS_COMMAND_GUARD=0`
  disables this). The patterns catch mistakes, not a deliberate evasion. Input with
  invisible format characters is refused. Terminal titles are stripped of
  ANSI/control characters before returning. For unlabelled sessions without a saved
  host label, title-derived display names are treated as untrusted titles during
  session resolution and cannot spoof saved host labels or short session ID prefixes.
- First-time host-key prompts default to `TERMIUS_HOSTKEY=ask`. Changed-key
  dialogs are never automatically accepted. Optional `add` and `once` modes relax
  first-use confirmation and should be an explicit operator choice.
- Commands and input can execute destructive operations with the remote account's
  privileges. Tool annotations describe this risk; the MCP client must enforce
  its own approvals. Prompt checks and command guards are not a shell sandbox.
  `scripts/approval_mode.py all-approved` removes those approvals for the nine acting
  tools in Claude Code and Codex; only the server-side limits remain then.
- Terminal claims and file locks coordinate cooperating MCP processes. They do
  not stop human typing, same-user tampering, or direct debug-port access. Several
  agents using one server process share that process's claims.
- `requirements-hashed.lock` provides SHA256-verified pins matching
  `requirements.lock` for hardened installs (`pip install --require-hashes -r requirements-hashed.lock`).

## Command observation

Common REPL and shell continuation prompts (`>`, `>>>`, `dquote>`, `db=#`,
`mysql>` and similar) are refused, but the prompt heuristic can still mistake
another program's prompt for a shell.
A line with text after a prompt symbol counts as already typed, even if it ends in
another one. A personal prompt with `$ `, `# `, `% `, `> ` or `❯ ` in its middle is
therefore refused. So is one that reads like program output: ending in a number and
`%`, in `...` and a prompt symbol, or in `###`. Output in other shapes can still pass.
`prompt-observed` does not establish an exit code. Terminal text is rendered,
filtered and capped, rather than a complete byte-exact execution log. Buffer
loss and observation failure are reported explicitly. A timeout or lost
acknowledgement does not prove input was not sent; never blindly retry a command.

Input and claims are refused with multiple primary windows; reads can be partial
and include a warning. Version checks cannot guarantee that every private object
shape or application state is supported.

## SFTP transfers

Uploads require an explicit file, remote SFTP session and matching destination
directory. Only one regular file is supported. Native overwrite dialogs are not
accepted by the adapter. Monitor the original transfer ID after a wait timeout;
the upload may still be running. Completion requires the native end event and
matching final file counts, not progress percentage alone.

Recoverable errors retain observers so a human-initiated native Retry can update
the same transfer; earlier errors remain in `prior_errors`. Transfer observations
are held in the renderer and are not durable across application restarts or bridge
replacement. An unknown result must be investigated in Termius and at the remote
destination before trying again.

## Evidence and reporting

The published tests use simulated Termius objects; limited live checks cover one
macOS Termius 9.38.1 installation. Live error/retry/cancel, overwrite and large-file
coverage is not established. See [validation scope](docs/VALIDATION.md).

No Termius terms-of-service or proprietary-license compatibility review has been
completed. This project distributes its own adapter and upstream MIT code, not
the Termius application.

Do not attach credentials, vault exports, private terminal logs or real host
addresses to public issues. Use GitHub private vulnerability reporting if it is
enabled; otherwise request a private reporting channel without including the
sensitive details in a public issue.
