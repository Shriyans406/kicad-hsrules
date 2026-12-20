import shutil
from pathlib import Path

import pytest
from click.testing import CliRunner

from hsrules.cli import main
from hsrules.model import BoardModel, Segment
from hsrules.survey import find_boards, find_signals, layer_info

BOARD = Path(__file__).parent / "boards" / "usb_skewed" / "usb_skewed.kicad_pcb"


def four_layers():
    m = BoardModel()
    m.stackup = [("F.Cu", 0.035, None), ("dielectric 1", 0.1, 4.0), ("In1.Cu", 0.018, None),
                 ("dielectric 2", 1.2, 4.5), ("In2.Cu", 0.018, None), ("dielectric 3", 0.1, 4.0),
                 ("B.Cu", 0.035, None)]
    return m


@pytest.mark.parametrize("layer,expected", [
    ("F.Cu", ("outer", 0.1, 4.0)),
    ("B.Cu", ("outer", 0.1, 4.0)),
    ("In1.Cu", ("inner", 1.318, (0.1 * 4.0 + 1.2 * 4.5) / 1.3)),  # plane to plane, with the trace itself
])
def test_height_and_er_of_each_layer(layer, expected):
    info = layer_info(four_layers(), layer)
    assert (info.structure, info.height, info.er) == (expected[0], expected[1], pytest.approx(expected[2], abs=1e-3))


def test_no_guessing_when_the_file_is_silent():
    assert layer_info(BoardModel(), "F.Cu") is None
    m = four_layers()
    m.stackup[1] = ("dielectric 1", 0.1, None)
    assert layer_info(m, "F.Cu") is None


def test_signals_are_found_from_pads_before_routing():
    m = BoardModel(copper=["F.Cu", "B.Cu"])
    m.pad_nets = {"/USB_P", "/USB_N", "/LED", "unconnected-(J1-D+)", "unconnected-(J1-D-)"}
    [usb] = find_signals(m)
    assert (usb.interface, len(usb.pairs), usb.routed, usb.layers) == ("usb2", 1, 0, [])


def test_a_pair_is_routed_only_when_both_wires_have_track():
    m = BoardModel(copper=["F.Cu", "B.Cu"], nets={1: "/USB_P", 2: "/USB_N"})
    m.segments = [Segment(1, "B.Cu", 0.2, (0, 0), (5, 0))]
    assert find_signals(m)[0].routed == 0
    m.segments.append(Segment(2, "F.Cu", 0.2, (0, 1), (5, 1)))
    [usb] = find_signals(m)
    assert usb.routed == 1 and usb.layers == ["F.Cu", "B.Cu"]


def test_boards_are_found_here_or_one_folder_down(tmp_path):
    (tmp_path / "hw").mkdir()
    (tmp_path / "hw" / "a.kicad_pcb").write_text("")
    assert [p.name for p in find_boards(tmp_path)] == ["a.kicad_pcb"]
    (tmp_path / "top.kicad_pcb").write_text("")
    assert [p.name for p in find_boards(tmp_path)] == ["top.kicad_pcb"]


def test_scan_reports_signals_on_the_board_in_this_folder(tmp_path, monkeypatch):
    shutil.copy(BOARD, tmp_path / "my.kicad_pcb")
    monkeypatch.chdir(tmp_path)
    r = CliRunner().invoke(main, ["scan"])
    assert r.exit_code == 0, r.output
    assert "usb2" in r.output and "yes" in r.output and "layer heights" in r.output


def test_scan_explains_an_empty_folder_and_a_broken_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    r = CliRunner().invoke(main, ["scan"])
    assert r.exit_code != 0 and "No .kicad_pcb" in r.output
    (tmp_path / "bad.kicad_pcb").write_text("(kicad_pcb (net 0", encoding="utf-8")
    r = CliRunner().invoke(main, ["scan"])
    assert r.exit_code != 0 and "not a complete" in r.output
