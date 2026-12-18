"""Make small USB boards for testing the ground checks.

    python tests/planeboard.py OUTPUT.kicad_pcb [gap|vias|good]
"""
import shutil
import sys
from pathlib import Path

PROJECT = Path(__file__).parent / "boards" / "plane_gap" / "plane_gap.kicad_pro"
NETS = {"/USB_P": 1, "/USB_N": 2, "GND": 3}


def _zone(layer, x1, x2, filled):
    pts = f"(pts (xy {x1} 2) (xy {x2} 2) (xy {x2} 28) (xy {x1} 28))"
    fill = f'(filled_polygon (layer "{layer}") {pts})' if filled else ""
    return (f'(zone (net 3) (net_name "GND") (layer "{layer}") (hatch edge 0.5)'
            f' (connect_pads (clearance 0.3)) (min_thickness 0.25) (filled_areas_thickness no) (fill yes (thermal_gap 0.5)'
            f' (thermal_bridge_width 0.5)) (polygon {pts}) {fill})')


def _track(net, layer, x1, x2, y):
    return f'(segment (start {x1} {y}) (end {x2} {y}) (width 0.2) (layer "{layer}") (net {NETS[net]}))'


def _via(net, x, y):
    return f'(via (at {x} {y}) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net {NETS[net]}))'


def make_board(path, kind="gap", filled=True):
    """gap: ground split under the pair. vias: layer change with no ground via. good: both fixed."""
    items = []
    if kind == "gap":
        items += [_zone("B.Cu", 5, 38, filled), _zone("B.Cu", 42, 75, filled)]
        items += [_track("/USB_P", "F.Cu", 10, 70, 15), _track("/USB_N", "F.Cu", 10, 70, 15.4)]
    else:
        items += [_zone("B.Cu", 5, 75, filled), _zone("F.Cu", 5, 75, filled)]
        for net, y in (("/USB_P", 15), ("/USB_N", 16)):
            items += [_track(net, "F.Cu", 10, 40, y), _track(net, "B.Cu", 40, 70, y), _via(net, 40, y)]
        if kind == "good":
            items.append(_via("GND", 40, 13.8))
            items.append(_via("GND", 40, 17.2))
    path = Path(path)
    path.write_text(
        '(kicad_pcb (version 20240108) (generator "pcbnew") (generator_version "8.0")\n'
        '(general (thickness 1.6)) (paper "A4")\n'
        '(layers (0 "F.Cu" signal) (31 "B.Cu" signal) (44 "Edge.Cuts" user))\n'
        '(net 0 "") (net 1 "/USB_P") (net 2 "/USB_N") (net 3 "GND")\n'
        '(gr_rect (start 0 0) (end 80 30) (stroke (width 0.1) (type default)) (fill none) (layer "Edge.Cuts"))\n'
        + "\n".join(items) + ")\n", encoding="utf-8", newline="\n")
    shutil.copy(PROJECT, path.with_suffix(".kicad_pro"))
    return path


if __name__ == "__main__":
    print(make_board(sys.argv[1], *sys.argv[2:3]))