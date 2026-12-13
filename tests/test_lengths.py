from pathlib import Path

import pytest

from hsrules.lengths import net_lengths
from hsrules.reader import load_board

BOARDS = Path(__file__).parent / "boards"


def test_pair_basic_lengths():
    lengths = net_lengths(load_board(str(BOARDS / "pair_basic" / "pair_basic.kicad_pcb")))
    assert lengths["/USB_P"].total == pytest.approx(50.0, abs=0.01)
    assert lengths["/USB_N"].total == pytest.approx(55.7, abs=0.01)
    assert lengths["/USB_N"].vias == 2
    assert lengths["/USB_P"].vias == 0


def test_arc_length_matches_kicad():
    lengths = net_lengths(load_board(str(BOARDS / "arc_basic" / "arc_basic.kicad_pcb")))
    assert lengths["/ARC"].total == pytest.approx(35.708, abs=0.001)