"""Plain objects that describe a board. Nothing here knows about KiCad files."""
import math
from dataclasses import dataclass, field

Point = tuple[float, float]


@dataclass
class Segment:
    net: int
    layer: str
    width: float
    start: Point
    end: Point

    @property
    def length(self) -> float:
        return math.dist(self.start, self.end)

@dataclass
class Arc:
    net: int
    layer: str
    width: float
    start: Point
    mid: Point
    end: Point

    @property
    def length(self) -> float:
        ax, ay = self.start
        bx, by = self.mid
        cx, cy = self.end
        d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
        if abs(d) < 1e-12:
            # the three points are in a straight line, so it is not really curved
            return math.dist(self.start, self.end)
        a2, b2, c2 = ax * ax + ay * ay, bx * bx + by * by, cx * cx + cy * cy
        # centre of the circle through the three points
        ux = (a2 * (by - cy) + b2 * (cy - ay) + c2 * (ay - by)) / d
        uy = (a2 * (cx - bx) + b2 * (ax - cx) + c2 * (bx - ax)) / d
        radius = math.hypot(ax - ux, ay - uy)
        # angle of each of the three points as seen from the centre
        t1 = math.atan2(ay - uy, ax - ux)
        t2 = math.atan2(by - uy, bx - ux)
        t3 = math.atan2(cy - uy, cx - ux)
        full = 2 * math.pi
        sweep_to_end = (t3 - t1) % full
        sweep_to_mid = (t2 - t1) % full
        # go the way that passes through the middle point
        sweep = sweep_to_end if sweep_to_mid <= sweep_to_end else full - sweep_to_end
        return radius * sweep

@dataclass
class Via:
    net: int
    at: Point
    size: float
    drill: float
    layers: tuple[str, ...]


@dataclass
class Zone:
    net: str
    layer: str
    points: list[Point]  # empty if the zone has not been filled


@dataclass
class BoardModel:
    nets: dict[int, str] = field(default_factory=dict)
    segments: list[Segment] = field(default_factory=list)
    arcs: list[Arc] = field(default_factory=list)
    vias: list[Via] = field(default_factory=list)
    zones: list[Zone] = field(default_factory=list)
    copper: list[str] = field(default_factory=list)  # copper layers, top to bottom
    pad_nets: set[str] = field(default_factory=set)  # names on footprint pads, routed or not
    # copper and insulation from top to bottom as (name, thickness mm, er); None where the file is silent
    stackup: list[tuple[str, float | None, float | None]] = field(default_factory=list)

    def net_names(self) -> set[str]:
        """Every real net name: tracked nets and pad nets, without KiCad's one-pad placeholders."""
        return {n for n in [*self.nets.values(), *self.pad_nets] if n and not n.startswith("unconnected-")}