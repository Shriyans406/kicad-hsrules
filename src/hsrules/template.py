"""Load and validate interface templates written in YAML."""
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

KIND_UNITS = {
    "impedance": {"ohm"},
    "skew": {"ps", "mm"},
    "via_count": {"count"},
    "length": {"mm"},
    "reference_plane": {"bool"},
    "return_via": {"mm"},
    "lane_skew": {"mm"},
    "lane_vias": {"count"},
}
MODES = {"single_ended", "differential"}
CONFIDENCE = {"primary", "secondary", "project_policy"}
SOURCE_KINDS = {"primary", "secondary"}


class TemplateError(Exception):
    """Raised with a list of everything that is wrong with a template."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("; ".join(problems))


@dataclass
class Source:
    id: str
    title: str
    kind: str
    url: str = ""


@dataclass
class Pair:
    id: str
    description: str
    suffixes: list[tuple[str, str]]
    names: list[str] = field(default_factory=list)  # which nets are this interface, e.g. "*eth*"
    byte_lanes: bool = False  # the pair is a DQS strobe that has its own DQ and DM nets


@dataclass
class Rule:
    id: str
    kind: str
    applies_to: str
    value: float | bool
    unit: str
    sources: list[str]
    confidence: str
    verified: bool
    tolerance_percent: float | None = None
    note: str = ""
    mode: str = ""


@dataclass
class Template:
    schema_version: int
    interface: str
    title: str
    sources: dict[str, Source] = field(default_factory=dict)
    pairs: list[Pair] = field(default_factory=list)
    rules: list[Rule] = field(default_factory=list)


BUILTIN = Path(__file__).parent / "templates"


def builtin_names() -> list[str]:
    return sorted(p.stem for p in BUILTIN.glob("*.yaml"))


def find_template(spec: str) -> Path:
    """A template file, given its path or the name of a built-in interface such as 'usb2'."""
    for candidate in (Path(spec), BUILTIN / f"{spec}.yaml"):
        if candidate.is_file():
            return candidate
    raise TemplateError([f"no interface or file called '{spec}'. Built in: {', '.join(builtin_names())}"])


def _is_number(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def load_template(path) -> Template:
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise TemplateError([f"not valid YAML: {e}"])
    if not isinstance(data, dict):
        raise TemplateError(["the file must contain a YAML mapping at the top level"])

    problems: list[str] = []

    if data.get("schema_version") != 1:
        problems.append("schema_version must be 1")
    interface = data.get("interface")
    if not isinstance(interface, str) or not re.fullmatch(r"[a-z0-9_]+", interface):
        problems.append("interface must be lowercase letters, digits or underscore, e.g. usb2")
        interface = str(interface)
    title = data.get("title")
    if not isinstance(title, str) or not title.strip():
        problems.append("title is required")
        title = ""

    sources: dict[str, Source] = {}
    raw_sources = data.get("sources")
    if not isinstance(raw_sources, dict) or not raw_sources:
        problems.append("sources must list at least one source")
    else:
        for sid, s in raw_sources.items():
            if not isinstance(s, dict):
                problems.append(f"source {sid}: must be a mapping with title and kind")
                continue
            if not s.get("title"):
                problems.append(f"source {sid}: title is required")
            if s.get("kind") not in SOURCE_KINDS:
                problems.append(f"source {sid}: kind must be one of {sorted(SOURCE_KINDS)}")
            sources[sid] = Source(sid, str(s.get("title", "")), str(s.get("kind", "")), str(s.get("url", "")))

    pairs: list[Pair] = []
    pair_ids: set[str] = set()
    for i, p in enumerate(data.get("pairs") or []):
        label = f"pairs[{i}]"
        if not isinstance(p, dict) or not p.get("id"):
            problems.append(f"{label}: needs an id")
            continue
        if p["id"] in pair_ids:
            problems.append(f"{label}: duplicate pair id {p['id']}")
        pair_ids.add(p["id"])
        suffixes = p.get("suffixes")
        if p.get("byte_lanes") is True:  # found by the DQS/DQ/DM net names, so no suffixes
            pairs.append(Pair(p["id"], str(p.get("description", "")), [], byte_lanes=True))
            continue
        ok = isinstance(suffixes, list) and suffixes and all(
            isinstance(x, list) and len(x) == 2 and all(isinstance(y, str) and y for y in x)
            for x in suffixes)
        if not ok:
            problems.append(f"{label} ({p['id']}): suffixes must be a list of [positive, negative] text pairs")
            continue
        names = p.get("names") or []
        if not (isinstance(names, list) and all(isinstance(x, str) and x for x in names)):
            problems.append(f"{label} ({p['id']}): names must be a list of text patterns")
            continue
        pairs.append(Pair(p["id"], str(p.get("description", "")), [tuple(x) for x in suffixes], names))
    if not pair_ids:
        problems.append("pairs must list at least one pair")

    rules: list[Rule] = []
    rule_ids: set[str] = set()
    raw_rules = data.get("rules")
    if not isinstance(raw_rules, list) or not raw_rules:
        problems.append("rules must list at least one rule")
        raw_rules = []
    for i, r in enumerate(raw_rules):
        rid = r.get("id") if isinstance(r, dict) else None
        label = f"rules[{i}]" + (f" ({rid})" if rid else "")
        if not isinstance(r, dict) or not rid:
            problems.append(f"{label}: needs an id")
            continue
        if rid in rule_ids:
            problems.append(f"{label}: duplicate rule id")
        rule_ids.add(rid)
        kind, unit, value = r.get("kind"), r.get("unit"), r.get("value")
        if kind not in KIND_UNITS:
            problems.append(f"{label}: kind must be one of {sorted(KIND_UNITS)}")
        elif unit not in KIND_UNITS[kind]:
            problems.append(f"{label}: unit for {kind} must be one of {sorted(KIND_UNITS[kind])}")
        if kind == "reference_plane":
            if value is not True:
                problems.append(f"{label}: value must be true")
        elif not _is_number(value) or value <= 0:
            problems.append(f"{label}: value must be a number greater than 0")
        mode = r.get("mode")
        if kind == "impedance":
            if mode not in MODES:
                problems.append(f"{label}: mode must be one of {sorted(MODES)}")
        elif mode is not None:
            problems.append(f"{label}: mode only applies to impedance")
        tol = r.get("tolerance_percent")

        if tol is not None:
            if kind != "impedance":
                problems.append(f"{label}: tolerance_percent only applies to impedance")
            elif not _is_number(tol) or not 0 < tol <= 50:
                problems.append(f"{label}: tolerance_percent must be between 0 and 50")
        if r.get("applies_to") not in pair_ids:
            problems.append(f"{label}: applies_to must be one of the pair ids {sorted(pair_ids)}")
        if r.get("confidence") not in CONFIDENCE:
            problems.append(f"{label}: confidence must be one of {sorted(CONFIDENCE)}")
        if not isinstance(r.get("verified"), bool):
            problems.append(f"{label}: verified must be true or false")
        src = r.get("sources")
        if not isinstance(src, list) or not src:
            problems.append(f"{label}: sources is required (list at least one source id)")
            src = []
        for s in src:
            if s not in sources:
                problems.append(f"{label}: unknown source '{s}'")
        rules.append(Rule(
            id=rid, kind=str(kind), applies_to=str(r.get("applies_to")), value=value,
            unit=str(unit), sources=list(src), confidence=str(r.get("confidence")),
            verified=bool(r.get("verified")), tolerance_percent=tol, note=str(r.get("note", "")),
            mode=str(mode or "")))

    if problems:
        raise TemplateError(problems)
    return Template(1, interface, title, sources, pairs, rules)