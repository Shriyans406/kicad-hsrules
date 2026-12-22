"""The guided assistant: asks where you are with the board, then runs what is needed."""
from pathlib import Path

from rich.markup import escape

from . import menu
from .advice import explain
from .check import check_board
from .settings import load_settings
from .template import find_template, load_template
from .ui import console, hint, pick, show_findings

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


def _check(board, model, signals):
    """Check every interface that has tracks. Returns [(template, findings, skipped)]."""
    er = load_settings().get("er") or 4.3
    results = []
    for s in signals:
        if not s.layers:
            hint(f"{s.interface}: no wires drawn yet, so there is nothing to check.")
            continue
        template = load_template(find_template(s.interface))
        findings, skipped = check_board(template, model, er)
        if findings:
            show_findings(s.interface, findings, skipped)
            results.append((template, findings, skipped))
    return results


def _explain(findings):
    """Say what each kind of failure means and how to fix it."""
    for meaning, fix, failed in explain(findings):
        console.print(f"\n[bad]{escape(meaning)}[/]")
        for f in failed[:5]:
            note = f"; {f.note}" if f.note else ""
            console.print(f"  {escape(f.pair)}: {escape(f.measured)}, limit {f.allowed}{escape(note)}")
        if len(failed) > 5:
            hint(f"  and {len(failed) - 5} more, listed in the table above")
        console.print(f"  [ok]Fix:[/] {escape(fix)}")


def guide(run, board=None):
    """run(words) runs one hsrules command and returns False if it could not."""
    board = board or menu.ask_board(menu._session.get("board"))
    if board is None:
        return
    menu._session["board"] = board
    if not run(["scan", board]):
        return
    model, signals = menu._look(board)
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
    elif stage == "routing":
        if not _write_rules(run, board, names, replace_question=False):
            return
        results = _check(board, model, signals)
        failed = [f for _, findings, _ in results for f in findings if not f.ok]
        _explain(failed)
        _next("Fix what is listed above." if failed else "The wires drawn so far are fine. Carry on routing.",
              "Press B to refill the ground zones and save.",
              "Start the guide again. Choose Finished when every wire is drawn.")
