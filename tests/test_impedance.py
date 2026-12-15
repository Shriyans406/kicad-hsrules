import pytest
from click.testing import CliRunner

from hsrules.cli import main
from hsrules.impedance import ImpedanceError, impedance, width_for_impedance

ER, T = 4.3, 0.035

# Reference values from an independent 2D finite-difference field solver
# (er 4.3, copper 0.035 mm). structure, mode, w, gap, h, ohms, allowed error in percent.
SOLVER = [
    ("microstrip", "single_ended", 0.30, None, 0.2, 54.71, 2),
    ("microstrip", "single_ended", 0.40, None, 0.2, 46.68, 2),
    ("microstrip", "differential", 0.20, 0.15, 0.2, 106.71, 7),
    ("microstrip", "differential", 0.25, 0.20, 0.2, 100.07, 7),
    ("stripline", "single_ended", 0.12, None, 0.4, 54.35, 3),
    ("stripline", "single_ended", 0.20, None, 0.4, 43.16, 3),
    ("stripline", "differential", 0.12, 0.15, 0.4, 96.17, 4),
    ("stripline", "differential", 0.15, 0.20, 0.4, 89.56, 4),
]


@pytest.mark.parametrize("structure,mode,w,gap,h,ohms,pct", SOLVER)
def test_close_to_field_solver(structure, mode, w, gap, h, ohms, pct):
    z = impedance(structure, mode, w, h, ER, T, gap)
    assert z == pytest.approx(ohms, rel=pct / 100)


def test_textbook_50_ohm_on_1_6mm_fr4():
    w = width_for_impedance("microstrip", "single_ended", 50, 1.6, 4.4)
    assert 2.9 < w < 3.1


def test_wider_trace_means_lower_impedance():
    narrow = impedance("microstrip", "single_ended", 0.15, 0.2, ER, T)
    wide = impedance("microstrip", "single_ended", 0.40, 0.2, ER, T)
    assert narrow > wide


def test_closer_pair_means_lower_differential_impedance():
    close = impedance("microstrip", "differential", 0.2, 0.2, ER, T, 0.1)
    far = impedance("microstrip", "differential", 0.2, 0.2, ER, T, 0.4)
    assert close < far


@pytest.mark.parametrize("structure,mode,gap,h", [
    ("microstrip", "single_ended", None, 0.2),
    ("microstrip", "differential", 0.2, 0.2),
    ("stripline", "differential", 0.15, 0.4),
])
def test_width_and_impedance_agree(structure, mode, gap, h):
    w = width_for_impedance(structure, mode, 90 if mode == "differential" else 50, h, ER, T, gap)
    z = impedance(structure, mode, w, h, ER, T, gap)
    assert z == pytest.approx(90 if mode == "differential" else 50, abs=0.01)


def test_bad_inputs_are_rejected():
    with pytest.raises(ImpedanceError):
        impedance("microstrip", "differential", 0.2, 0.2, ER, T, None)
    with pytest.raises(ImpedanceError):
        impedance("coax", "single_ended", 0.2, 0.2, ER, T)
    with pytest.raises(ImpedanceError):
        width_for_impedance("microstrip", "single_ended", 500, 0.2, ER, T)


def test_impedance_command():
    r = CliRunner().invoke(main, ["impedance", "--structure", "microstrip", "--mode", "differential",
                                  "--h", "0.2", "--gap", "0.2", "--target", "90"])
    assert r.exit_code == 0, r.output
    assert "width for 90 ohm: 0.293 mm" in r.output
    assert "approximate" in r.output


def test_impedance_command_needs_exactly_one_of_target_and_width():
    r = CliRunner().invoke(main, ["impedance", "--structure", "microstrip", "--mode", "single_ended", "--h", "0.2"])
    assert r.exit_code != 0 and "exactly one" in r.output