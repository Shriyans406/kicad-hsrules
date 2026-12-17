"""Remembered answers: a small hsrules.toml in the folder you run the tool from."""
import json
import tomllib
from pathlib import Path

import click

FILE = "hsrules.toml"
DEFAULTS = {"interface": "usb2", "er": 4.3, "copper": 0.035}


def load_settings(folder=None) -> dict:
    path = Path(folder or Path.cwd()) / FILE
    if not path.is_file():
        return dict(DEFAULTS)
    try:
        saved = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise click.ClickException(f"{path} is not valid: {e}. Fix it or delete it, then run hsrules setup.")
    return {**DEFAULTS, **saved}


def save_settings(values: dict, folder=None) -> Path:
    path = Path(folder or Path.cwd()) / FILE
    # json.dumps writes strings and numbers in a form TOML accepts
    path.write_text("".join(f"{k} = {json.dumps(v)}\n" for k, v in values.items()), encoding="utf-8")
    return path
