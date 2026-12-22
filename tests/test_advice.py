from hsrules.advice import ADVICE, UNKNOWN, explain
from hsrules.check import Finding
from hsrules.template import KIND_UNITS


def finding(kind, ok=False, pair="p"):
    return Finding(kind, pair, ok, "x", 1, 0, "mm", "", kind)


def test_every_kind_that_check_measures_has_advice():
    # impedance is never measured by check: the trace width rules cover it
    assert set(ADVICE) == set(KIND_UNITS) - {"impedance"}


def test_each_explanation_appears_once_and_passes_are_left_out():
    groups = explain([finding("skew", pair="a"), finding("skew", pair="b"), finding("length", ok=True)])
    assert [(meaning, [f.pair for f in found]) for meaning, _, found in groups] == [(ADVICE["skew"][0], ["a", "b"])]


def test_an_unknown_kind_still_says_something():
    assert explain([finding("new_kind")])[0][:2] == UNKNOWN
