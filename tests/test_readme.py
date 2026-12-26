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
