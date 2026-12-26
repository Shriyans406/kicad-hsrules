"""The README must not promise things that are not there."""
import re
from pathlib import Path

from hsrules.cli import UPDATE, main

ROOT = Path(__file__).parent.parent


def readme():
    return (ROOT / "README.md").read_text(encoding="utf-8")


def test_the_pictures_it_shows_exist():
    pictures = re.findall(r"\]\((docs/[^)]+)\)", readme())
    assert len(pictures) == 3 and all((ROOT / p).read_text(encoding="utf-8").startswith("<svg") for p in pictures)


def test_the_install_command_is_the_real_one():
    assert UPDATE in readme()


def test_every_command_it_names_exists():
    named = set(re.findall(r"`hsrules (\w+)", readme()))
    assert named and named <= set(main.commands)


def test_its_example_net_names_are_really_found():
    from hsrules.generate import find_pairs
    from hsrules.template import find_template, load_template
    for interface, names in {
            "usb2": ["USB_D_P", "USB_D_N"], "usb3": ["USB3_TX_P", "USB3_TX_N"],
            "ethernet": ["ETH_TRD0_P", "ETH_TRD0_N"], "pcie": ["PCIE_RX_P", "PCIE_RX_N"],
            "ddr3": ["DQS0_P", "DQS0_N", "DQ0", "DM0"]}.items():
        assert find_pairs(load_template(find_template(interface)), names), interface


def test_the_github_workflow_uses_inputs_the_action_has():
    import yaml
    from hsrules import __version__
    step = yaml.safe_load(readme().split("```yaml")[1].split("```")[0])["jobs"]["check"]["steps"][-1]
    assert step["uses"] == f"Shriyans406/kicad-hsrules@v{__version__}"
    assert set(step["with"]) <= set(yaml.safe_load((ROOT / "action.yml").read_text())["inputs"])


def test_the_package_carries_the_readme():
    import tomllib
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["readme"] == "README.md" and project["urls"]["Source"].endswith("/kicad-hsrules")
