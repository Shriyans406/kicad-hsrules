"""Read a .kicad_pcb file into a BoardModel."""
from kiutils.board import Board
from kiutils.items.brditems import Arc as KArc
from kiutils.items.brditems import Segment as KSegment
from kiutils.items.brditems import Via as KVia

from .model import Arc, BoardModel, Segment, Via

def load_board(path: str) -> BoardModel:
    raw = Board.from_file(path)
    model = BoardModel()
    for net in raw.nets:
        model.nets[net.number] = net.name
    for item in raw.traceItems:
        if isinstance(item, KSegment):
            model.segments.append(Segment(
                net=item.net, layer=item.layer, width=item.width,
                start=(item.start.X, item.start.Y), end=(item.end.X, item.end.Y)))
        elif isinstance(item, KArc):
            model.arcs.append(Arc(
                net=item.net, layer=item.layer, width=item.width,
                start=(item.start.X, item.start.Y),
                mid=(item.mid.X, item.mid.Y),
                end=(item.end.X, item.end.Y)))
        elif isinstance(item, KVia):
            model.vias.append(Via(
                net=item.net, at=(item.position.X, item.position.Y),
                size=item.size, drill=item.drill, layers=tuple(item.layers)))
    return model