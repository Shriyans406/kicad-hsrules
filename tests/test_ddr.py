import shutil
import subprocess
from pathlib import Path

import pytest
from click.testing import CliRunner

from hsrules.check import check_board
from hsrules.cli import main
from hsrules.generate import find_byte_lanes
from hsrules.reader import load_board
from hsrules.template import find_template, load_template

BOARDS = Path(__file__).parent / "boards"
KICAD_CLI = shutil.which("kicad-cli") or r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"


def lane_board(tmp_path, changes=None, vias=()):
    """One byte lane of straight 30 mm traces. changes: {net: length}, vias: nets that get one via."""
    nets = ["/DQS0_P", "/DQS0_N", *[f"/DQ{i}" for i in range(8)], "/DM0"]
    head = (BOARDS / "usb_skewed" / "usb_skewed.kicad_pcb").read_text(encoding="utf-8").split('(net 0 "")')[0]
    body = ['(net 0 "")'] + [f'(net {i} "{n}")' for i, n in enumerate(nets, 1)]
    body.append('(gr_rect (start 0 0) (end 80 30) (stroke (width 0.1) (type default)) (fill none) (layer "Edge.Cuts"))')
    for i, n in enumerate(nets, 1):
        y, end = 2 * i, 10 + (changes or {}).get(n, 30)
        body.append(f'(segment (start 10 {y}) (end {end} {y}) (width 0.2) (layer "F.Cu") (net {i}))')
        if n in vias:
            body.append(f'(via (at {end} {y}) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net {i}))')
    board = tmp_path / "d.kicad_pcb"
    board.write_text(head + "\n".join(body) + "\n)\n", encoding="utf-8")
    shutil.copy(BOARDS / "usb_skewed" / "usb_skewed.kicad_pro", tmp_path / "d.kicad_pro")
    return board


def results(board):
    findings, _ = check_board(load_template(find_template("ddr3")), load_board(str(board)))
    return {f.rule: f for f in findings}


@pytest.mark.parametrize("strobes,data,mask", [
    (("/DDR4-PS.DQS_P1", "/DDR4-PS.DQS_N1"), "/DDR4-PS.DQ8", "/DDR4-PS.DM1"),  # KiCad's vme-wren demo
    (("/DDR_DQS1", "/DDR_DQSN1"), "/DDR_D8", "/DDR_DQM1"),                      # TI style
    (("DQS1+", "DQS1-"), "DQ8", "DM1"),
])
def test_common_naming_styles(strobes, data, mask):
    [lane] = find_byte_lanes("strobe", [*strobes, data, mask, "/DQ0", "/LED1"])
    assert (lane.positive, lane.negative, lane.lane) == (*strobes, 1)
    assert set(lane.data) >= {data, mask} and "/LED1" not in lane.data


def test_good_lane_passes(tmp_path):
    assert all(f.ok for f in results(lane_board(tmp_path, {"/DQ3": 30.2})).values())


def test_long_data_net_is_named(tmp_path):
    f = results(lane_board(tmp_path, {"/DQ3": 30.3}))["lane_skew"]
    assert not f.ok and "(/DQ3)" in f.measured and "9 data nets" in f.measured


def test_every_net_needs_the_same_number_of_vias(tmp_path):
    f = results(lane_board(tmp_path, vias=["/DQ3"]))["lane_vias"]
    assert not f.ok and f.pair == "byte lane 0: /DQS0_P"


@pytest.mark.skipif(not Path(KICAD_CLI).exists(), reason="kicad-cli not found")
def test_kicad_applies_the_lane_rules(tmp_path):
    board = lane_board(tmp_path, {"/DQ3": 32, "/DQS0_N": 31})
    r = CliRunner().invoke(main, ["rules", str(board), "--for", "ddr3",
                                  "--layer", "outer", "--height", "0.1", "--gap", "0.2"])
    assert r.exit_code == 0 and "9 DQ/DM nets" in r.output, r.output
    report = tmp_path / "drc.rpt"
    subprocess.run([KICAD_CLI, "pcb", "drc", "--severity-all", "-o", str(report), str(board)],
                   check=True, capture_output=True)
    text = report.read_text(encoding="utf-8")
    for rule in ("lane_skew", "strobe_skew", "data_impedance", "strobe_impedance"):
        assert f"rule 'ddr3 {rule}" in text, rule