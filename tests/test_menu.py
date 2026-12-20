from click.testing import CliRunner

from hsrules import menu
from hsrules.cli import main


def test_no_command_outside_a_terminal_shows_help():
    r = CliRunner().invoke(main, [])
    assert r.exit_code == 0 and "Commands:" in r.output and "guided menu" in r.output


def test_doctor_lists_the_checks():
    r = CliRunner().invoke(main, ["doctor"])
    assert r.exit_code == 0 and "Built-in interfaces" in r.output and "kicad-cli" in r.output


def test_menu_returns_words_for_a_choice(monkeypatch):
    monkeypatch.setattr(menu.Prompt, "ask", lambda *a, **k: "7")
    assert menu.choose() == ["interfaces"]
    monkeypatch.setattr(menu.Prompt, "ask", lambda *a, **k: "q")
    assert menu.choose() is None


def test_menu_adds_the_only_board_in_the_folder(tmp_path, monkeypatch):
    (tmp_path / "x.kicad_pcb").write_text("")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(menu.Prompt, "ask", lambda *a, **k: "3")
    assert menu.choose() == ["check", str(tmp_path / "x.kicad_pcb")]


def test_menu_offers_a_scan(tmp_path, monkeypatch):
    (tmp_path / "hw").mkdir()
    (tmp_path / "hw" / "x.kicad_pcb").write_text("")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(menu.Prompt, "ask", lambda *a, **k: "s")
    assert menu.choose() == ["scan", str(tmp_path / "hw" / "x.kicad_pcb")]
