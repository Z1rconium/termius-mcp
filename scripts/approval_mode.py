#!/usr/bin/env python3
"""Switch whether Claude Code and Codex ask before the nine acting Termius tools.

    approval_mode.py status         show the current mode of each client
    approval_mode.py ask            ask before each call
    approval_mode.py all-approved   run them without asking

The question is the client's, not the server's, so this edits the clients' own settings:
~/.claude/settings.json and ~/.codex/config.toml, for a server registered as "termius".
Nothing else in them changes, and the previous file is kept as *.bak-approval-mode.
Turning the questions off needs a "yes" typed at a terminal, so that a person does it
and not an agent. Requires Python 3.11+.
"""
import json
import os
import re
import sys
import tempfile
import tomllib
from pathlib import Path

SERVER = "termius"
PLUGIN = "termius-mcp"
TOOLS = ("run_command", "send_text", "send_key", "connect_host", "open_sftp", "sftp_upload",
         "close_terminal", "switch_terminal", "list_keychain")
RULES = tuple(f"mcp__{SERVER}__{tool}" for tool in TOOLS)
PLUGIN_RULES = tuple(f"mcp__plugin_{PLUGIN}_{SERVER}__{tool}" for tool in TOOLS)
MODES = ("ask", "all-approved")
CODEX_VALUE = {"ask": "prompt", "all-approved": "approve"}
_TOML_HEADER_RE = re.compile(
    r"^[ \t]*\[+[ \t]*[A-Za-z0-9_.\"'-]+(?:[ \t]*\.[ \t]*[A-Za-z0-9_.\"'-]+)*[ \t]*\]+[ \t]*(?:#.*)?$",
    re.M,
)


def claude_path() -> Path:
    return Path.home() / ".claude" / "settings.json"


def claude_global_path() -> Path:
    return Path.home() / ".claude.json"


def codex_path() -> Path:
    return Path.home() / ".codex" / "config.toml"


# ---- Claude Code -------------------------------------------------------------

def _claude_has_standalone_server() -> bool:
    raw = _read(claude_global_path())
    if raw is None:
        return False
    try:
        data = json.loads(raw)
    except ValueError:
        return False
    if not isinstance(data, dict):
        return False
    if isinstance(data.get("mcpServers"), dict) and SERVER in data["mcpServers"]:
        return True
    projects = data.get("projects")
    if isinstance(projects, dict):
        return any(isinstance(proj, dict) and isinstance(proj.get("mcpServers"), dict)
                   and SERVER in proj["mcpServers"] for proj in projects.values())
    return False


def _claude_rule_sets(data: dict) -> list[tuple[str, tuple[str, ...]]]:
    permissions = data.get("permissions", {})
    entries = [str(r) for bucket in ("allow", "ask", "deny") for r in permissions.get(bucket, [])]
    enabled = data.get("enabledPlugins", {})
    plugin_on = (
        any((k == PLUGIN or k.startswith(f"{PLUGIN}@")) and bool(v) for k, v in enabled.items())
        or any(r.startswith(f"mcp__plugin_{PLUGIN}_{SERVER}") for r in entries)
    )
    standalone_on = (
        any(r.startswith(f"mcp__{SERVER}") for r in entries)
        or _claude_has_standalone_server()
    )
    if plugin_on and standalone_on:
        return [(f"mcp__{SERVER}", RULES), (f"mcp__plugin_{PLUGIN}_{SERVER}", PLUGIN_RULES)]
    if plugin_on:
        return [(f"mcp__plugin_{PLUGIN}_{SERVER}", PLUGIN_RULES)]
    return [(f"mcp__{SERVER}", RULES)]


def _matches_rule(entry: str, prefix: str, rule: str) -> bool:
    return entry in (rule, f"{prefix}__*", prefix)


def claude_mode(text: str) -> str:
    data = json.loads(text)
    permissions = data.get("permissions", {})
    targets = [(p, r) for p, rules in _claude_rule_sets(data) for r in rules]
    deny = permissions.get("deny", [])
    ask = permissions.get("ask", [])
    allow = permissions.get("allow", [])
    denied = [r for p, r in targets if any(_matches_rule(e, p, r) for e in deny)]
    asked = [r for p, r in targets if r not in denied and any(_matches_rule(e, p, r) for e in ask)]
    allowed = [r for p, r in targets if r not in denied and r not in asked
               and any(_matches_rule(e, p, r) for e in allow)]
    if denied:
        if len(denied) == len(targets):
            return f"denied ({len(denied)} of {len(targets)} tools in deny)"
        if len(asked) + len(denied) == len(targets) and asked:
            return f"ask ({len(denied)} denied)"
        return f"mixed ({len(asked)} ask, {len(denied)} denied of {len(targets)} tools)"
    if len(asked) == len(targets):
        return "ask"
    if not asked and len(allowed) == len(targets):
        return "all-approved"
    return f"mixed ({len(asked)} of {len(targets)} tools have an ask rule)"


def claude_text(text: str, mode: str) -> str:
    data = json.loads(text)
    rule_sets = _claude_rule_sets(data)
    permissions = data.setdefault("permissions", {})
    ask = list(permissions.get("ask", []))
    if mode == "ask":
        for _, rules in rule_sets:
            ask.extend(r for r in rules if r not in ask)                # ask outranks allow
        permissions["ask"] = ask
    else:
        drop = {r for _, rules in rule_sets for r in rules}
        permissions["ask"] = [r for r in ask if r not in drop]
        allow = list(permissions.get("allow", []))
        changed = False
        for prefix, rules in rule_sets:
            if f"{prefix}__*" not in allow and prefix not in allow:
                missing = [r for r in rules if r not in allow]
                if missing:
                    allow.extend(missing)
                    changed = True
        if changed:
            permissions["allow"] = allow
    eol = "\r\n" if "\r\n" in text else "\n"
    out = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    return out.replace("\n", eol)


# ---- Codex -------------------------------------------------------------------

def _codex_server(text: str) -> dict | None:
    return tomllib.loads(text).get("mcp_servers", {}).get(SERVER)


def codex_mode(text: str) -> str | None:
    """None when Codex has no server of this name."""
    server = _codex_server(text)
    if server is None:
        return None
    values = [server.get("tools", {}).get(t, {}).get("approval_mode") for t in TOOLS]
    for mode, value in CODEX_VALUE.items():
        if all(v == value for v in values):
            return mode
    return "mixed or default"


def codex_text(text: str, mode: str) -> str:
    value = CODEX_VALUE[mode]
    line = f'approval_mode = "{value}"'
    eol = "\r\n" if "\r\n" in text else "\n"
    new = text.replace("\r\n", "\n")
    for tool in TOOLS:
        header = re.search(rf"^\[mcp_servers\.{SERVER}\.tools\.{tool}\][ \t]*(?:#.*)?$", new, re.M)
        if not header:
            sections = list(re.finditer(
                rf"^\[mcp_servers\.{SERVER}(?:\.[^\]]+)?\][ \t]*(?:#.*)?$", new, re.M))
            if sections:
                next_table = _TOML_HEADER_RE.search(new, sections[-1].end())
                if next_table:
                    before = new[:next_table.start()].rstrip("\n")
                    after = new[next_table.start():]
                    new = f"{before}\n\n[mcp_servers.{SERVER}.tools.{tool}]\n{line}\n\n{after}"
                    continue
            new = new.rstrip("\n") + f"\n\n[mcp_servers.{SERVER}.tools.{tool}]\n{line}\n"
            continue
        next_table = _TOML_HEADER_RE.search(new, header.end())
        end = next_table.start() if next_table else len(new)
        body, found = re.subn(r"^approval_mode[ \t]*=.*$", line, new[header.end():end], flags=re.M)
        if not found:
            body = "\n" + line + body
        new = new[:header.end()] + body + new[end:]
    # A textual edit keeps comments and layout; prove it changed these keys and no other.
    wanted = tomllib.loads(text)
    tools = wanted["mcp_servers"][SERVER].setdefault("tools", {})
    for tool in TOOLS:
        tools.setdefault(tool, {})["approval_mode"] = value
    result = new.replace("\n", eol)
    if tomllib.loads(result) != wanted:
        raise RuntimeError("could not edit the Codex config safely; nothing was changed")
    return result


# ---- files -------------------------------------------------------------------

def _write(path: Path, text: str) -> None:
    path = path.resolve()                     # keep a symlinked dotfile a symlink
    old = path.read_bytes()
    data = text.encode("utf-8")
    if old == data:
        return
    backup = path.with_name(path.name + ".bak-approval-mode")
    bfd, btmp = tempfile.mkstemp(dir=path.parent)        # created 0600
    try:
        with os.fdopen(bfd, "wb") as f:
            f.write(old)
        os.replace(btmp, backup)
    except BaseException:
        Path(btmp).unlink(missing_ok=True)
        raise
    fd, tmp = tempfile.mkstemp(dir=path.parent)          # created 0600
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _read(path: Path) -> str | None:
    try:
        return path.read_bytes().decode("utf-8")
    except FileNotFoundError:
        return None


def _clients():
    """(name, path, text, mode-of-text, text-in-mode) for each client that is set up."""
    text = _read(claude_path())
    if text is not None:
        yield "Claude Code", claude_path(), text, claude_mode(text), claude_text
    text = _read(codex_path())
    if text is not None and codex_mode(text) is not None:
        yield "Codex", codex_path(), text, codex_mode(text), codex_text


def _confirm_at_terminal(prompt: str) -> bool:
    if not sys.stdin.isatty():
        print("Refused: run this yourself in a terminal; it asks you to type yes.")
        return False
    return input(prompt).strip().lower() == "yes"


def main(argv: list[str] | None = None, confirm=_confirm_at_terminal) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or args[0] not in (*MODES, "status"):
        print(__doc__)
        return 2
    clients = list(_clients())
    if not clients:
        print("No Claude Code or Codex settings found.")
        return 1
    if args[0] == "status":
        for name, path, _, mode, _ in clients:
            print(f"{name}: {mode}  ({path})")
        return 0
    mode = args[0]
    # Build every new file before writing any, so a bad one leaves all as they were.
    edits = [(name, path, edit(text, mode)) for name, path, text, _, edit in clients]
    if mode == "all-approved" and not confirm(
            f"{', '.join(n for n, _, _ in edits)} will run these without asking you: "
            f"{', '.join(TOOLS)}.\nType yes to continue: "):
        print("Nothing was changed.")
        return 1
    for name, path, text in edits:
        _write(path, text)
        print(f"{name}: {mode}")
    print("Start a new session in each client for this to take effect everywhere.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
