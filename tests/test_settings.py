import pytest
from click.testing import CliRunner

from hsrules.cli import main
from hsrules.settings import load_settings, save_settings


def test_save_then_load(tmp_path):
    save_settings({"interface": "usb2", "layer": "outer", "height": 0.2}, tmp_path)
    s = load_settings(tmp_path)
    assert s["layer"] == "outer" and s["height"] == 0.2 and s["er"] == 4.3


def test_missing_file_gives_defaults(tmp_path):
    assert load_settings(tmp_path) == {"interface": "usb2", "er": 4.3, "copper": 0.035}


def test_broken_file_is_explained(tmp_path):
    (tmp_path / "hsrules.toml").write_text("this is = = not toml")
    with pytest.raises(Exception, match="not valid"):
        load_settings(tmp_path)


def test_setup_with_flags_writes_the_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    r = CliRunner().invoke(main, ["setup", "--layer", "outer", "--height", "0.2", "--gap", "0.2"])
    assert r.exit_code == 0, r.output
    s = load_settings()
    assert (s["interface"], s["layer"], s["height"], s["gap"]) == ("usb2", "outer", 0.2, 0.2)


def test_setup_without_the_stackup_says_what_is_missing(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    r = CliRunner().invoke(main, ["setup"])
    assert r.exit_code != 0 and "--layer is required" in r.output
