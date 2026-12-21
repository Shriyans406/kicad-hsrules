import contextlib

import click
import pytest

from hsrules.ui import ask, hint, table


def test_ask_returns_a_given_value_without_asking():
    assert ask("Height", 0.2, "--height", kind=float) == 0.2


def test_ask_names_the_option_when_not_in_a_terminal():
    with pytest.raises(click.UsageError, match="--height is required"):
        ask("Height", None, "--height", kind=float)


def test_table_and_hint_print_their_text(capsys):
    table("Results", ["rule", "state"], [["skew", "[ok]PASS[/]"]])
    hint("Next: run it")
    out = capsys.readouterr().out
    assert "Results" in out and "skew" in out and "PASS" in out and "Next: run it" in out


def test_ask_uses_the_default_when_not_in_a_terminal():
    assert ask("Er", None, "--er", 4.3, float) == 4.3


@contextlib.contextmanager
def _typed(text):
    """Keys 'pressed' by a person, for the menus to read."""
    from prompt_toolkit.input import create_pipe_input
    from prompt_toolkit.output import DummyOutput
    with create_pipe_input() as pipe:
        pipe.send_text(text)
        yield {"input": pipe, "output": DummyOutput()}


MENU = [("See what is on my board  (scan)", "scan"), ("Check a routed board  (check)", "check"), ("Quit", "quit")]


def test_menu_works_with_arrow_keys_and_with_typing():
    from hsrules.ui import pick
    with _typed("\x1b[B\r") as k:
        assert pick("Now?", MENU, **k) == "check"
    with _typed("qui\r") as k:
        assert pick("Now?", MENU, **k) == "quit"
    with _typed("\x03") as k:
        assert pick("Now?", MENU, **k) is None


def test_several_can_be_ticked_and_a_bad_line_is_refused():
    from hsrules.ui import ask_line, pick_many
    with _typed(" \x1b[B\x1b[B \r") as k:
        assert pick_many("Which?", MENU, **k) == ["scan", "quit"]
    with _typed("\r\rabc\r") as k:
        assert ask_line("Name?", lambda t: True if t.strip() else "type something", **k) == "abc"


def test_banner_shows_the_name_and_version(capsys):
    from hsrules.ui import banner
    banner("9.9.9")
    out = capsys.readouterr().out
    assert "hsrules" in out and "9.9.9" in out and "arrow keys" in out
