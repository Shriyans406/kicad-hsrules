"""The guided assistant: asks where you are with the board, then runs what is needed."""
from pathlib import Path

from rich.markup import escape

from . import menu
from .ui import console, hint, pick

STAGES = [("Planning: I have not drawn these wires yet", "planning"),
          ("Routing: some wires are drawn", "routing"),
          ("Finished: all wires are drawn, is it good?", "finished")]


def _stage(signals):
    """Ask how far the board is, with the answer the tracks suggest already selected."""
    drawn, total = sum(s.routed for s in signals), sum(len(s.pairs) for s in signals)
    likely = "planning" if not drawn else "finished" if drawn == total else "routing"
    return pick("Where are you with this board?", [*STAGES, ("Back", menu.BACK)], default=likely)


def _write_rules(run, board, names, replace_question):
    """Write the rules file unless one is there to keep. False means stop here."""
    out = Path(board).with_suffix(".kicad_dru")
    force = []
    if out.exists():
        if not replace_question:
            hint(f"Keeping the rules file you already have: {escape(out.name)}")
            return True
        answer = pick("A rules file is already there. Replace it?",
                      [("Keep it", False), ("Yes, replace it", True)])
        if not answer:
            return answer is not None
        force = ["--force"]
    stack = menu.ask_stackup(board, names)
    if stack is None:
        return False
    return run(["rules", board, *[x for n in names for x in ("--for", n)], *stack, *force])


def _next(*steps):
    console.print("[title]What to do next[/]")
    for number, step in enumerate(steps, 1):
        console.print(f"  {number}. {step}")


def guide(run, board=None):
    """run(words) runs one hsrules command and returns False if it could not."""
    board = board or menu.ask_board(menu._session.get("board"))
    if board is None:
        return
    menu._session["board"] = board
    if not run(["scan", board]):
        return
    _, signals = menu._look(board)
    if not signals:
        hint("Rename the two nets of a pair so they end in _P and _N (for example USB_D_P and USB_D_N), "
             "then start the guide again.")
        return
    names = [s.interface for s in signals]
    stage = _stage(signals)
    if stage == "planning":
        if _write_rules(run, board, names, replace_question=True):
            _next("Open the board in KiCad. It now warns you when a wire breaks a limit.",
                  "Draw the pairs with Route > Route Differential Pair.",
                  "Press B to fill the ground zones, save, and start the guide again.")
