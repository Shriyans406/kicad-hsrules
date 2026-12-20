import shutil
import subprocess
from pathlib import Path

import pytest
from click.testing import CliRunner

from hsrules.cli import main
from hsrules.generate import find_pairs
from hsrules.template import builtin_names, find_template, load_template

BOARDS = Path(__file__).parent / "boards"
KICAD_CLI = shutil.which("kicad-cli") or r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"

# names taken from KiCad's CM5 demo board
NETS = [f"/CM5/{n}_{s}" for s in "PN" for n in
        ("ETH_PI.TRD0", "PCIE_PI.TX", "PCIE_PI.CLK", "USB3-0-TX", "USB3-1-D", "HDMI1_D0", "DPHY0_P.D0")]


def found(interface, match="*", nets=NETS):
    pairs = find_pairs(load_template(find_template(interface)), nets, match)
    return [p.positive.removeprefix("/CM5/") for p in pairs]


def skewed_board(tmp_path, positive):
    """The usb_skewed board (20 mm skew, 70 mm long) with its pair renamed."""
    text = (BOARDS / "usb_skewed" / "usb_skewed.kicad_pcb").read_text(encoding="utf-8")
    board = tmp_path / "b.kicad_pcb"
    board.write_text(text.replace("/USB_P", positive).replace("/USB_N", positive[:-1] + "N"), encoding="utf-8")
    shutil.copy(BOARDS / "usb_skewed" / "usb_skewed.kicad_pro", tmp_path / "b.kicad_pro")
    return board


@pytest.mark.parametrize("name", builtin_names())
def test_every_built_in_template_is_valid(name):
    assert load_template(find_template(name)).interface == name


@pytest.mark.parametrize("interface,expected", [
    ("usb2", ["USB3-1-D_P"]),
    ("usb3", ["USB3-0-TX_P"]),
    ("ethernet", ["ETH_PI.TRD0_P"]),
    ("pcie", ["PCIE_PI.TX_P"]),  # the 100 ohm reference clock is left alone
])
def test_each_interface_takes_only_its_own_nets(interface, expected):
    assert found(interface) == expected


def test_your_own_match_replaces_the_template_names():
    assert found("usb2", "*HDMI*") == ["HDMI1_D0_P"]
    assert found("usb2", nets=["/D+", "/D-", "/USB_P", "/USB_N"]) == ["/USB_P", "/D+"]


def test_ethernet_reports_a_trace_that_is_too_long(tmp_path):
    r = CliRunner().invoke(main, ["check", str(skewed_board(tmp_path, "/ETH_TRD0_P")), "--for", "ethernet", "--json"])
    assert r.exit_code == 1 and '"max_length"' in r.output


def test_one_rules_file_for_two_interfaces(tmp_path):
    board = skewed_board(tmp_path, "/ETH_TRD0_P")
    extra = "".join(f'(net {n} "/PCIE_TX_{s}")\n' for n, s in ((3, "P"), (4, "N")))
    board.write_text(board.read_text(encoding="utf-8").replace("(gr_rect", extra + "(gr_rect", 1), encoding="utf-8")
    r = CliRunner().invoke(main, ["rules", str(board), "--for", "ethernet", "--for", "pcie"])
    assert r.exit_code == 0, r.output
    text = board.with_suffix(".kicad_dru").read_text(encoding="utf-8")
    assert text.count("(version 1)") == 1
    assert "ethernet intra_pair_skew /ETH_TRD0_P" in text and "pcie intra_pair_skew /PCIE_TX_P" in text


def test_two_interfaces_on_the_same_nets_are_refused(tmp_path):
    board = skewed_board(tmp_path, "/ETH_TRD0_P")
    r = CliRunner().invoke(main, ["rules", str(board), "--for", "ethernet", "--for", "pcie", "--match", "*trd*"])
    assert r.exit_code != 0 and "would clash" in r.output


def test_unknown_net_names_suggest_match():
    board = BOARDS / "usb_skewed" / "usb_skewed.kicad_pcb"
    r = CliRunner().invoke(main, ["check", str(board), "--for", "pcie"])
    assert r.exit_code != 0 and "--match" in r.output


@pytest.mark.skipif(not Path(KICAD_CLI).exists(), reason="kicad-cli not found")
@pytest.mark.parametrize("interface,positive", [
    ("ethernet", "/ETH_TRD0_P"), ("pcie", "/PCIE_TX_P"), ("usb3", "/USB3_TX_P")])
def test_kicad_loads_and_applies_the_new_rules(tmp_path, interface, positive):
    board = skewed_board(tmp_path, positive)
    r = CliRunner().invoke(main, ["rules", str(board), "--for", interface,
                                  "--layer", "outer", "--height", "0.2", "--gap", "0.2"])
    assert r.exit_code == 0, r.output
    report = tmp_path / "drc.rpt"
    subprocess.run([KICAD_CLI, "pcb", "drc", "--severity-all", "-o", str(report), str(board)],
                   check=True, capture_output=True)
    text = report.read_text(encoding="utf-8")
    assert f"rule '{interface} intra_pair_skew" in text  # KiCad read our file and applied it