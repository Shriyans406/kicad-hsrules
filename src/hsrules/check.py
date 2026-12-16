"""Check a routed board against an interface template."""
from dataclasses import dataclass

from .generate import find_pairs, skew_limit_mm
from .lengths import NetLength, net_lengths
from .model import BoardModel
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


def check_board(template: Template, model: BoardModel, er: float = 4.3, match: str = "*"):
    """Return (findings, ids of template rules this version does not check)."""
    lengths = net_lengths(model)
    none = NetLength("")
    findings: list[Finding] = []
    skipped: set[str] = set()
    for pair in find_pairs(template, model.nets.values(), match):
        p, n = lengths.get(pair.positive, none), lengths.get(pair.negative, none)
        name = f"{pair.positive} / {pair.negative}"
        for rule in template.rules:
            if rule.applies_to != pair.pair_id:
                continue
            if rule.kind == "skew":
                actual, limit, what, unit = abs(p.total - n.total), skew_limit_mm(rule, er), "skew", "mm"
            elif rule.kind == "via_count":
                actual, limit, what, unit = max(p.vias, n.vias), int(rule.value), "vias per net", ""
            elif rule.kind == "length":
                actual, limit, what, unit = max(p.total, n.total), rule.value, "length", "mm"
            else:
                skipped.add(rule.id)
                continue
            findings.append(Finding(rule.id, name, actual <= limit, what, actual, limit, unit))
    return findings, sorted(skipped)