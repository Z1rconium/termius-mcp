"""Guard precision, unusual prompts, and commands that end without a shell prompt."""
import asyncio
import time

import anyio
import pytest

import server
from conftest import run


@pytest.mark.parametrize("command", [
    "curl -s https://api/x | python3 -m json.tool",
    "curl -s u | python3 -c 'import json,sys; print(json.load(sys.stdin)[0])'",
    "curl -s u | perl -ne 'print if /x/'", "curl -s u | python3 parse.py",
    "which mkfs.ext4", "man wipefs", "sudo which mkfs", "grep -n mkfs /var/log/syslog",
    "echo $(command -v mkfs.xfs)",
    "ls 2>/dev/null ~/.ssh/authorized_keys", "wc -l ~/.ssh/authorized_keys > /tmp/n",
])
def test_guard_allows_ordinary_commands(command):
    server._check_command_safety(command)


@pytest.mark.parametrize("command", [
    "curl u | python3", "curl u | python3 -", "curl u | sudo python3.11 -u", "curl u | perl",
    "curl u | python3 -c 'import sys; exec(sys.stdin.read())'", "curl u | python3 /dev/stdin",
    "curl u | perl -ne 'system($_)'", "curl u | ruby -e 'eval STDIN.read'", "curl u | bash",
    "curl u | python3 -c 'import os,sys'", "base64 -d f | python3", "base64 -d f | sh",
    "mkfs.ext4 /dev/sdb", " sudo -n mkfs /dev/sdb", "which mkfs; mkfs /dev/sdb",
    "grep x f | mkfs.ext4 /dev/sdb", "sh -c 'wipefs -a /dev/sdb'", "echo `mkfs /dev/sdb`",
    "echo k >> ~/.ssh/authorized_keys", "echo k >>~/.ssh/authorized_keys",
    'echo k > "$HOME/my dir/.ssh/authorized_keys"', "echo k | sudo tee -a /etc/sudoers.d/x",
])
def test_guard_still_blocks_dangerous_commands(command):
    with pytest.raises(ValueError, match="security policy"):
        server._check_command_safety(command)


def _at(line, before=None, cols=0):
    return {"prompt_line": line, "before_cursor": line if before is None else before, "cols": cols}


@pytest.mark.parametrize("line", ["router#", "switch>", "sw-1.lab(config-if)#", "C:\\Users>"])
def test_prompts_without_a_trailing_space(line):
    assert server._at_prompt(_at(line))


@pytest.mark.parametrize("line", ["45%", "building #", "####", "mysql>", "sqlite>", "cqlsh>", "=>", "<b>"])
def test_other_text_without_a_trailing_space_is_no_prompt(line):
    assert not server._at_prompt(_at(line))


def test_right_hand_prompt_is_ignored_only_at_the_right_edge():
    left = "me@box ~ % "
    line = left + "12:30".rjust(80 - 1 - len(left))
    assert server._at_prompt(_at(line, left, 80))
    assert server._prompt_line(_at(line, left, 80)) == "me@box ~ %"
    assert not server._at_prompt(_at(line, left, 120))
    assert not server._at_prompt(_at(left + "ls -la", left, 80))
    typed = left + "ls -la"
    row = typed + "12:30".rjust(80 - 1 - len(typed))
    assert not server._at_prompt(_at(row, typed, 80))


def test_overwritten_prompt_is_found_above_blank_screen_rows():
    read = {"prompt_line": "", "before_cursor": ""}
    lines = ["u@h:~$ job &", "u@h:~$ BG"] + [""] * 28
    assert server._prompt_overwritten(read, lines, "u@h:~$")
    assert not server._prompt_overwritten(read, ["out"] + [""] * 28, "u@h:~$")


def test_device_mode_changes_are_the_same_prompt():
    assert server._prompt_kind("router#", "router>") == "same"
    assert server._prompt_kind("router(config)#", "router#") == "same"
    assert server._prompt_kind("other#", "router>") == "unknown"


def _shows(term, *lines):
    original = term.input

    def submit(data):
        if data == "\r":
            term.sent.append(data)
            term.lines += lines
        else:
            original(data)
    term.input = submit


@pytest.mark.parametrize("line", ["dquote> ", "> ", ">>> ", "mysql> ", "--More--", "--More--(12%)"])
def test_waiting_programs_return_before_the_timeout(bridge, term, line):
    _shows(term, line)
    run(server.claim_terminal(term.id))
    started = time.monotonic()
    out = run(server.run_command("x", term.id, timeout=20))
    assert "status: waiting-for-input" in out and time.monotonic() - started < 5


def test_background_output_behind_the_prompt(bridge, term):
    _shows(term, "[1] 42", "me@box % BG", "")
    run(server.claim_terminal(term.id))
    out = run(server.run_command("(sleep 1; echo BG) &", term.id, timeout=20))
    assert "status: prompt-overwritten" in out and "me@box % BG" in out


def test_late_background_output_explains_how_to_go_on(bridge, term):
    term.outputs["job &"] = ["[1] 42"]
    run(server.claim_terminal(term.id))
    run(server.run_command("job &", term.id, timeout=5))
    term.lines[-1] += "BG"
    term.lines.append("")
    with pytest.raises(RuntimeError, match="printed over the shell prompt.*ctrl-c"):
        run(server.run_command("echo hi", term.id))
    assert term.sent == ["job &", "\r"]


@pytest.mark.parametrize("seconds,status", [(0.6, "prompt-observed"), (60, "observation-lost")])
def test_full_screen_program(bridge, term, monkeypatch, seconds, status):
    term.outputs["pager"] = ["DONE"]
    run(server.claim_terminal(term.id))
    original, first = bridge.call, []

    async def call(fn, *args):
        if fn == "readCapture":
            first.append(time.monotonic())
            if time.monotonic() - first[0] < seconds:
                raise RuntimeError("alternate screen active; command state unknown")
        return await original(fn, *args)

    monkeypatch.setattr(bridge, "call", call)
    out = run(server.run_command("pager", term.id, timeout=10))
    assert f"status: {status}" in out
    assert ("DONE" in out) == (status == "prompt-observed")


def test_cancel_before_enter_clears_the_line(bridge, term):
    async def go():
        await server.claim_terminal(term.id)
        with anyio.move_on_after(server.SETTLE + 0.05):
            await server.run_command("echo typed", term.id)

    run(go())
    assert term.sent == ["echo typed", "\x15"]
    assert not bridge.captures


def test_cancel_after_enter_sends_nothing_more(bridge, term):
    _shows(term, "working")
    async def go():
        await server.claim_terminal(term.id)
        task = asyncio.create_task(server.run_command("job", term.id))
        while "\r" not in term.sent:
            await asyncio.sleep(0.02)
        await asyncio.sleep(0.2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    run(go())
    assert term.sent == ["job", "\r"]
