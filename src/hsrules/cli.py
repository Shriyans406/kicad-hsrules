"""Command line for hsrules. Run  hsrules --help  to see every command."""
import json
import os
from dataclasses import asdict
from pathlib import Path

import click
from rich.markup import escape

from . import __version__
from .check import check_board
from .survey import find_boards, find_signals, layer_info
from .generate import Stackup, build_dru, delay_ps_per_mm, find_pairs
from .kicad import find_kicad_cli, run_drc
from .impedance import ImpedanceError, impedance, width_for_impedance
from .lengths import net_lengths
from .guide import guide as run_guide
from .menu import choose, recover
from .reader import load_board
from .report import github_errors, to_html, to_markdown
from .settings import load_settings, save_settings
from .template import TemplateError, builtin_names, find_template, load_template
from .ui import ask, banner, console, hint, interactive, show_findings, table


def _template(spec):
    try:
        return load_template(find_template(spec))
    except TemplateError as e:
        raise click.ClickException("\n".join(e.problems))


def _er(value):
    er = load_settings()["er"] if value is None else value
    if not 1 <= er <= 15:
        raise click.UsageError("--er must be between 1 and 15 (FR-4 is about 4.3)")
    return er

def _no_pairs(model, interface, match):
    names = sorted(model.net_names())
    return click.ClickException(
        f"No net pairs matching '{interface}' and pattern '{match}'. If your nets are named differently, "
        f"pass --match, for example --match '*DATA*'. Nets on the board: {', '.join(names[:12]) or '(none)'}")



def stackup_options(f):
    """The board numbers every impedance command needs. Saved answers fill in the blanks."""
    for option in reversed([
        click.option("--layer", type=click.Choice(["outer", "inner"]), help="Layer the traces are on."),
        click.option("--height", type=float, help="mm from the trace layer to its plane (inner: plane to plane)."),
        click.option("--gap", type=float, help="mm between the two traces of a pair."),
        click.option("--er", type=float, help="Board material permittivity (default: saved, or 4.3)."),
        click.option("--copper", type=float, help="Copper thickness in mm (default: saved, or 0.035)."),
    ]):
        f = option(f)
    return f


def _structure(layer):
    return "microstrip" if layer == "outer" else "stripline"


def _ask_stack(layer, height, gap, er, copper, single):
    """Use the flag, else the saved answer, and ask only when neither exists."""
    s = load_settings()
    layer = ask("Trace layer (outer or inner)", layer or s.get("layer"), "--layer", choices=["outer", "inner"])
    height = ask("Height in mm (trace layer to its plane; inner: plane to plane)",
                 height if height is not None else s.get("height"), "--height", kind=float)
    if not single:
        gap = ask("Gap in mm between the two traces", gap if gap is not None else s.get("gap"), "--gap", kind=float)
    return layer, height, gap, _er(er), s["copper"] if copper is None else copper


@click.group(invoke_without_command=True)
@click.version_option(package_name="hsrules")
@click.pass_context
def main(ctx):
    """hsrules: KiCad high-speed rule generator and board checker.

    \b
    Start here:  hsrules guide                 be walked through it step by step
                 hsrules scan                  see what is on your board
                 hsrules setup                 tell it about your board once
                 hsrules rules BOARD           write the KiCad rules file
                 hsrules check BOARD           check the routed board
    Or just run  hsrules  for the guided screen: arrow keys, or type a word.
    """
    if ctx.invoked_subcommand is None:
        if not interactive():
            click.echo(ctx.get_help())
            return
        banner(__version__)
        while (words := choose()) is not None:
            while words:
                try:
                    main.main(words, standalone_mode=False)
                    break
                except click.ClickException as e:
                    e.show()
                    words = recover(words, e.format_message())  # a fix to try, or None to stop
                except SystemExit:
                    break  # a failed check is a result here, not a reason to close the menu
                except click.Abort:
                    break
            click.pause("Press any key to go back to the menu ...")


@main.command()
@click.option("--for", "interface", help="Interface to use, for example usb2.")
@click.option("--layer", type=click.Choice(["outer", "inner"]), help="Layer your traces are on.")
@click.option("--height", type=float, help="mm from the trace layer to its plane (inner: plane to plane).")
@click.option("--gap", type=float, help="mm between the two traces of a pair.")
@click.option("--er", type=float, help="Board material permittivity. FR-4 is about 4.3.")
@click.option("--copper", type=float, help="Copper thickness in mm.")
def setup(interface, layer, height, gap, er, copper):
    """Answer a few questions about your board once. Other commands remember the answers."""
    now = load_settings()
    values = {
        "interface": ask("Interface", interface, "--for", now["interface"], choices=builtin_names()),
        "layer": ask("Trace layer (outer = top or bottom, inner = between planes)", layer, "--layer",
                     now.get("layer"), choices=["outer", "inner"]),
        "height": ask("Height in mm (trace layer to its plane; inner layers: plane to plane)", height,
                      "--height", now.get("height"), float),
        "gap": ask("Gap in mm between the two traces of a pair", gap, "--gap", now.get("gap"), float),
        "er": ask("Board material er (FR-4 is about 4.3)", er, "--er", now["er"], float),
        "copper": ask("Copper thickness in mm (1 oz is 0.035)", copper, "--copper", now["copper"], float),
    }
    _template(values["interface"])
    path = save_settings(values)
    table("Saved settings", ["setting", "value"], [[k, v] for k, v in values.items()])
    console.print(f"[ok]Saved[/] to {escape(str(path))}")
    hint("Next: run  hsrules rules YOUR_BOARD.kicad_pcb")


@main.command()
@click.argument("name", required=False)
def interfaces(name):
    """List the built-in interfaces, or show the rules of one (hsrules interfaces usb2)."""
    if name is None:
        rows = []
        for n in builtin_names():
            t = _template(n)
            rows.append([n, t.title, len(t.rules), sum(not r.verified for r in t.rules)])
        table("Built-in interfaces", ["name", "title", "rules", "unverified"], rows)
        hint("See the rules of one:  hsrules interfaces usb2")
        return
    t = _template(name)
    rows = []
    for r in t.rules:
        limit = "required" if r.kind == "reference_plane" else f"{r.value:g} {r.unit}"
        if r.tolerance_percent:
            limit += f" +/-{r.tolerance_percent:g}%"
        status = "[ok]verified[/]" if r.verified else "[warn]UNVERIFIED[/]"
        rows.append([r.id, limit, r.confidence, status, ", ".join(r.sources)])
    table(f"{t.interface}: {t.title}", ["rule", "limit", "confidence", "status", "sources"], rows)
    looks_for = ["DQS pairs, each with its DQ and DM nets"] if any(p.byte_lanes for p in t.pairs) else []
    looks_for += [x for p in t.pairs for x in p.names]
    hint("Nets it looks for: " + escape(", ".join(looks_for) or "any pair"))
    hint("UNVERIFIED means the number comes from secondary sources. Check it against the official document.")


@main.command()
@click.option("--ohms", type=float, help="Impedance you want, for example 90.")
@click.option("--single", is_flag=True, help="One trace instead of a pair.")
@stackup_options
def width(ohms, single, layer, height, gap, er, copper):
    """Trace width in mm that gives the impedance you want (approximate)."""
    ohms = ask("Impedance you want in ohms", ohms, "--ohms", None, float)
    layer, height, gap, er, copper = _ask_stack(layer, height, gap, er, copper, single)
    mode = "single_ended" if single else "differential"
    try:
        w = width_for_impedance(_structure(layer), mode, ohms, height, er, copper, gap)
    except ImpedanceError as e:
        raise click.ClickException(str(e))
    console.print(f"[ok]{w:.3f} mm[/] is the trace width for {ohms:g} ohm "
                  f"({'one trace' if single else 'a pair'}, {layer} layer)")
    hint("Approximate (closed-form formulas). Confirm with your board house's calculator.")


@main.command()
@click.option("--trace-width", "trace_width", type=float, help="Trace width in mm.")
@click.option("--single", is_flag=True, help="One trace instead of a pair.")
@stackup_options
def ohms(trace_width, single, layer, height, gap, er, copper):
    """Impedance that a trace width gives (approximate)."""
    trace_width = ask("Trace width in mm", trace_width, "--trace-width", None, float)
    layer, height, gap, er, copper = _ask_stack(layer, height, gap, er, copper, single)
    mode = "single_ended" if single else "differential"
    try:
        z = impedance(_structure(layer), mode, trace_width, height, er, copper, gap)
    except ImpedanceError as e:
        raise click.ClickException(str(e))
    console.print(f"[ok]{z:.1f} ohm[/] at {trace_width:g} mm "
                  f"({'one trace' if single else 'a pair'}, {layer} layer)")
    hint("Approximate (closed-form formulas). Confirm with your board house's calculator.")


def _tracks(signal):
    if signal.routed == len(signal.pairs):
        return "[ok]yes[/]"
    return f"[warn]{signal.routed} of {len(signal.pairs)}[/]" if signal.routed else "[warn]not yet[/]"


def _show_scan(path):
    hint(f"Reading {escape(path.name)} ...")
    try:
        model = load_board(path)
    except ValueError as e:
        raise click.ClickException(f"{path}: {e}")
    signals = find_signals(model)
    console.print(f"[title]{escape(path.name)}[/]: {len(model.copper)} copper layers")
    if not signals:
        console.print("[warn]No fast signals recognised.[/] They are found by net name, "
                      "for example USB_D_P and USB_D_N.")
        return
    table("Fast signals found", ["interface", "what it is", "pairs", "tracks"],
          [[s.interface, s.title, len(s.pairs), _tracks(s)] for s in signals])
    used = {layer for s in signals for layer in s.layers}
    infos = [layer_info(model, layer) for layer in model.copper if layer in used or not used]
    if infos and all(infos):
        table("Layers for those signals" if used else "Your copper layers",
              ["layer", "kind", "height mm", "er"],
              [[i.layer, i.structure, f"{i.height:g}", f"{i.er:g}"] for i in infos])
    else:
        hint("This board file does not give all the layer heights, so you will be asked for them.")
    if any(s.interface == "ddr3" for s in signals):
        hint("The ddr3 limits are for DDR3. For DDR4 or other memory, use your chip maker's numbers.")


@main.command()
@click.argument("board", required=False, type=click.Path(exists=True, dir_okay=False))
def scan(board):
    """See what is on a board: fast signals, tracks and layer heights."""
    boards = [Path(board)] if board else find_boards()
    if not boards:
        raise click.ClickException("No .kicad_pcb file here. Go to your project folder, or run  hsrules scan PATH")
    for path in boards:
        _show_scan(path)


@main.command()
@click.argument("board", type=click.Path(exists=True, dir_okay=False))
@click.option("--for", "interfaces", multiple=True,
              help="Interface to use. Repeat it for several: --for usb2 --for ethernet.")
@click.option("--match", default="*", help="Only pairs whose positive net matches, e.g. '*USB*'.")
@click.option("-o", "--output", type=click.Path(dir_okay=False),
              help="Where to write. Default: next to the board, same name, .kicad_dru.")
@click.option("--force", is_flag=True, help="Overwrite the rules file if it exists.")
@stackup_options
def rules(board, interfaces, match, output, force, layer, height, gap, er, copper):
    """Write the KiCad rules file (.kicad_dru) for a board."""
    s = load_settings()
    templates = [_template(n) for n in dict.fromkeys(interfaces or [s["interface"]])]
    er = _er(er)
    layer = layer or s.get("layer")
    height = s.get("height") if height is None else height
    gap = s.get("gap") if gap is None else gap
    copper = s["copper"] if copper is None else copper
    if (layer is None) != (height is None):
        raise click.UsageError("--layer and --height go together. Run  hsrules setup  to save them.")
    stackup = Stackup(_structure(layer), height, copper, gap) if layer else None
    if stackup and gap is None and any(r.kind == "impedance" and r.mode == "differential"
                                       for t in templates for r in t.rules):
        raise click.UsageError("--gap is required: this interface has a differential impedance rule")
    model = load_board(board)
    found = []
    for tpl in templates:
        pairs = find_pairs(tpl, model.net_names(), match)
        if pairs:
            found.append((tpl, pairs))
        elif len(templates) > 1:
            console.print(f"[warn]No {tpl.interface} pairs found on this board.[/]")
    if not found:
        raise _no_pairs(model, ", ".join(t.interface for t in templates), match)
    every = [p.positive for _, pairs in found for p in pairs]
    twice = sorted({n for n in every if every.count(n) > 1})
    if twice:
        raise click.ClickException(
            f"{', '.join(twice)} matched more than one interface, so the rules would clash. Change --match.")
    out = Path(output) if output else Path(board).with_suffix(".kicad_dru")
    if out.exists() and not force:
        raise click.ClickException(f"{out} already exists. Use --force to overwrite it, or -o to write elsewhere.")
    try:
        texts = [build_dru(tpl, pairs, er, stackup) for tpl, pairs in found]
    except ImpedanceError as e:
        raise click.ClickException(str(e))
    # one file holds every interface, with a single version line at the top
    text = texts[0] + "".join(t.removeprefix("(version 1)\n") for t in texts[1:])
    out.write_text(text, encoding="utf-8", newline="\n")
    table("Pairs found", ["positive", "negative", "interface"],
          [[escape(p.positive), escape(p.negative), t.interface] for t, pairs in found for p in pairs])
    
    for t, pairs in found:
        for p in pairs:
            if p.lane is not None:
                hint(f"Byte lane {p.lane}: {len(p.data)} DQ/DM nets go with {escape(p.positive)}")

    console.print(f"[ok]Wrote[/] {escape(str(out))}")
    hint(f"Assumed er {er:g} = {delay_ps_per_mm(er):.3f} ps/mm (turns ps limits into mm).")
    if stackup is None:
        console.print("[warn]No stack-up known, so no trace width rules were written.[/] Run  hsrules setup  to add them.")
    all_rules = [r for t, _ in found for r in t.rules]
    unverified = sum(not r.verified for r in all_rules)
    if unverified:
        console.print(f"[warn]{unverified} of {len(all_rules)} rules are not verified against a primary source.[/]")
    hint("Next: hsrules check BOARD")


@main.command()
@click.argument("board", type=click.Path(exists=True, dir_okay=False))
def lengths(board):
    """Print the routed length and via count of every net."""
    model = load_board(board)
    rows = sorted(net_lengths(model).values(), key=lambda n: n.name)
    if not rows:
        click.echo("No routed nets found.")
        return
    table("Routed nets", ["net", "length mm", "vias", "layers"],
          [[escape(r.name), f"{r.total:.3f}", r.vias,
            ", ".join(f"{k} {v:.3f}" for k, v in sorted(r.per_layer.items()))] for r in rows])


@main.command()
@click.argument("board", type=click.Path(exists=True, dir_okay=False))
@click.option("--for", "interface", help="Interface to use (default: saved, or usb2).")
@click.option("--match", default="*", show_default=True, help="Only pairs whose positive net matches this pattern.")
@click.option("--er", type=float, help="Board material permittivity (default: saved, or 4.3).")
@click.option("--ground", default="*GND*", show_default=True, help="Name pattern of your ground net.")
@click.option("--json", "as_json", is_flag=True, help="Print the result as JSON.")
@click.option("--report", type=click.Path(dir_okay=False), help="Also save the result as a web page, e.g. report.html.")
def check(board, interface, match, er, ground, as_json, report):
    """Check a routed board. Exit code 1 if any rule fails."""
    tpl = _template(interface or load_settings()["interface"])
    model = load_board(board)
    findings, skipped = check_board(tpl, model, _er(er), match, ground)
    if not findings:
        if any("no tracks yet" in s for s in skipped):
            raise click.ClickException(
                f"Found {tpl.interface} pairs, but none has tracks yet. Route them in KiCad, then check again.")
        raise _no_pairs(model, tpl.interface, match)
    failed = [f for f in findings if not f.ok]
    if as_json:
        click.echo(json.dumps({"ok": not failed, "findings": [asdict(f) for f in findings],
                               "not_checked": skipped}, indent=2))
    else:
        show_findings(tpl.interface, findings, skipped)
        if failed:
            console.print(f"[bad]{len(failed)} of {len(findings)} checks failed.[/]")
        else:
            console.print(f"[ok]All {len(findings)} checks passed.[/]")
    _publish(Path(board).name, tpl, findings, skipped, report, quiet=as_json)
    raise SystemExit(1 if failed else 0)


def _publish(name, tpl, findings, skipped, report, quiet):
    """Write the report file, and talk to GitHub when running in a workflow."""
    unverified = sum(not r.verified for r in tpl.rules)
    try:
        if report:
            out = Path(report)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(to_html(name, tpl.interface, findings, skipped, unverified), encoding="utf-8")
            if not quiet:
                hint(f"Report saved to {escape(str(out))}")
        if os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
                f.write(to_markdown(name, findings, skipped, unverified))
    except OSError as e:
        raise click.ClickException(f"Could not write the report: {e}")
    if os.environ.get("GITHUB_ACTIONS") == "true" and not quiet:
        for line in github_errors(findings):
            click.echo(line)


@main.command()
@click.argument("board", type=click.Path(exists=True, dir_okay=False))
def drc(board):
    """Run KiCad's own design rule check (uses the .kicad_dru next to the board)."""
    if not Path(board).with_suffix(".kicad_dru").exists():
        console.print("[warn]No .kicad_dru next to this board. Run  hsrules rules BOARD  first.[/]")
    try:
        found = run_drc(board)
    except FileNotFoundError as e:
        raise click.ClickException(str(e))
    except Exception as e:
        raise click.ClickException(f"KiCad could not check the board: {e}")
    if not found:
        console.print("[ok]KiCad found no violations.[/]")
        return
    table("KiCad violations", ["type", "count"], [[k, v] for k, v in found.most_common()])
    raise SystemExit(1)


@main.command()
@click.argument("board", required=False, type=click.Path(exists=True, dir_okay=False))
def guide(board):
    """Be guided: say where you are and the right steps are run for you."""
    if not interactive():
        raise click.ClickException("The guide asks questions, so it needs a real terminal window.")

    def run(words):
        try:
            main.main(words, standalone_mode=False)
        except SystemExit:
            pass  # failed checks are a result, the guide carries on
        except click.ClickException as e:
            e.show()
            return False
        return True
    try:
        run_guide(run, board)
    except (ValueError, OSError) as e:
        raise click.ClickException(f"Could not finish: {e}")


UPDATE = "irm https://raw.githubusercontent.com/Shriyans406/kicad-hsrules/main/install.ps1 | iex"


@main.command()
def doctor():
    """Check that everything hsrules needs is in place."""
    kicad = find_kicad_cli()
    settings = Path.cwd() / "hsrules.toml"
    rows = [
        ["hsrules", "[ok]OK[/]", f"version {__version__}"],
        ["Built-in interfaces", "[ok]OK[/]" if builtin_names() else "[bad]MISSING[/]", ", ".join(builtin_names())],
        ["KiCad (kicad-cli)", "[ok]OK[/]" if kicad else "[warn]NOT FOUND[/]",
         escape(kicad) if kicad else "Needed only for  hsrules drc . Install KiCad 8 or newer."],
        ["Saved settings", "[ok]OK[/]" if settings.exists() else "[warn]NONE YET[/]",
         escape(str(settings)) if settings.exists() else "Run  hsrules setup"],
    ]
    table("hsrules doctor", ["check", "status", "detail"], rows)
    hint("To update on Windows, run this in PowerShell:")
    console.print(UPDATE, soft_wrap=True, highlight=False)  # one line, so it can be copied
