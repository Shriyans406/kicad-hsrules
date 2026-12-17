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
