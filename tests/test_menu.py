import contextlib
import shutil
from pathlib import Path

import click
import pytest
from click.testing import CliRunner

from hsrules import cli, menu, ui
from hsrules.cli import main

BOARD = Path(__file__).parent / "boards" / "usb_skewed" / "usb_skewed.kicad_pcb"


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """A folder with one board in it, and a menu whose answers come from the test."""
    shutil.copy(BOARD, tmp_path / "x.kicad_pcb")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(menu, "_session", {})
    return tmp_path


def answers(monkeypatch, *given):
    """Make the menus answer from this list, in order. Returns what each one was asked."""
    queue, asked = list(given), []

    def reply(message, choices=None, *rest, **kw):
        asked.append((message, choices))
        return queue.pop(0)
    for name in ("pick", "pick_many", "ask_line"):
        monkeypatch.setattr(menu, name, reply)
    return asked


def test_no_command_outside_a_terminal_shows_help():
    r = CliRunner().invoke(main, [])
    assert r.exit_code == 0 and "Commands:" in r.output and "arrow keys" in r.output


def test_doctor_lists_the_checks():
    r = CliRunner().invoke(main, ["doctor"])
    assert r.exit_code == 0 and "Built-in interfaces" in r.output and "kicad-cli" in r.output


def test_a_command_without_a_board_runs_straight_away(monkeypatch):
    answers(monkeypatch, "interfaces")
    assert menu.choose() == ["interfaces"]


def test_quit_and_ctrl_c_leave(monkeypatch):
    answers(monkeypatch, "quit")
    assert menu.choose() is None
    answers(monkeypatch, None)
    assert menu.choose() is None


def test_help_explains_every_word_then_asks_again(monkeypatch, capsys):
    answers(monkeypatch, "help", "quit")
    assert menu.choose() is None
    out = capsys.readouterr().out
    assert all(word in out for word, *_ in menu.ACTIONS)


def test_check_asks_for_the_board_and_the_interface(folder, monkeypatch):
    asked = answers(monkeypatch, "check", str(folder / "x.kicad_pcb"), "usb2")
    assert menu.choose() == ["check", str(folder / "x.kicad_pcb"), "--for", "usb2"]
    interfaces = [label for label, _ in asked[-1][1]]
    assert interfaces[0].startswith("usb2  found on your board")


def test_going_back_returns_to_the_main_menu(folder, monkeypatch):
    answers(monkeypatch, "check", menu.BACK, "scan", None, "quit")
    assert menu.choose() is None  # the scan board question was cancelled, then quit


def test_rules_asks_for_layer_details_and_offers_the_boards_own_height(folder, monkeypatch):
    asked = answers(monkeypatch, "rules", str(folder / "x.kicad_pcb"), ["usb2"], True, "outer", "0.2", "0.25")
    words = menu.choose()
    assert words[-6:] == ["--layer", "outer", "--height", "0.2", "--gap", "0.25"]
    assert words[:2] == ["rules", str(folder / "x.kicad_pcb")] and "--for" in words


def test_rules_can_skip_the_width_rules(folder, monkeypatch):
    answers(monkeypatch, "rules", str(folder / "x.kicad_pcb"), ["usb2"], False)
    assert "--layer" not in menu.choose()


def test_a_wrong_path_is_refused_with_a_reason():
    assert menu._is_board("notes.txt") == "That is not a .kicad_pcb file"
    assert menu._is_board("missing.kicad_pcb") == "I cannot find that file"
    assert menu._is_board(f'"{BOARD}"') is True  # Windows "Copy as path" adds quotes


def test_numbers_are_checked_where_they_are_typed():
    assert menu._positive("0.2") is True
    assert "number" in menu._positive("abc") and "greater than 0" in menu._positive("-1")


def test_a_failed_match_is_fixed_by_asking_for_part_of_the_name(monkeypatch):
    answers(monkeypatch, "DATA", "  ")
    assert menu.recover(["check", "b", "--for", "pcie"], "No net pairs matching ...") == \
        ["check", "b", "--for", "pcie", "--match", "*DATA*"]
    assert menu.recover(["check", "b"], "No net pairs matching ...") is None


def test_an_existing_rules_file_can_be_replaced(monkeypatch):
    answers(monkeypatch, True, False)
    assert menu.recover(["rules", "b"], "b.kicad_dru already exists") == ["rules", "b", "--force"]
    assert menu.recover(["rules", "b"], "b.kicad_dru already exists") is None
    assert menu.recover(["scan", "b"], "something else") is None


def test_the_screen_retries_a_check_after_the_fix(folder, monkeypatch):
    """The whole loop: a wrong interface fails, the person types part of the name, and it runs."""
    board = str(folder / "x.kicad_pcb")
    wanted = iter([["check", board, "--for", "pcie"], None])
    monkeypatch.setattr(cli, "interactive", lambda: True)
    monkeypatch.setattr(cli, "choose", lambda: next(wanted))
    monkeypatch.setattr(click, "pause", lambda *a, **k: None)
    answers(monkeypatch, "USB")
    r = CliRunner().invoke(main, [])
    assert "hsrules" in r.output and "No net pairs" in r.output and "Check: pcie" in r.output


@contextlib.contextmanager
def real_keys(monkeypatch, *typed):
    """The real menus, fed with key presses one prompt at a time."""
    from prompt_toolkit.input import create_pipe_input
    from prompt_toolkit.output import DummyOutput
    queue = list(typed)

    def press(real):
        def run(*a, **k):
            with create_pipe_input() as pipe:
                pipe.send_text(queue.pop(0))
                return real(*a, input=pipe, output=DummyOutput(), **k)
        return run
    for name in ("pick", "pick_many", "ask_line"):
        monkeypatch.setattr(menu, name, press(getattr(ui, name)))
    yield queue


def test_real_arrow_keys_and_typed_words_drive_the_whole_flow(folder, monkeypatch):
    # type "che" for check, Enter on the only board, down + Enter picks the second interface
    with real_keys(monkeypatch, "che\r", "\r", "\x1b[B\r") as left:
        words = menu.choose()
    assert not left
    assert words[:2] == ["check", str(folder / "x.kicad_pcb")] and words[2] == "--for" and words[3] != "usb2"


def test_an_unreadable_board_is_explained_and_the_menu_stays_open(folder, monkeypatch, capsys):
    broken = folder / "bad.kicad_pcb"
    broken.write_text("(kicad_pcb (net 0", encoding="utf-8")
    answers(monkeypatch, "check", str(broken), "quit")
    assert menu.choose() is None
    assert "Cannot read bad.kicad_pcb" in capsys.readouterr().out
