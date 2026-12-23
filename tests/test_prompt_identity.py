"""Which prompt a command came back to: output glued to it, and programs that ask."""
import pytest

import server
from conftest import run

BASE = "deploy@web-1:~$"


@pytest.fixture
def shell(bridge, term):
    term.prompt, term.lines = BASE, [BASE + " "]
    run(server.claim_terminal(term.id))
    return term


def shows(term, *lines):
    """Enter leaves exactly these lines; the cursor sits at the end of the last one."""
    original = term.input

    def submit(data):
        if data == "\r":
            term.sent.append(data)
            term.lines += lines
        else:
            original(data)
    term.input = submit


@pytest.mark.parametrize("glued", ['{"ok":true}', "cost $ 5", "last ", "100%"])
def test_output_without_final_newline_is_kept(shell, glued):
    shows(shell, "first", glued + BASE + " ")
    out = run(server.run_command("cat f", shell.id, timeout=5))
    assert "status: prompt-observed" in out
    assert out.split("\n", 2)[2] == "first\n" + glued


def test_command_after_glued_prompt_still_runs(shell):
    shows(shell, "cost $ 5" + BASE + " ")
    run(server.run_command("cat f", shell.id, timeout=5))
    del shell.input
    # FakeTerm finds the command by prompt length, so give it a clean line's worth.
    shell.prompt = "cost $ 5" + BASE
    shell.outputs["echo hi"] = ["hi"]
    original = shell.input

    def submit(data):
        original(data)
        if data == "\r":
            shell.lines[-1] = BASE + " "
    shell.input = submit
    assert run(server.run_command("echo hi", shell.id, timeout=5)).endswith("\nhi")


def test_same_user_and_host_in_another_directory_is_dropped(shell):
    shows(shell, "deploy@web-1:/tmp$ ")
    out = run(server.run_command("cd /tmp", shell.id, timeout=5))
    assert out.endswith("(no output)") and "new prompt" not in out


def test_custom_prompt_stays_trusted_after_cd(shell):
    shell.prompt, shell.lines = "proj $", ["proj $ "]
    shows(shell, "xsrc $ ")                     # cd ../src && printf x
    out = run(server.run_command("cd ../src && printf x", shell.id, timeout=5))
    assert "[new prompt:" in out and out.splitlines()[-1] == "xsrc $"
    server._require_trusted_prompt(shell.id, "xsrc $")
    server._require_trusted_prompt(shell.id, "src $")
    with pytest.raises(RuntimeError, match="nothing was sent"):
        server._require_trusted_prompt(shell.id, "Volume to use #")


def test_new_shell_prompt_is_shown_and_accepted(shell):
    shows(shell, "root@web-1:~# ")
    out = run(server.run_command("sudo -i", shell.id, timeout=5))
    assert "status: prompt-observed" in out and "[new prompt:" in out
    assert out.splitlines()[-1] == "root@web-1:~#"
    server._require_trusted_prompt(shell.id, "root@web-1:~#")


def test_program_question_is_not_taken_for_the_shell(shell):
    shows(shell, "Volume to use # ")
    out = run(server.run_command("ask", shell.id, timeout=6))
    assert "status: prompt-changed" in out and out.splitlines()[-1] == "Volume to use #"
    sent = list(shell.sent)
    for call in (lambda: server.run_command("echo next", shell.id),
                 lambda: server.send_text("echo next", shell.id),
                 lambda: server.send_key("enter", shell.id)):
        with pytest.raises(RuntimeError, match="nothing was sent"):
            run(call())
    assert shell.sent == sent
    del shell.input
    shell.prompt = "Volume to use #"
    out = run(server.run_command("echo next", shell.id, timeout=5, accept_prompt=True))
    assert "status: prompt-observed" in out


@pytest.mark.parametrize("line,base,command,kind", [
    ("$", "$", "", "same"),
    ("foo$", "$", "", "shell"),
    ("Cost in $", "$", "", "unknown"),
    ("src $", "proj $", "cd ../src", "shell"),
    ("proj (main *) $", "proj (main) $", "touch x", "shell"),
    ("(venv) " + BASE, BASE, "", "glued"),
    ("➜  repo git:(main) ✗", "➜  ~", "cd repo", "shell"),
    ("bash-5.2$", BASE, "bash", "shell"),
    ("cqlsh>", BASE, "cqlsh", "unknown"),
    ("SQL>", "PS C:\\>", "sqlplus", "unknown"),
])
def test_prompt_kind(line, base, command, kind):
    assert server._prompt_kind(line, base, command) == kind


@pytest.mark.parametrize("command", [
    "!echo", "!!", 'echo "Hello World!" done', 'echo "x!echo"', "echo \"it's !ls\"",
    "echo '!ok' !bad", "^old^new", 'echo "#!/bin/sh"', "echo $!!", "echo a;!-2",
])
def test_history_expansion_is_refused(shell, command):
    with pytest.raises(ValueError, match="history expansion"):
        run(server.run_command(command, shell.id))
    with pytest.raises(ValueError, match="history expansion"):
        run(server.send_text(command, shell.id))
    assert shell.sent == []


@pytest.mark.parametrize("command", [
    "! grep -q x f", "[ a != b ]", "echo 'Hello!x'", r"echo \!x", "sleep 1 & echo $!; wait $!",
    'echo "${!HOME}"', "echo done!", "echo $'x!y'", "if ! true; then echo no; fi", "grep ^a f",
])
def test_harmless_exclamation_marks_are_allowed(command):
    server._check_history_expansion(command)
