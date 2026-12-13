"""Command line entry point: hsrules lengths BOARD.kicad_pcb"""
import click

from .lengths import net_lengths
from .reader import load_board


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