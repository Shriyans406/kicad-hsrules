"""The guided menu shown when hsrules is run with no command in a terminal."""
from pathlib import Path

from rich.prompt import Prompt

from . import __version__
from .survey import find_boards
from .ui import console, hint

# (key, label, command words, needs a board file)
CHOICES = [
    ("s", "See what is on my board (scan)", ["scan"], True),
    ("1", "Tell hsrules about my board (setup)", ["setup"], False),
    ("2", "Write the KiCad rules file for a board", ["rules"], True),
    ("3", "Check a routed board", ["check"], True),
    ("4", "Run KiCad's own check on a board", ["drc"], True),
    ("5", "Find the trace width for an impedance", ["width"], False),
    ("6", "Find the impedance of a trace width", ["ohms"], False),
    ("7", "Show the built-in interfaces", ["interfaces"], False),
    ("8", "Show the length of every net", ["lengths"], True),
    ("9", "Check my installation (doctor)", ["doctor"], False),
    ("r", "Check a board and save a web page report", ["check", "--report", "hsrules-report.html"], True),
    ("q", "Quit", None, False),
]


def pick_board() -> str:
    boards = find_boards()
    if len(boards) == 1:
        hint(f"Using {boards[0].name}")
        return str(boards[0])
    if boards:
        hint("Boards here: " + ", ".join(str(b.relative_to(Path.cwd())) for b in boards))
    return Prompt.ask("[title]Board file (.kicad_pcb)[/]", console=console)


def choose() -> list[str] | None:
    """Ask what to do. Returns the command words to run, or None to quit."""
    console.print(f"\n[title]hsrules {__version__}[/]  KiCad high-speed rules, made simple\n")
    for key, label, _, _ in CHOICES:
        console.print(f"  [title]{key}[/]  {label}")
    key = Prompt.ask("\n[title]What do you want to do?[/]", console=console, choices=[c[0] for c in CHOICES], show_choices=False)
    _, _, words, needs_board = next(c for c in CHOICES if c[0] == key)
    if words is None:
        return None
    return words + ([pick_board()] if needs_board else [])
