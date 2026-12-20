import pytest

from hsrules.model import BoardModel
from hsrules.survey import layer_info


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
