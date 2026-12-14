"""Command line entry point: hsrules lengths BOARD.kicad_pcb"""
from pathlib import Path

import click

from .generate import build_dru, delay_ps_per_mm, find_pairs
from .lengths import net_lengths
from .reader import load_board
from .template import TemplateError, load_template

@click.group()
def main():
    """hsrules: KiCad high-speed rule generator and board checker."""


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
              help="Relative permittivity of the board material, used to turn ps into mm.")
@click.option("-o", "--output", type=click.Path(dir_okay=False),
              help="Where to write the rules. Default: next to the board, same name, .kicad_dru.")
@click.option("--force", is_flag=True, help="Overwrite the output file if it exists.")
def generate(template_path, pcb, match, er, output, force):
    """Write a KiCad .kicad_dru rules file for the nets of a board."""
    try:
        t = load_template(template_path)
    except TemplateError as e:
        click.echo(f"INVALID  {template_path}")
        for problem in e.problems:
            click.echo(f"  - {problem}")
        raise SystemExit(1)
    model = load_board(pcb)
    pairs = find_pairs(t, model.nets.values(), match)
    if not pairs:
        names = sorted(n for n in model.nets.values() if n)
        raise click.ClickException(
            f"No net pairs matching template '{t.interface}' and pattern '{match}'. "
            f"Nets on the board: {', '.join(names[:12]) or '(none)'}")
    out = Path(output) if output else Path(pcb).with_suffix(".kicad_dru")
    if out.exists() and not force:
        raise click.ClickException(f"{out} already exists. Use --force to overwrite it, or -o to write elsewhere.")
    out.write_text(build_dru(t, pairs, er), encoding="utf-8", newline="\n")
    for p in pairs:
        click.echo(f"pair  {p.positive}  {p.negative}")
    unverified = sum(1 for r in t.rules if not r.verified)
    click.echo(f"wrote {out}")
    click.echo(f"assumed er {er:g} = {delay_ps_per_mm(er):.3f} ps/mm")
    if unverified:
        click.echo(f"warning: {unverified} of {len(t.rules)} template rules are not verified against a primary source")