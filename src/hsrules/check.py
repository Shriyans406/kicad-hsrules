"""Check a routed board against an interface template."""
from dataclasses import dataclass

from .generate import find_pairs, skew_limit_mm
from .lengths import NetLength, net_lengths
from .model import BoardModel
from .planes import MIN_GAP, build_planes, far_from_ground, find_gaps, ground_of
from .template import Template


@dataclass
class Finding:
    rule: str
    pair: str
    ok: bool
    what: str
    actual: float
    limit: float
    unit: str
    where: str = ""
    kind: str = ""  # the kind of template rule, used to explain a failure
    note: str = ""  # extra help for a failure, too long for the table

    def _text(self, number) -> str:
        return f"{number:.3f} {self.unit}" if self.unit else f"{number:g}"

    @property
    def measured(self) -> str:
        return f"{self.what} {self._text(self.actual)} {self.where}".strip()

    @property
    def allowed(self) -> str:
        return self._text(self.limit)


def check_board(template: Template, model: BoardModel, er: float = 4.3, match: str = "*",
                ground: str = "*GND*"):
    """Return (findings, ids of template rules that could not be checked)."""
    lengths = net_lengths(model)
    none = NetLength("")
    findings: list[Finding] = []
    skipped: set[str] = set()
    zones, ground_vias = ground_of(model, ground)
    filled = [z for z in zones if z.points]
    planes = build_planes(model, filled) if filled else {}
    numbers = {name: number for number, name in model.nets.items()}
    for pair in find_pairs(template, model.net_names(), match):
        group = (pair.positive, pair.negative, *pair.data)
        if not any(x in lengths for x in group):
            # nothing drawn yet: zero length would match zero length and wrongly pass
            skipped.add(f"{pair.positive} (no tracks yet)")
            continue
        p, n = lengths.get(pair.positive, none), lengths.get(pair.negative, none)
        name = f"{pair.positive} / {pair.negative}"
        nets = {numbers[x] for x in group[:2] if x in numbers}
        lane_nets = nets | {numbers[x] for x in pair.data if x in numbers}
        for rule in template.rules:
            if rule.applies_to != pair.pair_id:
                continue
            where = note = ""
            label = name
            if pair.data and rule.kind in ("reference_plane", "lane_skew", "lane_vias"):
                label = f"byte lane {pair.lane}: {pair.positive}"
            if rule.kind == "reference_plane" and filled:
                gaps = find_gaps(model, lane_nets, planes)
                actual, limit, what, unit = 0.0, MIN_GAP, "longest gap", "mm"
                if gaps:
                    actual, x, y, layer = max(gaps)
                    where = f"at x {x:.1f}, y {y:.1f} on {layer}"
            
            elif rule.kind == "lane_skew" and pair.data:
                strobe = (p.total + n.total) / 2
                off = {x: abs(lengths.get(x, none).total - strobe) for x in pair.data}
                worst = max(off, key=off.get)
                actual, limit, unit = off[worst], rule.value, "mm"
                longer = lengths.get(worst, none).total > strobe
                what = f"worst of {len(pair.data)} data nets is {'longer' if longer else 'shorter'} than DQS by"
                where = f"({worst})"
            elif rule.kind == "lane_vias" and pair.data:
                every = (pair.positive, pair.negative, *pair.data)
                counts = [lengths.get(x, none).vias for x in every]
                # the source wants every net of a lane to have the same number of vias, and not too many
                actual, limit, unit = sum(c != max(counts) for c in counts), 0, ""
                what = f"nets with fewer vias than the others (most: {max(counts)}):"
                if max(counts) > rule.value:
                    actual, what = max(counts), "vias per net"
                    limit = int(rule.value)

            elif rule.kind == "return_via" and (filled or ground_vias):
                bad = far_from_ground(model, nets, ground_vias, rule.value)
                actual, limit, what, unit = len(bad), 0, f"vias lacking a ground via within {rule.value:g} mm:", ""
                if bad:
                    where = f"first at x {bad[0][0]:.1f}, y {bad[0][1]:.1f}"
            elif rule.kind == "skew":
                actual, limit, what, unit = abs(p.total - n.total), skew_limit_mm(rule, er), "skew", "mm"
                if actual > 0:
                    note = f"{pair.positive if p.total < n.total else pair.negative} is the shorter one"
            elif rule.kind == "via_count":
                actual, limit, what, unit = max(p.vias, n.vias), int(rule.value), "vias per net", ""
            elif rule.kind == "length":
                actual, limit, what, unit = max(p.total, n.total), rule.value, "length", "mm"
            else:
                skipped.add(rule.id)
                continue
            ok = actual < limit if rule.kind == "reference_plane" else actual <= limit
            findings.append(Finding(rule.id, label, ok, what, actual, limit, unit, where, rule.kind, note))
    return findings, sorted(skipped)