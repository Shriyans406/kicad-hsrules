"""Command line entry point: hsrules lengths BOARD.kicad_pcb"""
import json
from dataclasses import asdict
from pathlib import Path

import click

from .check import check_board
from .generate import Stackup, build_dru, delay_ps_per_mm, find_pairs
from .impedance import ImpedanceError, impedance, width_for_impedance
from .lengths import net_lengths
from .reader import load_board
from .settings import load_settings, save_settings
from .template import TemplateError, builtin_names, find_template, load_template
from .ui import ask, console, hint, table


@click.group()
def main():
    """hsrules: KiCad high-speed rule generator and board checker."""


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
    try:
        find_template(values["interface"])
    except TemplateError as e:
        raise click.ClickException(str(e))
    path = save_settings(values)
    table("Saved settings", ["setting", "value"], [[k, v] for k, v in values.items()])
    console.print(f"[ok]Saved[/] to {path}")
    hint("Next: run  hsrules rules YOUR_BOARD.kicad_pcb")


@main.command()
@click.argument("pcb", type=click.Path(exists=True, dir_okay=False))
def lengths(pcb):
    """Print the routed length and via count of every net."""
    model = load_board(pcb)
    rows = sorted(net_lengths(model).values(), key=lambda n: n.name)
    if not rows:
        click.echo("No routed nets found.")
        return
    width = max(len(r.name) for r in rows)
    click.echo(f"{'net'.ljust(width)}  {'length mm':>10}  {'vias':>4}  layers")
    for r in rows:
        layers = ", ".join(f"{k} {v:.3f}" for k, v in sorted(r.per_layer.items()))
        click.echo(f"{r.name.ljust(width)}  {r.total:>10.3f}  {r.vias:>4}  {layers}")


@main.group()
def template():
    """Work with interface templates."""


@template.command("check")
@click.argument("path", type=click.Path(exists=True, dir_okay=False))
def template_check(path):
    """Check that a template file is valid."""
    try:
        t = load_template(path)
    except TemplateError as e:
        click.echo(f"INVALID  {path}")
        for problem in e.problems:
            click.echo(f"  - {problem}")
        raise SystemExit(1)
    unverified = sum(1 for r in t.rules if not r.verified)
    click.echo(f"OK  {t.interface}  {t.title}")
    click.echo(f"{len(t.rules)} rules, {unverified} not yet verified against a primary source")


@template.command("show")
@click.argument("path", type=click.Path(exists=True, dir_okay=False))
def template_show(path):
    """Print every rule with its source and verification status."""
    try:
        t = load_template(path)
    except TemplateError:
        click.echo("INVALID: run 'hsrules template check' to see why")
        raise SystemExit(1)
    click.echo(f"{t.interface}: {t.title}")
    for r in t.rules:
        value = "required" if r.kind == "reference_plane" else f"{r.value:g} {r.unit}"
        if r.tolerance_percent:
            value += f" +/-{r.tolerance_percent:g}%"
        status = "verified" if r.verified else "UNVERIFIED"
        click.echo(f"  {r.id:<24} {r.kind:<16} {value:<16} {r.confidence:<14} {status}")
        click.echo(f"      sources: {', '.join(r.sources)}")


@main.command()
@click.option("--template", "template_path", required=True,
              type=click.Path(exists=True, dir_okay=False), help="Interface template (YAML).")
@click.option("--pcb", required=True, type=click.Path(exists=True, dir_okay=False),
              help="The board file the rules are for.")
@click.option("--match", default="*", show_default=True,
              help="Only use pairs whose positive net matches this pattern, e.g. '*USB*'.")
@click.option("--er", default=4.3, show_default=True, type=click.FloatRange(1, 15),
              help="Relative permittivity of the board material.")
@click.option("-o", "--output", type=click.Path(dir_okay=False),
              help="Where to write the rules. Default: next to the board, same name, .kicad_dru.")
@click.option("--force", is_flag=True, help="Overwrite the output file if it exists.")
@click.option("--structure", type=click.Choice(["microstrip", "stripline"]),
              help="Trace type: microstrip (outer layer) or stripline (inner layer). Turns on width rules.")
@click.option("--h", "height", type=click.FloatRange(min=0, min_open=True),
              help="mm from the trace layer to its plane (microstrip), or between the two planes (stripline).")
@click.option("--copper", default=0.035, show_default=True, type=click.FloatRange(min=0),
              help="Copper thickness in mm.")
@click.option("--gap", type=click.FloatRange(min=0, min_open=True),
              help="mm between the two traces of a pair. Needed for differential width rules.")
def generate(template_path, pcb, match, er, output, force, structure, height, copper, gap):
    """Write a KiCad .kicad_dru rules file for the nets of a board."""
    try:
        tpl = load_template(template_path)
    except TemplateError as e:
        click.echo(f"INVALID  {template_path}")
        for problem in e.problems:
            click.echo(f"  - {problem}")
        raise SystemExit(1)
    if (structure is None) != (height is None):
        raise click.UsageError("--structure and --h must be given together")
    stackup = Stackup(structure, height, copper, gap) if structure else None
    needs_gap = any(r.kind == "impedance" and r.mode == "differential" for r in tpl.rules)
    if stackup and needs_gap and gap is None:
        raise click.UsageError("--gap is required: the template has a differential impedance rule")
    model = load_board(pcb)
    pairs = find_pairs(tpl, model.nets.values(), match)
    if not pairs:
        names = sorted(n for n in model.nets.values() if n)
        raise click.ClickException(
            f"No net pairs matching template '{tpl.interface}' and pattern '{match}'. "
            f"Nets on the board: {', '.join(names[:12]) or '(none)'}")
    out = Path(output) if output else Path(pcb).with_suffix(".kicad_dru")
    if out.exists() and not force:
        raise click.ClickException(f"{out} already exists. Use --force to overwrite it, or -o to write elsewhere.")
    try:
        text = build_dru(tpl, pairs, er, stackup)
    except ImpedanceError as e:
        raise click.ClickException(str(e))
    out.write_text(text, encoding="utf-8", newline="\n")
    for p in pairs:
        click.echo(f"pair  {p.positive}  {p.negative}")
    click.echo(f"wrote {out}")
    click.echo(f"assumed er {er:g} = {delay_ps_per_mm(er):.3f} ps/mm")
    if stackup is None:
        click.echo("no stack-up given: no track width rules written (use --structure and --h)")
    unverified = sum(1 for r in tpl.rules if not r.verified)
    if unverified:
        click.echo(f"warning: {unverified} of {len(tpl.rules)} template rules are not verified against a primary source")


@main.command("impedance")
@click.option("--structure", required=True, type=click.Choice(["microstrip", "stripline"]))
@click.option("--mode", required=True, type=click.Choice(["single_ended", "differential"]))
@click.option("--h", "height", required=True, type=click.FloatRange(min=0, min_open=True),
              help="mm to the plane (microstrip), or between the two planes (stripline).")
@click.option("--er", default=4.3, show_default=True, type=click.FloatRange(1, 15))
@click.option("--copper", default=0.035, show_default=True, type=click.FloatRange(min=0))
@click.option("--gap", type=click.FloatRange(min=0, min_open=True),
              help="mm between the two traces (differential only).")
@click.option("--target", type=float, help="Impedance in ohms: print the width that gives it.")
@click.option("--width", type=float, help="Trace width in mm: print the impedance it gives.")
def impedance_cmd(structure, mode, height, er, copper, gap, target, width):
    """Approximate impedance calculator: width for a target, or impedance for a width."""
    if (target is None) == (width is None):
        raise click.UsageError("give exactly one of --target and --width")
    try:
        if target is not None:
            w = width_for_impedance(structure, mode, target, height, er, copper, gap)
            click.echo(f"width for {target:g} ohm: {w:.3f} mm")
        else:
            z = impedance(structure, mode, width, height, er, copper, gap)
            click.echo(f"impedance at {width:g} mm: {z:.1f} ohm")
    except ImpedanceError as e:
        raise click.ClickException(str(e))
    click.echo("approximate (closed-form formulas): confirm with your board house's calculator")

@main.command()
@click.option("--template", "template_path", required=True,
              type=click.Path(exists=True, dir_okay=False), help="Interface template (YAML).")
@click.option("--pcb", required=True, type=click.Path(exists=True, dir_okay=False))
@click.option("--match", default="*", show_default=True, help="Only pairs whose positive net matches this pattern.")
@click.option("--er", default=4.3, show_default=True, type=click.FloatRange(1, 15),
              help="Relative permittivity, used to turn ps limits into mm.")
@click.option("--json", "as_json", is_flag=True, help="Print the result as JSON.")
def check(template_path, pcb, match, er, as_json):
    """Check a routed board against a template. Exit code 1 if any rule fails."""
    try:
        tpl = load_template(template_path)
    except TemplateError as e:
        raise click.ClickException("; ".join(e.problems))
    findings, skipped = check_board(tpl, load_board(pcb), er, match)
    if not findings:
        raise click.ClickException(f"No net pairs matching template '{tpl.interface}' and pattern '{match}'.")
    failed = [f for f in findings if not f.ok]
    if as_json:
        click.echo(json.dumps({"ok": not failed, "findings": [asdict(f) for f in findings],
                               "not_checked": skipped}, indent=2))
    else:
        for f in findings:
            value = lambda x: f"{x:.3f} {f.unit}" if f.unit else f"{x:g}"
            click.echo(f"{'PASS' if f.ok else 'FAIL'}  {f.rule}  {f.pair}  {f.what} {value(f.actual)}  limit {value(f.limit)}")
        if skipped:
            click.echo(f"not checked yet: {', '.join(skipped)}")
        click.echo(f"{len(failed)} of {len(findings)} checks failed")
    raise SystemExit(1 if failed else 0)