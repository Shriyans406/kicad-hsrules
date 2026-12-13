"""Add up trace length and count vias for every net."""
from collections import defaultdict
from dataclasses import dataclass, field

from .model import BoardModel


@dataclass
class NetLength:
    name: str
    total: float = 0.0
    per_layer: dict[str, float] = field(default_factory=lambda: defaultdict(float))
    vias: int = 0

def net_lengths(model: BoardModel) -> dict[str, NetLength]:
    result: dict[str, NetLength] = {}

    def entry(net_number: int) -> NetLength | None:
        name = model.nets.get(net_number, "")
        if not name:
            return None
        return result.setdefault(name, NetLength(name))

    for track in [*model.segments, *model.arcs]:
        e = entry(track.net)
        if e:
            e.total += track.length
            e.per_layer[track.layer] += track.length
    for via in model.vias:
        e = entry(via.net)
        if e:
            e.vias += 1
    return result