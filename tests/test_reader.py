import pytest

from hsrules.reader import load_board

KICAD10 = '''(kicad_pcb (version 20260206)
(layers (0 "F.Cu" signal) (2 "B.Cu" signal) (25 "Edge.Cuts" user))
(segment (start 0 0) (end 10 0) (width 0.2) (layer "F.Cu") (net "/USB_P"))
(via (at 10 0) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net "/USB_P"))
(zone (net "GND") (layer "B.Cu") (filled_polygon (layer "B.Cu") (pts (xy 0 0) (xy 5 0) (xy 5 5))))
)'''


def test_reads_net_names_written_the_kicad10_way(tmp_path):
    board = tmp_path / "b.kicad_pcb"
    board.write_text(KICAD10, encoding="utf-8")
    m = load_board(str(board))
    assert m.nets[m.segments[0].net] == "/USB_P" and m.vias[0].net == m.segments[0].net
    assert [(z.net, z.layer, len(z.points)) for z in m.zones] == [("GND", "B.Cu", 3)]
    assert m.copper == ["F.Cu", "B.Cu"]


def test_a_broken_board_file_is_explained(tmp_path):
    bad = tmp_path / "bad.kicad_pcb"
    bad.write_text("(kicad_pcb (net 0", encoding="utf-8")
    with pytest.raises(ValueError, match="not a complete"):
        load_board(str(bad))

PADS_AND_STACKUP = '''(kicad_pcb
(layers (0 "F.Cu" signal) (2 "B.Cu" signal))
(setup (stackup
 (layer "F.Mask" (thickness 0.01))
 (layer "F.Cu" (type "copper") (thickness 0.035))
 (layer "dielectric 1" (type "core") (thickness 0.2) (epsilon_r 4) addsublayer (thickness 0.6) (epsilon_r 5))
 (layer "B.Cu" (type "copper") (thickness 0.035))))
(footprint "x" (pad "1" smd rect (net "/USB_P")) (pad "2" smd rect (net 3 "/USB_N")) (pad "3" smd rect))
)'''


def test_reads_pad_names_and_layer_heights(tmp_path):
    board = tmp_path / "b.kicad_pcb"
    board.write_text(PADS_AND_STACKUP, encoding="utf-8")
    m = load_board(str(board))
    assert m.pad_nets == {"/USB_P", "/USB_N"} and not m.nets
    assert [x[0] for x in m.stackup] == ["F.Cu", "dielectric 1", "B.Cu"]
    assert m.stackup[1][1:] == pytest.approx((0.8, 4.75))
