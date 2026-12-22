"""scripts/approval_mode.py, run against settings files in a throwaway home."""
import json
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "approval_mode.py"
sys.path.insert(0, str(SCRIPT.parent))
import approval_mode as am  # noqa: E402

CODEX = """# my config
model = "x"

[mcp_servers.termius]
command = "py"

[mcp_servers.termius.env]
TERMIUS_HOSTKEY = "ask"   # keep

[mcp_servers.termius.tools.run_command]
approval_mode = "prompt"

[mcp_servers.other]
command = "o"
"""


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".codex").mkdir()
    am.claude_path().write_text(json.dumps({"model": "m", "permissions": {
        "allow": ["mcp__termius__*", "Bash(ls)"], "ask": ["Bash(rm:*)", *am.RULES]}}), encoding="utf-8")
    am.codex_path().write_text(CODEX, encoding="utf-8")
    return tmp_path


def settings():
    return json.loads(am.claude_path().read_text(encoding="utf-8"))


def codex():
    return tomllib.loads(am.codex_path().read_text(encoding="utf-8"))


def modes(capsys):
    capsys.readouterr()
    assert am.main(["status"]) == 0
    return [line.split("  (")[0] for line in capsys.readouterr().out.splitlines()]


def test_switching_both_ways_changes_only_the_approval_settings(home, capsys):
    assert am.main(["all-approved"], confirm=lambda prompt: True) == 0
    assert settings()["permissions"] == {"allow": ["mcp__termius__*", "Bash(ls)"], "ask": ["Bash(rm:*)"]}
    assert settings()["model"] == "m"
    server = codex()["mcp_servers"]["termius"]
    assert server["tools"] == {t: {"approval_mode": "approve"} for t in am.TOOLS}
    assert server["env"] == {"TERMIUS_HOSTKEY": "ask"}
    assert "# my config" in am.codex_path().read_text(encoding="utf-8")
    assert codex()["mcp_servers"]["other"] == {"command": "o"}
    assert modes(capsys) == ["Claude Code: all-approved", "Codex: all-approved"]

    # tightening needs no confirmation
    assert am.main(["ask"], confirm=lambda prompt: pytest.fail("asked")) == 0
    assert set(am.RULES) <= set(settings()["permissions"]["ask"])
    assert modes(capsys) == ["Claude Code: ask", "Codex: ask"]


def test_nothing_changes_without_the_yes(home):
    before = am.claude_path().read_bytes(), am.codex_path().read_bytes()
    assert am.main(["all-approved"], confirm=lambda prompt: False) == 1
    assert (am.claude_path().read_bytes(), am.codex_path().read_bytes()) == before


def test_without_a_terminal_it_refuses(home):
    before = am.claude_path().read_bytes()
    res = subprocess.run([sys.executable, str(SCRIPT), "all-approved"], input="yes\n",
                         capture_output=True, text=True, timeout=60)
    assert res.returncode == 1 and "Refused" in res.stdout
    assert am.claude_path().read_bytes() == before


def test_the_previous_file_is_kept(home):
    before = am.codex_path().read_bytes()
    am.main(["all-approved"], confirm=lambda prompt: True)
    assert Path(f"{am.codex_path()}.bak-approval-mode").read_bytes() == before


def test_without_a_wildcard_the_tools_are_allowed_by_name(home):
    am.claude_path().write_text(json.dumps({"permissions": {"ask": list(am.RULES)}}), encoding="utf-8")
    am.main(["all-approved"], confirm=lambda prompt: True)
    assert settings()["permissions"] == {"ask": [], "allow": list(am.RULES)}


@pytest.mark.parametrize("config", [None, 'model = "x"\n'])
def test_a_client_without_the_server_is_left_alone(home, config):
    if config is None:
        am.codex_path().unlink()
    else:
        am.codex_path().write_text(config, encoding="utf-8")
    assert am.main(["all-approved"], confirm=lambda prompt: True) == 0
    assert (am.codex_path().read_text(encoding="utf-8") if config else am.codex_path().exists()) \
        == (config or False)


def test_an_uneditable_codex_config_leaves_both_files(home):
    am.codex_path().write_text(
        '[mcp_servers]\ntermius = { command = "py" }\n', encoding="utf-8")   # inline table
    before = am.claude_path().read_bytes()
    with pytest.raises((RuntimeError, tomllib.TOMLDecodeError)):
        am.main(["all-approved"], confirm=lambda prompt: True)
    assert am.claude_path().read_bytes() == before


def test_plugin_rules_are_switched_when_plugin_is_enabled(home, capsys):
    am.claude_path().write_text(json.dumps({
        "enabledPlugins": {"termius-mcp@termius-mcp": True},
        "permissions": {"allow": [], "ask": []},
    }), encoding="utf-8")
    assert am.main(["ask"]) == 0
    assert set(am.PLUGIN_RULES) <= set(settings()["permissions"]["ask"])
    assert not (set(am.RULES) & set(settings()["permissions"]["ask"]))
    assert "Claude Code: ask" in modes(capsys)
    assert am.main(["all-approved"], confirm=lambda prompt: True) == 0
    assert set(am.PLUGIN_RULES) <= set(settings()["permissions"]["allow"])
    assert "Claude Code: all-approved" in modes(capsys)


def test_deny_rules_are_reported_and_never_removed(home, capsys):
    denied_tool = am.RULES[0]
    am.claude_path().write_text(json.dumps({
        "permissions": {"allow": ["mcp__termius__*"], "ask": list(am.RULES), "deny": [denied_tool]},
    }), encoding="utf-8")
    assert am.main(["all-approved"], confirm=lambda prompt: True) == 0
    assert settings()["permissions"]["deny"] == [denied_tool]
    status = modes(capsys)[0]
    assert "all-approved" not in status and "denied" in status


def test_missing_codex_tool_tables_group_before_other_servers_with_multiline_arrays(home):
    cfg = """[mcp_servers.termius]
command = "py"
enabled_tools = [
  "list_hosts",
  "run_command",
]

[mcp_servers.termius.tools.run_command]
approval_mode = "prompt"

[mcp_servers.other]
command = "o"
"""
    am.codex_path().write_text(cfg, encoding="utf-8")
    out = am.codex_text(cfg, "all-approved")
    assert out.index("[mcp_servers.termius.tools.send_text]") < out.index("[mcp_servers.other]")
    parsed = tomllib.loads(out)
    assert parsed["mcp_servers"]["termius"]["tools"] == {t: {"approval_mode": "approve"} for t in am.TOOLS}
    assert parsed["mcp_servers"]["other"] == {"command": "o"}


def test_noop_write_preserves_existing_backup(home):
    am.main(["all-approved"], confirm=lambda prompt: True)
    backup = Path(f"{am.codex_path()}.bak-approval-mode")
    saved = backup.read_bytes()
    assert am.main(["all-approved"], confirm=lambda prompt: True) == 0
    assert backup.read_bytes() == saved


def test_crlf_configs_keep_crlf_and_switch_cleanly(home, capsys):
    claude_crlf = (json.dumps({"model": "m", "permissions": {
        "allow": ["mcp__termius__*"], "ask": list(am.RULES)}}, indent=2) + "\n").replace("\n", "\r\n").encode("utf-8")
    codex_crlf = CODEX.replace("\n", "\r\n").encode("utf-8")
    am.claude_path().write_bytes(claude_crlf)
    am.codex_path().write_bytes(codex_crlf)

    assert am.main(["all-approved"], confirm=lambda prompt: True) == 0
    assert modes(capsys) == ["Claude Code: all-approved", "Codex: all-approved"]
    for path in (am.claude_path(), am.codex_path()):
        raw = path.read_bytes()
        assert b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b"")

    assert am.main(["all-approved"], confirm=lambda prompt: True) == 0
    assert Path(f"{am.codex_path()}.bak-approval-mode").read_bytes() == codex_crlf

    assert am.main(["ask"]) == 0
    assert modes(capsys) == ["Claude Code: ask", "Codex: ask"]
