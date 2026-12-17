from pathlib import Path

import pytest
import yaml

from hsrules.template import TemplateError, builtin_names, find_template, load_template

USB2 = find_template("usb2")


def mutated(tmp_path, change):
    data = yaml.safe_load(USB2.read_text(encoding="utf-8"))
    change(data)
    path = tmp_path / "t.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def problems_of(path):
    with pytest.raises(TemplateError) as e:
        load_template(path)
    return " | ".join(e.value.problems)


def test_usb2_template_loads():
    t = load_template(USB2)
    assert t.interface == "usb2"
    assert {r.id for r in t.rules} >= {"diff_impedance", "intra_pair_skew_hs"}
    assert all(r.sources for r in t.rules)


def test_rule_without_sources_is_rejected(tmp_path):
    p = mutated(tmp_path, lambda d: d["rules"][0].pop("sources"))
    assert "sources is required" in problems_of(p)


def test_unknown_source_is_rejected(tmp_path):
    p = mutated(tmp_path, lambda d: d["rules"][0].update(sources=["nope"]))
    assert "unknown source 'nope'" in problems_of(p)


def test_wrong_unit_is_rejected(tmp_path):
    p = mutated(tmp_path, lambda d: d["rules"][0].update(unit="mm"))
    assert "unit for impedance" in problems_of(p)


def test_duplicate_rule_id_is_rejected(tmp_path):
    p = mutated(tmp_path, lambda d: d["rules"][1].update(id=d["rules"][0]["id"]))
    assert "duplicate rule id" in problems_of(p)


def test_all_problems_reported_at_once(tmp_path):
    def change(d):
        d["rules"][0].pop("sources")
        d["rules"][1].update(unit="mm")
    p = mutated(tmp_path, change)
    text = problems_of(p)
    assert "sources is required" in text and "unit for impedance" in text
    
def test_impedance_rule_needs_a_mode(tmp_path):
    p = mutated(tmp_path, lambda d: d["rules"][0].pop("mode"))
    assert "mode must be one of" in problems_of(p)


def test_mode_only_allowed_on_impedance(tmp_path):
    p = mutated(tmp_path, lambda d: d["rules"][2].update(mode="differential"))
    assert "mode only applies to impedance" in problems_of(p)

def test_find_template_by_name_and_by_path(tmp_path):
    assert find_template("usb2") == USB2
    assert find_template(str(USB2)) == USB2
    assert "usb2" in builtin_names()


def test_find_template_unknown_name_lists_the_built_in_ones():
    with pytest.raises(TemplateError) as e:
        find_template("nope")
    assert "usb2" in str(e.value)
