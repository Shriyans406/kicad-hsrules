"""Look at a board and say what is on it, so the user has less to type."""
from dataclasses import dataclass
from pathlib import Path

from .model import BoardModel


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
