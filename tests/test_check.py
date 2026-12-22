import json
import shutil
import subprocess
from pathlib import Path

import pytest
from click.testing import CliRunner

from hsrules.check import check_board
from hsrules.cli import main
from hsrules.reader import load_board
from hsrules.template import find_template, load_template

ROOT = Path(__file__).parent.parent
USB2 = find_template("usb2")
BOARDS = Path(__file__).parent / "boards"
KICAD_CLI = shutil.which("kicad-cli") or r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"


def run_check(name):
    board = BOARDS / name / f"{name}.kicad_pcb"
    return check_board(load_template(USB2), load_board(str(board)))


def test_skewed_board_fails_skew_and_vias():
    findings, skipped = run_check("usb_skewed")
    by_rule = {f.rule: f for f in findings}
    assert not by_rule["intra_pair_skew_hs"].ok
    assert by_rule["intra_pair_skew_hs"].actual == pytest.approx(20.0)
    assert by_rule["intra_pair_skew_hs"].limit == pytest.approx(14.457)
    assert not by_rule["via_count"].ok and by_rule["via_count"].actual == 3
    assert "reference_plane" in skipped and "diff_impedance" in skipped


def test_pair_basic_passes():
    findings, _ = run_check("pair_basic")
    assert findings and all(f.ok for f in findings)


def test_exit_codes_and_json():
    skewed = BOARDS / "usb_skewed" / "usb_skewed.kicad_pcb"
    good = BOARDS / "pair_basic" / "pair_basic.kicad_pcb"
    r = CliRunner().invoke(main, ["check", str(skewed), "--json"])
    assert r.exit_code == 1 and json.loads(r.output)["ok"] is False
    r = CliRunner().invoke(main, ["check", str(good)])
    assert r.exit_code == 0 and "All 2 checks passed" in r.output


@pytest.mark.skipif(not Path(KICAD_CLI).exists(), reason="kicad-cli not found")
@pytest.mark.parametrize("name,kicad_complains", [("usb_skewed", True), ("pair_basic", False)])
def test_agrees_with_kicad(tmp_path, name, kicad_complains):
    board = tmp_path / f"{name}.kicad_pcb"
    for ext in (".kicad_pcb", ".kicad_pro"):
        shutil.copy(BOARDS / name / f"{name}{ext}", tmp_path / f"{name}{ext}")
    CliRunner().invoke(main, ["rules", str(board)])
    report = tmp_path / "drc.rpt"
    subprocess.run([KICAD_CLI, "pcb", "drc", "--severity-all", "-o", str(report), str(board)],
                   check=True, capture_output=True)
    text = report.read_text(encoding="utf-8")
    findings, _ = check_board(load_template(USB2), load_board(str(board)))
    ours = {f.rule: not f.ok for f in findings}
    assert ours["intra_pair_skew_hs"] == ("skew_out_of_range" in text) == kicad_complains
    assert ours["via_count"] == ("too_many_vias" in text) == kicad_complains

def test_check_prints_a_table_with_pass_and_fail():
    r = CliRunner().invoke(main, ["check", str(BOARDS / "usb_skewed" / "usb_skewed.kicad_pcb")])
    assert r.exit_code == 1 and "FAIL" in r.output and "intra_pair_skew_hs" in r.output


@pytest.mark.skipif(not Path(KICAD_CLI).exists(), reason="kicad-cli not found")
def test_drc_command_reports_kicad_violations(tmp_path):
    for ext in (".kicad_pcb", ".kicad_pro"):
        shutil.copy(BOARDS / "usb_skewed" / f"usb_skewed{ext}", tmp_path / f"usb_skewed{ext}")
    board = tmp_path / "usb_skewed.kicad_pcb"
    CliRunner().invoke(main, ["rules", str(board), "--layer", "outer", "--height", "0.2", "--gap", "0.2"])
    r = CliRunner().invoke(main, ["drc", str(board)])
    assert r.exit_code == 1 and "skew_out_of_range" in r.output and "too_many_vias" in r.output


def test_a_pair_with_no_tracks_is_not_checked_not_passed():
    from hsrules.model import BoardModel
    m = BoardModel(pad_nets={"/USB_P", "/USB_N"})
    findings, skipped = check_board(load_template(USB2), m)
    assert findings == [] and skipped == ["/USB_P (no tracks yet)"]


def test_check_says_so_when_nothing_is_routed_yet(tmp_path):
    board = tmp_path / "b.kicad_pcb"
    board.write_text('(kicad_pcb (layers (0 "F.Cu" signal))'
                     '(footprint "x" (pad "1" smd rect (net "/USB_P")) (pad "2" smd rect (net "/USB_N"))))',
                     encoding="utf-8")
    r = CliRunner().invoke(main, ["check", str(board)])
    assert r.exit_code != 0 and "none has tracks yet" in r.output


def test_rules_work_before_any_routing(tmp_path):
    board = tmp_path / "b.kicad_pcb"
    board.write_text('(kicad_pcb (layers (0 "F.Cu" signal))'
                     '(footprint "x" (pad "1" smd rect (net "/USB_P")) (pad "2" smd rect (net "/USB_N"))))',
                     encoding="utf-8")
    r = CliRunner().invoke(main, ["rules", str(board)])
    assert r.exit_code == 0 and "/USB_P" in board.with_suffix(".kicad_dru").read_text(encoding="utf-8")


def test_a_skew_failure_names_the_shorter_wire():
    findings, _ = run_check("usb_skewed")
    skew = next(f for f in findings if f.kind == "skew")
    assert skew.note == "/USB_P is the shorter one"
