"""Turn a template plus the nets of a board into KiCad custom rules (.kicad_dru)."""
import fnmatch
import math
from dataclasses import dataclass

from .impedance import width_for_impedance
from .template import Rule, Template

MM_PER_PS_IN_VACUUM = 0.299792458


def delay_ps_per_mm(er: float) -> float:
    """Signal delay per millimetre in a material with relative permittivity er."""
    return math.sqrt(er) / MM_PER_PS_IN_VACUUM


@dataclass(frozen=True)
class Stackup:
    """The few numbers about the board that the impedance formulas need."""
    structure: str          # "microstrip" (outer layer) or "stripline" (inner layer)
    h: float                # mm: distance to the plane (microstrip) or plane to plane (stripline)
    t: float = 0.035        # mm: copper thickness
    gap: float | None = None  # mm: gap between the two traces of a pair


@dataclass(frozen=True)
class PairNets:
    pair_id: str
    positive: str
    negative: str


def find_pairs(template: Template, net_names, match: str = "*") -> list[PairNets]:
    """Find the pairs of nets on the board that the template describes."""
    names = {n for n in net_names if n}
    found: list[PairNets] = []
    seen: set[tuple[str, str]] = set()
    for pair in template.pairs:
        # your own --match wins; without one, the template says which net names belong to it
        patterns = [match] if match != "*" or not pair.names else pair.names
        for pos_suffix, neg_suffix in pair.suffixes:
            for name in sorted(names):
                if not name.endswith(pos_suffix):
                    continue
                partner = name[: -len(pos_suffix)] + neg_suffix
                if partner not in names or (name, partner) in seen:
                    continue
                if not any(fnmatch.fnmatchcase(name.lower(), x.lower()) for x in patterns):
                    continue
                seen.add((name, partner))
                found.append(PairNets(pair.id, name, partner))
    return found


def _condition(pair: PairNets) -> str:
    for name in (pair.positive, pair.negative):
        if "'" in name or '"' in name:
            raise ValueError(f"net name {name!r} contains a quote, which is not supported")
    return f"A.NetName == '{pair.positive}' || A.NetName == '{pair.negative}'"


def _round_down(x: float, places: int = 3) -> float:
    factor = 10 ** places
    return math.floor(x * factor + 1e-9) / factor


def skew_limit_mm(rule: Rule, er: float) -> float:
    """The skew limit in mm, rounded down so it is never looser than the source."""
    mm = rule.value if rule.unit == "mm" else rule.value / delay_ps_per_mm(er)
    return _round_down(mm)


def _constraint(rule: Rule, er: float) -> str | None:
    """The KiCad constraint text for a rule, or None if KiCad cannot enforce it."""
    if rule.kind == "skew":
        return f"(constraint skew (max {skew_limit_mm(rule, er):.3f}mm))"
    if rule.kind == "via_count":
        return f"(constraint via_count (max {int(rule.value)}))"
    if rule.kind == "length":
        return f"(constraint length (max {_round_down(rule.value):.3f}mm))"
    return None


def _up(x: float) -> float:
    return math.ceil(x * 1000 - 1e-9) / 1000


def _impedance_lines(rule: Rule, template: Template, er: float, stackup: Stackup | None,
                     condition: str, pair: PairNets) -> list[str]:
    """Rule text (or comments) for one impedance rule of the template."""
    tag = f"{rule.id}: "
    if stackup is None:
        return [f"# {tag}no stack-up given (use --structure and --h), so no width rule was written"]
    has_diff = any(r.kind == "impedance" and r.mode == "differential" and r.applies_to == rule.applies_to
                   for r in template.rules)
    if rule.mode == "single_ended" and has_diff:
        return [f"# {tag}information only, the differential rule sets the width"]
    if rule.mode == "differential" and stackup.gap is None:
        raise ValueError("a gap is required to turn a differential impedance into a width")
    gap = stackup.gap if rule.mode == "differential" else None
    args = (stackup.structure, rule.mode)
    kw = dict(h=stackup.h, er=er, t=stackup.t, s=gap)
    nominal = width_for_impedance(*args, rule.value, **kw)
    layer = "outer" if stackup.structure == "microstrip" else "inner"
    parts = [f"(opt {nominal:.3f}mm)"]
    if rule.tolerance_percent:
        tol = rule.tolerance_percent / 100
        narrow = width_for_impedance(*args, rule.value * (1 + tol), **kw)
        wide = width_for_impedance(*args, rule.value * (1 - tol), **kw)
        parts = [f"(min {_up(narrow):.3f}mm)", f"(opt {nominal:.3f}mm)", f"(max {_round_down(wide):.3f}mm)"]
    constraints = [f"(constraint track_width {' '.join(parts)})"]
    if gap is not None:
        constraints.append(f"(constraint diff_pair_gap (opt {gap:.3f}mm))")
    lines = [
        f"# {tag}approximate width {nominal:.3f} mm for {rule.value:g} ohm ({rule.mode.replace('_', ' ')}), "
        f"{stackup.structure}, h {stackup.h:g} mm, er {er:g}. Confirm with your board house's calculator.",
        f'(rule "{template.interface} {rule.id} {pair.positive}"',
        f'\t(layer {layer})',
        f'\t(condition "{condition}")',
    ]
    lines += [f"\t{c}" for c in constraints]
    lines[-1] += ")"
    return lines


def build_dru(template: Template, pairs: list[PairNets], er: float = 4.3,
              stackup: Stackup | None = None) -> str:
    unverified = sum(1 for r in template.rules if not r.verified)
    lines = [
        "(version 1)",
        "",
        f"# Generated by hsrules from template '{template.interface}' ({template.title}).",
        "# Do not edit by hand. Change the template or the options and run hsrules rules again.",
        f"# Template rules not yet verified against a primary source: {unverified} of {len(template.rules)}.",
        f"# Assumed relative permittivity {er:g}, so {delay_ps_per_mm(er):.3f} ps per mm (used to turn ps into mm).",
    ]
    for pair in pairs:
        lines += ["", f"# Pair {pair.positive} / {pair.negative}"]
        condition = _condition(pair)
        for rule in template.rules:
            if rule.applies_to != pair.pair_id:
                continue
            status = "verified" if rule.verified else "UNVERIFIED"
            lines.append(f"# {rule.id}: {rule.confidence}, {status}, sources: {', '.join(rule.sources)}")
            if rule.kind == "impedance":
                lines += _impedance_lines(rule, template, er, stackup, condition, pair)
                continue
            constraint = _constraint(rule, er)
            if constraint is None:
                lines.append(f"# {rule.id}: no KiCad rule for this kind ({rule.kind}), checked by hsrules check later")
                continue
            lines.append(f'(rule "{template.interface} {rule.id} {pair.positive}"')
            lines.append(f'\t(condition "{condition}")')
            lines.append(f"\t{constraint})")
    return "\n".join(lines) + "\n"