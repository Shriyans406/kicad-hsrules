import json
import shutil
import subprocess
from pathlib import Path

import pytest
from click.testing import CliRunner

from hsrules.check import check_board
from hsrules.cli import main
from hsrules.reader import load_board
from hsrules.template import load_template

ROOT = Path(__file__).parent.parent
USB2 = ROOT / "templates" / "usb2.yaml"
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
    r = CliRunner().invoke(main, ["check", "--template", str(USB2), "--pcb", str(skewed), "--json"])
    assert r.exit_code == 1 and json.loads(r.output)["ok"] is False
    r = CliRunner().invoke(main, ["check", "--template", str(USB2), "--pcb", str(good)])
    assert r.exit_code == 0 and "0 of 2 checks failed" in r.output


@pytest.mark.skipif(not Path(KICAD_CLI).exists(), reason="kicad-cli not found")
@pytest.mark.parametrize("name,kicad_complains", [("usb_skewed", True), ("pair_basic", False)])
def test_agrees_with_kicad(tmp_path, name, kicad_complains):
    board = tmp_path / f"{name}.kicad_pcb"
    for ext in (".kicad_pcb", ".kicad_pro"):
        shutil.copy(BOARDS / name / f"{name}{ext}", tmp_path / f"{name}{ext}")
    CliRunner().invoke(main, ["generate", "--template", str(USB2), "--pcb", str(board)])
    report = tmp_path / "drc.rpt"
    subprocess.run([KICAD_CLI, "pcb", "drc", "--severity-all", "-o", str(report), str(board)],
                   check=True, capture_output=True)
    text = report.read_text(encoding="utf-8")
    findings, _ = check_board(load_template(USB2), load_board(str(board)))
    ours = {f.rule: not f.ok for f in findings}
    assert ours["intra_pair_skew_hs"] == ("skew_out_of_range" in text) == kicad_complains
    assert ours["via_count"] == ("too_many_vias" in text) == kicad_complains