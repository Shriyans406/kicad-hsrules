"""The guided screen shown when hsrules is run with no command in a terminal."""
from pathlib import Path

from rich.markup import escape

from .reader import load_board
from .settings import load_settings
from .survey import find_boards, find_signals, layer_info
from .template import builtin_names
from .ui import ask_line, console, hint, pick, pick_many, table

BACK = "__back__"

# (word to type, what the menu says, command words, needs a board, ask which interfaces, what it does)
ACTIONS = [
    ("guide", "Guide me, I am not sure what to do", ["guide"], False, None,
     "Asks where you are with the board, runs the right steps and explains what to fix."),
    ("scan", "See what is on my board", ["scan"], True, None,
     "Lists the fast signals on the board, whether they have tracks yet, and the layer heights."),
    ("rules", "Write the KiCad rules file", ["rules"], True, "many",
     "Writes the limits into a file next to your board, so KiCad warns you while you route."),
    ("check", "Check my routed board", ["check"], True, "one",
     "Measures the routed wires and says PASS or FAIL for every limit."),
    ("report", "Check it and save a web page report", ["check", "--report", "hsrules-report.html"], True, "one",
     "Same as check, and also saves a page you can send to other people."),
    ("drc", "Run KiCad's own check", ["drc"], True, None,
     "Asks KiCad to check the board against the rules file. Needs KiCad installed."),
    ("lengths", "Show the length of every wire", ["lengths"], True, None,
     "Lists how long each net is and how many vias it has."),
    ("width", "Find the trace width for an impedance", ["width"], False, None,
     "Tells you how wide to draw a trace to get the ohms you want."),
    ("ohms", "Find the impedance of a trace width", ["ohms"], False, None,
     "The other way round: tells you the ohms of a trace you have drawn."),
    ("setup", "Save my board details", ["setup"], False, None,
     "Remembers your layer heights and material so you are not asked again."),
    ("interfaces", "Show the built-in interfaces", ["interfaces"], False, None,
     "Shows which signals hsrules knows, and every limit with where it came from."),
    ("doctor", "Check my installation", ["doctor"], False, None,
     "Checks that everything hsrules needs is in place."),
]
_looked: dict = {}
_session: dict = {}  # the board used last, offered first next time


def _look(board: str):
    """The board and the signals on it. Reading a big board takes a while, so do it once."""
    stamp = (board, Path(board).stat().st_mtime)
    if stamp not in _looked:
        with console.status(f"Reading {Path(board).name} ..."):
            model = load_board(board)
            _looked[stamp] = (model, find_signals(model))
    return _looked[stamp]


def _is_board(text: str):
    path = Path(text.strip().strip('"'))
    if path.suffix.lower() != ".kicad_pcb":
        return "That is not a .kicad_pcb file"
    return True if path.is_file() else "I cannot find that file"


def ask_board(last: str | None = None) -> str | None:
    """Pick a board file, or type its path. None means the person went back."""
    found = [str(b) for b in find_boards()]
    options = list(dict.fromkeys(([last] if last else []) + found))
    shown = [(Path(b).name if Path(b).parent == Path.cwd() else b, b) for b in options]
    key = pick("Which board?", [*shown, ("Another board (type its path)", "__type__"), ("Back", BACK)])
    if key == "__type__":
        text = ask_line("Path to the .kicad_pcb file (tip: Shift + right-click the file, Copy as path)", _is_board)
        return text.strip().strip('"') if text else None
    return None if key in (None, BACK) else key


def ask_interfaces(board: str, many: bool) -> list[str] | None:
    """Which interfaces to use. The ones found on the board come first."""
    _, signals = _look(board)
    on_board = {s.interface: s for s in signals}
    names = sorted(builtin_names(), key=lambda n: (n not in on_board, n))
    labels = [(f"{n}  found on your board: {len(on_board[n].pairs)} pairs" if n in on_board else n, n) for n in names]
    if not on_board:
        hint("I could not recognise any fast signals by their names. Choose one and I will ask for part of the net name.")
    if many:
        chosen = pick_many("Which interfaces?", [(label, name, name in on_board) for label, name in labels])
        return chosen or None
    chosen = pick("Which interface?", [*labels, ("Back", BACK)])
    return None if chosen in (None, BACK) else [chosen]


def _positive(text: str):
    try:
        return True if float(text) > 0 else "Type a number greater than 0, like 0.2"
    except ValueError:
        return "Type a number, like 0.2"


def ask_stackup(board: str, interfaces: list[str]) -> list[str] | None:
    """Words for the trace width rules. [] means skip them, None means the person went back."""
    saved = load_settings()
    if saved.get("layer") and saved.get("height") is not None and saved.get("gap") is not None:
        hint("Using the layer details you saved with setup.")
        return []
    want = pick("Also write trace width rules? They need your layer heights.",
                [("Yes", True), ("No, just the other limits", False)])
    if want is None:
        return None
    if not want:
        return []
    model, signals = _look(board)
    used = [layer for s in signals if s.interface in interfaces for layer in s.layers]
    info = layer_info(model, used[0]) if used else None  # the board's own numbers, to save typing
    layer = pick("Which layer are the fast wires on?",
                 [("Outer (top or bottom)", "outer"), ("Inner (between planes)", "inner")],
                 default=info.structure if info else None)
    height = layer and ask_line("Height in mm (outer: wire to its plane; inner: plane to plane)", _positive,
                                f"{info.height:g}" if info else "")
    gap = height and ask_line("Gap in mm between the two wires of a pair", _positive, str(saved.get("gap") or ""))
    return ["--layer", layer, "--height", height, "--gap", gap] if gap else None


def show_help():
    table("What you can do here", ["type", "what it does"], [[a[0], a[5]] for a in ACTIONS])
    hint("Move with the arrow keys, or type a word like check. Ctrl-C goes back.")


def choose() -> list[str] | None:
    """Ask what to do. Returns the command words to run, or None to quit."""
    menu = [(f"{label}  ({word})", word) for word, label, *_ in ACTIONS]
    menu += [("Help: what can I do here?  (help)", "help"), ("Quit  (quit)", "quit")]
    while True:
        word = pick("What would you like to do?", menu)
        if word in (None, "quit"):
            return None
        if word == "help":
            show_help()
            continue
        _, _, words, needs_board, interfaces, _ = next(a for a in ACTIONS if a[0] == word)
        if not needs_board:
            return words
        board = ask_board(_session.get("board"))
        if board is None:
            continue
        _session["board"] = board
        extra: list[str] = []
        if interfaces:
            try:
                chosen = ask_interfaces(board, interfaces == "many")
                stack = ask_stackup(board, chosen) if chosen and word == "rules" else []
            except (ValueError, OSError) as e:  # a file that is not a whole KiCad board
                console.print(f"[bad]Cannot read {escape(Path(board).name)}:[/] {escape(str(e))}")
                continue
            if chosen is None or stack is None:
                continue
            extra = [x for name in chosen for x in ("--for", name)] + stack
        return words + [board, *extra]


def recover(words: list[str], problem: str) -> list[str] | None:
    """Fix a failed command on the spot. Returns new words to try, or None to give up."""
    if words[0] in ("check", "rules") and "No net pairs" in problem:
        part = ask_line("Type part of your signal's net name, for example DATA (empty to go back)")
        return words + ["--match", f"*{part.strip()}*"] if part and part.strip() else None
    if words[0] == "rules" and "already exists" in problem:
        if pick("A rules file is already there. Replace it?", [("Yes, replace it", True), ("No", False)]):
            return words + ["--force"]
    return None
