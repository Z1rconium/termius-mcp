"""Regressions: program output posing as a prompt, leaked key lines, a tab title taking
over a short session id, and recursive-delete spellings that slipped past the guard."""
import pytest

import server

KEY = [f"{i:02d}" + "A" * 62 for i in range(20)]
LOG = "2026 app: unrelated log line, printed mid-key!"


def _read(line):
    return {"prompt_line": line, "before_cursor": line}


@pytest.mark.parametrize("line", [
    "Downloading... 45% ", "Downloading... $ ", "Progress: 45% ", "45% ",
    "Fetching [=====>   ] 12.5% ", "Working... $ ", "######## ",
])
def test_program_output_is_not_a_prompt(line):
    assert not server._at_prompt(_read(line))
    assert not server._at_shell_line(_read(line))[0]


@pytest.mark.parametrize("line", [
    "u@h:~$ ", "root@web01:/var/log# ", "server01% ", "user@host 2024 % ", "# ",
])
def test_real_prompts_still_count(line):
    assert server._at_prompt(_read(line))


@pytest.mark.parametrize("command", [
    "rm -rf /etc/*", "rm -rf /home/user", "rm -rf /home/user/*", "rm -r -f //",
    "rm -rf //", 'rm -rf "$HOME"', "sudo rm -rf /./", "rm -rf /Users/someone/",
])
def test_recursive_delete_spellings_are_blocked(command):
    with pytest.raises(ValueError):
        server._check_command_safety(command)


@pytest.mark.parametrize("command", [
    "rm -rf /home/user/project/build", "rm -rf /var/tmp/cache", "rm -rf ./dist",
    "rm -rf ~/scratch",
])
def test_ordinary_recursive_delete_is_allowed(command):
    server._check_command_safety(command)


def test_pgp_private_key_block_is_redacted():
    text = "\n".join(["-----BEGIN PGP PRIVATE KEY BLOCK-----", "", *KEY, "=AbCd",
                      "-----END PGP PRIVATE KEY BLOCK-----"])
    assert server._redact_secrets(text) == "[REDACTED_PRIVATE_KEY]"


def test_log_line_inside_a_key_does_not_expose_the_rest():
    window = [*KEY[:5], LOG, *KEY[5:], "u@h $ "]
    out, _ = server._redact_lines(window, in_pem=True)
    assert out == ["[REDACTED_PRIVATE_KEY]", "u@h $ "]


@pytest.mark.parametrize("key", ["a", "aaa", "aaaa"])
def test_title_never_takes_over_a_short_id(key):
    sessions = [{"id": "aaaa1111", "name": "real", "title": "real", "address": ""},
                {"id": "bbbb2222", "name": "other", "title": key, "address": ""}]
    hits, _ = server._session_hits(sessions, key)
    assert [h["name"] for h in hits] != ["other"]
