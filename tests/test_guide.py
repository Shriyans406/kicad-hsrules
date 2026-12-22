import shutil
from pathlib import Path

import pytest

from hsrules import guide, menu

BOARDS = Path(__file__).parent / "boards"


@pytest.fixture
def board(tmp_path, monkeypatch):
    for ext in (".kicad_pcb", ".kicad_pro"):
        shutil.copy(BOARDS / "usb_skewed" / f"usb_skewed{ext}", tmp_path / f"usb_skewed{ext}")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(menu, "_session", {})
    return tmp_path / "usb_skewed.kicad_pcb"


def answers(monkeypatch, *given):
    queue, asked = list(given), []

    def reply(message, choices=None, *rest, **kw):
        asked.append((message, kw.get("default")))
        return queue.pop(0)
    for module, name in ((guide, "pick"), (menu, "pick"), (menu, "ask_line")):
        monkeypatch.setattr(module, name, reply)
    return asked


def recorder():
    ran = []
    return ran, lambda words: ran.append(words) or True


def test_planning_writes_the_rules_and_says_what_is_next(board, monkeypatch, capsys):
    asked = answers(monkeypatch, "planning", True, "outer", "0.2", "0.2")
    ran, run = recorder()
    guide.guide(run, str(board))
    assert [w[0] for w in ran] == ["scan", "rules"]
    assert ran[1][2:4] == ["--for", "usb2"] and ran[1][-2:] == ["--gap", "0.2"]
    assert asked[0][1] == "finished"  # the tracks are all there, so that is preselected
    assert "What to do next" in capsys.readouterr().out


def test_an_existing_rules_file_is_kept_unless_asked(board, monkeypatch):
    board.with_suffix(".kicad_dru").write_text("(version 1)\n")
    answers(monkeypatch, "planning", False)
    ran, run = recorder()
    guide.guide(run, str(board))
    assert [w[0] for w in ran] == ["scan"]


def test_a_board_without_fast_signals_explains_the_names_needed(tmp_path, monkeypatch, capsys):
    empty = tmp_path / "e.kicad_pcb"
    empty.write_text('(kicad_pcb (layers (0 "F.Cu" signal) (31 "B.Cu" signal)))', encoding="utf-8")
    monkeypatch.setattr(menu, "_session", {})
    ran, run = recorder()
    guide.guide(run, str(empty))
    assert "_P and _N" in capsys.readouterr().out and [w[0] for w in ran] == ["scan"]


def test_routing_checks_the_wires_and_explains_each_failure(board, monkeypatch, capsys):
    answers(monkeypatch, "routing", False)  # no width rules
    ran, run = recorder()
    guide.guide(run, str(board))
    out = capsys.readouterr().out
    assert [w[0] for w in ran] == ["scan", "rules"]
    assert "not the same length" in out and "/USB_P is the shorter one" in out and "Fix:" in out
    assert "jumps between layers too many times" in out


def test_back_at_the_stage_question_does_nothing_more(board, monkeypatch):
    answers(monkeypatch, menu.BACK)
    ran, run = recorder()
    guide.guide(run, str(board))
    assert [w[0] for w in ran] == ["scan"]


def test_finished_gives_a_verdict_saves_a_report_and_asks_kicad(board, monkeypatch, capsys):
    answers(monkeypatch, "finished", False, True)
    monkeypatch.setattr(guide, "find_kicad_cli", lambda: "kicad-cli")
    ran, run = recorder()
    guide.guide(run, str(board))
    assert [w[0] for w in ran] == ["scan", "rules", "drc"]
    assert board.with_name("hsrules-report-usb2.html").read_text(encoding="utf-8").startswith("<!")
    assert "Not ready: 2 of 2" in capsys.readouterr().out


def test_finished_without_kicad_still_checks(board, monkeypatch, capsys):
    answers(monkeypatch, "finished", False, False)
    monkeypatch.setattr(guide, "find_kicad_cli", lambda: None)
    ran, run = recorder()
    guide.guide(run, str(board))
    assert [w[0] for w in ran] == ["scan", "rules"]
    assert "skipped" in capsys.readouterr().out and not board.with_name("hsrules-report-usb2.html").exists()


def test_the_guide_command_runs_the_real_commands(board, monkeypatch):
    from click.testing import CliRunner

    from hsrules import cli
    monkeypatch.setattr(cli, "interactive", lambda: True)
    monkeypatch.setattr(guide, "find_kicad_cli", lambda: None)
    answers(monkeypatch, "finished", False, False)
    r = CliRunner().invoke(cli.main, ["guide", str(board)])
    assert r.exit_code == 0 and board.with_suffix(".kicad_dru").exists()
    assert "Fast signals found" in r.output and "Not ready" in r.output


def test_the_guide_needs_a_terminal():
    from click.testing import CliRunner

    from hsrules.cli import main
    r = CliRunner().invoke(main, ["guide"])
    assert r.exit_code == 1 and "real terminal" in r.output
