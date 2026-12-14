"""Command line entry point: hsrules lengths BOARD.kicad_pcb"""
import click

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