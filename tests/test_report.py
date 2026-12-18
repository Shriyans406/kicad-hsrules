import json
from pathlib import Path

from click.testing import CliRunner

from hsrules.check import Finding
from hsrules.cli import main
from hsrules.report import github_errors, summary, to_html, to_markdown

BOARDS = Path(__file__).parent / "boards"
BAD = str(BOARDS / "usb_skewed" / "usb_skewed.kicad_pcb")
GOOD = str(BOARDS / "pair_basic" / "pair_basic.kicad_pcb")
NASTY = Finding("skew", "<script>|x", False, "skew", 20.0, 14.457, "mm")


def test_summary_counts_failures():
    assert summary([NASTY]) == "1 of 1 checks failed"


def test_names_from_the_board_cannot_inject_html_or_break_the_table():
    page = to_html("b.kicad_pcb", "usb2", [NASTY], [], 0)
    assert "<script>" not in page and "&lt;script&gt;" in page
    assert "&lt;script&gt;\\|x" in to_markdown("b", [NASTY], [], 0)


def test_github_error_lines_stay_on_one_line():
    bad = Finding("r", "a\nb%", False, "skew", 2.0, 1.0, "mm")
    assert github_errors([bad]) == ["::error title=hsrules r::a%0Ab%25: skew 2.000 mm (limit 1.000 mm)"]


def test_report_file_is_written_even_when_the_check_fails(tmp_path):
    out = tmp_path / "sub" / "report.html"
    r = CliRunner().invoke(main, ["check", BAD, "--report", str(out)])
    assert r.exit_code == 1
    page = out.read_text(encoding="utf-8")
    assert "2 of 2 checks failed" in page and "intra_pair_skew_hs" in page


def test_json_stays_clean_when_a_report_is_also_written(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    r = CliRunner().invoke(main, ["check", BAD, "--json", "--report", str(tmp_path / "r.html")])
    assert json.loads(r.output)["ok"] is False


def test_on_github_a_summary_and_error_marks_are_produced(tmp_path, monkeypatch):
    summary_file = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary_file))
    r = CliRunner().invoke(main, ["check", BAD])
    assert "::error title=hsrules intra_pair_skew_hs::" in r.output
    assert "| FAIL |" in summary_file.read_text(encoding="utf-8")
    assert "::error" not in CliRunner().invoke(main, ["check", GOOD]).output