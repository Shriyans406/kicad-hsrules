"""Look at a board and say what is on it, so the user has less to type."""
from dataclasses import dataclass
from pathlib import Path

from .generate import PairNets, find_pairs
from .lengths import net_lengths
from .model import BoardModel
from .template import builtin_names, find_template, load_template


@dataclass
class LayerInfo:
    layer: str
    structure: str   # "outer" or "inner"
    height: float    # mm: outer: to the plane below or above; inner: plane to plane
    er: float
    copper: float    # mm: thickness of the trace copper


def layer_info(model: BoardModel, layer: str) -> LayerInfo | None:
    """The impedance numbers for one copper layer, taking the next copper layers as its planes."""
    names = [name for name, _, _ in model.stackup]
    coppers = [i for i, name in enumerate(names) if name.endswith(".Cu")]
    if layer not in names or len(coppers) < 2:
        return None
    here = coppers.index(names.index(layer))
    outer = here in (0, len(coppers) - 1)
    first = coppers[max(here - 1, 0)]
    last = coppers[min(here + 1, len(coppers) - 1)]
    between = model.stackup[first + 1:last]
    trace = model.stackup[names.index(layer)][1]
    insulation = [(t, er) for name, t, er in between if not name.endswith(".Cu")]
    if trace is None or not insulation or any(t is None or er is None for t, er in insulation):
        return None
    height = sum(t for t, _ in insulation)
    er = sum(t * er for t, er in insulation) / height
    if not outer:
        height += trace
    return LayerInfo(layer, "outer" if outer else "inner", round(height, 4), round(er, 3), trace)


@dataclass
class Signal:
    interface: str
    title: str
    pairs: list[PairNets]
    routed: int          # pairs whose nets all have some track
    layers: list[str]    # copper layers those tracks use, top to bottom


def find_signals(model: BoardModel) -> list[Signal]:
    """The fast interfaces on a board, judged by the net names."""
    names = {n for n in [*model.nets.values(), *model.pad_nets] if n and not n.startswith("unconnected-")}
    lengths = net_lengths(model)
    found = []
    for name in builtin_names():
        template = load_template(find_template(name))
        pairs = find_pairs(template, names)
        if not pairs:
            continue
        nets = [[p.positive, p.negative, *p.data] for p in pairs]
        routed = sum(all(x in lengths and lengths[x].total > 0 for x in group) for group in nets)
        used = {layer for group in nets for x in group if x in lengths for layer in lengths[x].per_layer}
        found.append(Signal(name, template.title, pairs, routed, [c for c in model.copper if c in used]))
    return found


def find_boards(folder=None) -> list[Path]:
    """Board files in the folder. If there are none, look one folder further down."""
    folder = Path(folder or Path.cwd())
    return sorted(folder.glob("*.kicad_pcb")) or sorted(folder.glob("*/*.kicad_pcb"))
