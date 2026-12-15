import shutil
import subprocess
from pathlib import Path

import pytest
from click.testing import CliRunner

from hsrules.cli import main
from hsrules.generate import PairNets, Stackup, build_dru, delay_ps_per_mm, find_pairs
from hsrules.reader import load_board
from hsrules.template import load_template

ROOT = Path(__file__).parent.parent
USB2 = ROOT / "templates" / "usb2.yaml"
BOARDS = Path(__file__).parent / "boards"
KICAD_CLI = shutil.which("kicad-cli") or r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"


def test_delay_for_fr4():
    assert delay_ps_per_mm(4.3) == pytest.approx(6.917, abs=0.001)


def test_find_pairs_on_pair_basic():
    t = load_template(USB2)
    names = load_board(str(BOARDS / "pair_basic" / "pair_basic.kicad_pcb")).nets.values()
    assert find_pairs(t, names) == [PairNets("data", "/USB_P", "/USB_N")]


def test_find_pairs_other_suffix_styles():
    t = load_template(USB2)
    names = ["/USB_DP", "/USB_DM", "/X_D+", "/X_D-", "/LONELY_P", "/OTHER_P", "/OTHER_N"]
    found = {(p.positive, p.negative) for p in find_pairs(t, names)}
    assert found == {("/USB_DP", "/USB_DM"), ("/X_D+", "/X_D-"), ("/OTHER_P", "/OTHER_N")}


def test_match_pattern_filters():
    t = load_template(USB2)
    names = ["/USB_P", "/USB_N", "/OTHER_P", "/OTHER_N"]
    assert [p.positive for p in find_pairs(t, names, "*usb*")] == ["/USB_P"]


def test_quote_in_net_name_is_rejected():
    t = load_template(USB2)
    with pytest.raises(ValueError):
        build_dru(t, [PairNets("data", "/A'_P", "/A'_N")])


def test_build_dru_text():
    t = load_template(USB2)
    text = build_dru(t, [PairNets("data", "/USB_P", "/USB_N")], er=4.3)
    assert text.startswith("(version 1)")
    assert "(constraint skew (max 14.457mm))" in text
    assert "(constraint via_count (max 2))" in text
    assert "A.NetName == '/USB_P' || A.NetName == '/USB_N'" in text
    assert "UNVERIFIED" in text


def test_refuses_to_overwrite(tmp_path):
    board = tmp_path / "b.kicad_pcb"
    shutil.copy(BOARDS / "pair_basic" / "pair_basic.kicad_pcb", board)
    (tmp_path / "b.kicad_dru").write_text("(version 1)\n")
    r = CliRunner().invoke(main, ["generate", "--template", str(USB2), "--pcb", str(board)])
    assert r.exit_code != 0 and "already exists" in r.output
    assert (tmp_path / "b.kicad_dru").read_text() == "(version 1)\n"


@pytest.mark.skipif(not Path(KICAD_CLI).exists(), reason="kicad-cli not found")
def test_generated_rules_fire_in_kicad(tmp_path):
    board = tmp_path / "usb_skewed.kicad_pcb"
    for ext in (".kicad_pcb", ".kicad_pro"):
        shutil.copy(BOARDS / "usb_skewed" / f"usb_skewed{ext}", tmp_path / f"usb_skewed{ext}")
    r = CliRunner().invoke(main, ["generate", "--template", str(USB2), "--pcb", str(board)])
    assert r.exit_code == 0, r.output
    report = tmp_path / "drc.rpt"
    subprocess.run([KICAD_CLI, "pcb", "drc", "--severity-all", "-o", str(report), str(board)],
                   check=True, capture_output=True)
    text = report.read_text(encoding="utf-8")
    assert "skew_out_of_range" in text
    assert "too_many_vias" in text

def test_width_rule_text_for_microstrip():
    t = load_template(USB2)
    text = build_dru(t, [PairNets("data", "/USB_P", "/USB_N")], 4.3, Stackup("microstrip", 0.2, 0.035, 0.2))
    assert "(layer outer)" in text
    assert "(constraint track_width (min 0.218mm) (opt 0.293mm) (max 0.397mm))" in text
    assert "(constraint diff_pair_gap (opt 0.200mm))" in text
    assert "information only" in text


def test_stripline_rule_goes_on_inner_layers():
    t = load_template(USB2)
    text = build_dru(t, [PairNets("data", "/USB_P", "/USB_N")], 4.3, Stackup("stripline", 0.4, 0.035, 0.2))
    assert "(layer inner)" in text


def test_no_stackup_means_no_width_rule():
    t = load_template(USB2)
    text = build_dru(t, [PairNets("data", "/USB_P", "/USB_N")])
    assert "track_width" not in text and "no stack-up given" in text


def test_gap_is_required_with_a_stackup(tmp_path):
    board = tmp_path / "b.kicad_pcb"
    shutil.copy(BOARDS / "pair_basic" / "pair_basic.kicad_pcb", board)
    r = CliRunner().invoke(main, ["generate", "--template", str(USB2), "--pcb", str(board),
                                  "--structure", "microstrip", "--h", "0.2"])
    assert r.exit_code != 0 and "--gap is required" in r.output


@pytest.mark.skipif(not Path(KICAD_CLI).exists(), reason="kicad-cli not found")
def test_width_rule_fires_in_kicad(tmp_path):
    board = tmp_path / "usb_skewed.kicad_pcb"
    for ext in (".kicad_pcb", ".kicad_pro"):
        shutil.copy(BOARDS / "usb_skewed" / f"usb_skewed{ext}", tmp_path / f"usb_skewed{ext}")
    r = CliRunner().invoke(main, ["generate", "--template", str(USB2), "--pcb", str(board),
                                  "--structure", "microstrip", "--h", "0.2", "--gap", "0.2"])
    assert r.exit_code == 0, r.output
    report = tmp_path / "drc.rpt"
    subprocess.run([KICAD_CLI, "pcb", "drc", "--severity-all", "-o", str(report), str(board)],
                   check=True, capture_output=True)
    text = report.read_text(encoding="utf-8")
    assert "min width 0.2180 mm; actual 0.2000 mm" in text
    assert "skew_out_of_range" in text