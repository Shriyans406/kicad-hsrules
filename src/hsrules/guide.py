"""The guided assistant: asks where you are with the board, then runs what is needed."""
from pathlib import Path

from rich.markup import escape

from . import menu
from .advice import explain
from .check import check_board
from .kicad import find_kicad_cli
from .report import to_html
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
            limit = f", limit {f.allowed}" if f.limit else ""  # "limit 0" reads badly for a count
            console.print(f"  {escape(f.pair)}: {escape(f.measured)}{limit}{escape(note)}")
        if len(failed) > 5:
            hint(f"  and {len(failed) - 5} more, listed in the table above")
        console.print(f"  [ok]Fix:[/] {escape(fix)}")


def _save_report(board, results):
    for template, findings, skipped in results:
        out = Path(board).with_name(f"hsrules-report-{template.interface}.html")
        unverified = sum(not r.verified for r in template.rules)
        try:
            out.write_text(to_html(Path(board).name, template.interface, findings, skipped, unverified),
                           encoding="utf-8")
        except OSError as e:
            console.print(f"[bad]Could not write the report:[/] {escape(str(e))}")
            return
        hint(f"Report saved to {escape(str(out))}")


def _finished(run, board, model, signals):
    for s in signals:
        if s.routed < len(s.pairs):
            console.print(f"[warn]{s.interface}: {len(s.pairs) - s.routed} of {len(s.pairs)} pairs "
                          "are not fully drawn yet.[/]")
    results = _check(board, model, signals)
    failed = [f for _, findings, _ in results for f in findings if not f.ok]
    _explain(failed)
    if results and pick("Save a web page report you can send to others?", [("Yes", True), ("No", False)]):
        _save_report(board, results)
    if find_kicad_cli() is None:
        hint("KiCad's own check was skipped: kicad-cli was not found.")
    else:
        hint("Now asking KiCad to run its own check. This can take a while.")
        run(["drc", board])
    total = sum(len(findings) for _, findings, _ in results)
    unfinished = any(s.routed < len(s.pairs) for s in signals)
    if failed:
        console.print(f"\n[bad]Not ready: {len(failed)} of {total} hsrules checks failed.[/]")
    elif unfinished or not results:
        console.print("\n[warn]Not finished: some wires are still missing.[/]")
    else:
        console.print(f"\n[ok]All {total} hsrules checks passed.[/] See the notes above for what was not checked.")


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
        hint("Rename the two nets of a pair so they say what they are and end in _P and _N "
             "(for example USB_D_P, ETH_TX_P or PCIE_RX_P), then start the guide again.")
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
    elif stage == "finished":
        if _write_rules(run, board, names, replace_question=False):
            _finished(run, board, model, signals)
