import shutil
import subprocess
from pathlib import Path

import pytest
from click.testing import CliRunner

from hsrules.check import check_board
from hsrules.cli import main
from hsrules.reader import load_board
from hsrules.template import find_template, load_template
from planeboard import make_board

KICAD_CLI = shutil.which("kicad-cli") or r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"


def results(board):
    findings, skipped = check_board(load_template(find_template("usb2")), load_board(str(board)))
    return {f.rule: f for f in findings}, skipped


def test_split_ground_is_found(tmp_path):
    f = results(make_board(tmp_path / "b.kicad_pcb", "gap"))[0]["reference_plane"]
    assert not f.ok
    assert f.actual == pytest.approx(4.0)
    assert "x 40.0" in f.where and "F.Cu" in f.where


def test_layer_change_without_ground_vias(tmp_path):
    found, _ = results(make_board(tmp_path / "b.kicad_pcb", "vias"))
    assert not found["return_via"].ok and found["return_via"].actual == 2


def test_good_board_passes_both(tmp_path):
    found, _ = results(make_board(tmp_path / "b.kicad_pcb", "good"))
    assert found["reference_plane"].ok and found["return_via"].ok


def test_unfilled_zones_are_skipped_with_a_hint(tmp_path):
    board = make_board(tmp_path / "b.kicad_pcb", "gap", filled=False)
    assert "reference_plane" in results(board)[1]
    r = CliRunner().invoke(main, ["check", str(board)])
    assert "press B" in r.output


@pytest.mark.skipif(not Path(KICAD_CLI).exists(), reason="kicad-cli not found")
@pytest.mark.parametrize("kind,plane_ok,via_ok", [("gap", False, True), ("vias", True, False), ("good", True, True)])
def test_board_filled_and_saved_by_kicad(tmp_path, kind, plane_ok, via_ok):
    board = make_board(tmp_path / "b.kicad_pcb", kind, filled=False)
    subprocess.run([KICAD_CLI, "pcb", "drc", "--refill-zones", "--save-board", "-o",
                    str(tmp_path / "drc.rpt"), str(board)], check=True, capture_output=True)
    assert '(net "/USB_P")' in board.read_text(encoding="utf-8")  # really the KiCad 10 format
    found, _ = results(board)
    assert (found["reference_plane"].ok, found["return_via"].ok) == (plane_ok, via_ok)