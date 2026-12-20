"""Look at the ground under and around a routed pair."""
import math
from collections import Counter
from fnmatch import fnmatchcase

from shapely import make_valid, prepare
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import linemerge, unary_union

from .model import BoardModel

# shortcut: fixed numbers, make them template values if real boards need other ones
MIN_GAP = 0.5   # mm: shorter stretches without ground are ignored
CLEARING = 0.5  # mm: the hole KiCad cuts in the plane around the pair's own vias and pads


def ground_of(model: BoardModel, pattern: str = "*GND*"):
    """Return (ground zones, ground vias)."""
    def is_ground(name: str) -> bool:
        return fnmatchcase(name.upper(), pattern.upper())
    zones = [z for z in model.zones if is_ground(z.net)]
    vias = [v for v in model.vias if is_ground(model.nets.get(v.net, ""))]
    return zones, vias


def _reference_layers(copper: list[str], layer: str) -> list[str]:
    """The copper layers directly above and below."""
    i = copper.index(layer)
    return copper[max(i - 1, 0):i] + copper[i + 1:i + 2]


def _exempt_areas(model: BoardModel, nets: set[int]):
    """Places where a hole in the plane is normal: the pair's own vias and track ends."""
    vias = [v for v in model.vias if v.net in nets]
    areas = [Point(v.at).buffer(v.size / 2 + CLEARING) for v in vias]
    ends = Counter(p for t in [*model.segments, *model.arcs] if t.net in nets for p in (t.start, t.end))
    areas += [Point(p).buffer(2 * CLEARING) for p, n in ends.items() if n == 1]
    return unary_union(areas)


def build_planes(model: BoardModel, zones) -> dict:
    """The ground copper of each layer as one shape. Slow on big boards, so build it once."""
    planes = {}
    for layer in model.copper:
        shapes = [make_valid(Polygon(z.points)) for z in zones if z.layer == layer and len(z.points) > 2]
        planes[layer] = unary_union(shapes)
    return planes


def find_gaps(model: BoardModel, nets: set[int], planes: dict) -> list[tuple[float, float, float, str]]:
    """Stretches of these nets with no ground next to them, as (length mm, x, y, layer)."""
    exempt = _exempt_areas(model, nets)
    bare: dict[tuple[int, str], list] = {}
    unders = {}  # layer -> ground next to it; merging planes is slow, so do it once per layer
    tracks = [(t, [t.start, t.end]) for t in model.segments]
    # shortcut: an arc is checked as two straight lines, sample it properly if large arcs misreport
    tracks += [(t, [t.start, t.mid, t.end]) for t in model.arcs]
    for track, points in tracks:
        if track.net not in nets or math.dist(points[0], points[1]) == 0:
            continue
        under = unders.get(track.layer)
        if under is None:
            under = unders[track.layer] = unary_union(
                [planes[x] for x in _reference_layers(model.copper, track.layer)])
            prepare(under)
        line = LineString(points)
        if under.covers(line):  # the usual case, and much cheaper than cutting the line up
            continue
        left = line.difference(under).difference(exempt)
        if not left.is_empty:
            bare.setdefault((track.net, track.layer), []).append(left)
    found = []
    for (_, layer), pieces in bare.items():
        joined = unary_union(pieces)
        if joined.geom_type != "LineString":
            joined = linemerge(joined)
        for part in getattr(joined, "geoms", [joined]):
            if part.length >= MIN_GAP:
                middle = part.interpolate(0.5, normalized=True)
                found.append((part.length, middle.x, middle.y, layer))
    return found


def far_from_ground(model: BoardModel, nets: set[int], ground_vias, limit: float) -> list:
    """Positions of the pair's vias that have no ground via within limit mm."""
    return [v.at for v in model.vias
            if v.net in nets and not any(math.dist(v.at, g.at) <= limit for g in ground_vias)]