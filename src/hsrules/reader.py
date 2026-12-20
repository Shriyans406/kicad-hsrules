"""Read a .kicad_pcb file into a BoardModel.

A board file is nested lists in brackets, like (segment (start 1 2) (end 3 4) ...).
We read only what we need: nets, tracks, vias, zones and copper layers.
"""
import gc
import re
from pathlib import Path

from .model import Arc, BoardModel, Segment, Via, Zone

_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|[()]|[^\s()"]+')


def _parse(text: str) -> list:
    """Turn the bracket text into nested Python lists."""
    stack: list[list] = [[]]
    for token in _TOKEN.findall(text):
        if token == "(":
            stack.append([])
        elif token == ")":
            if len(stack) == 1:
                raise ValueError("unbalanced brackets")
            done = stack.pop()
            stack[-1].append(done)
        elif token[0] == '"':
            text_inside = token[1:-1]
            stack[-1].append(re.sub(r"\\(.)", r"\1", text_inside) if "\\" in text_inside else text_inside)
        else:
            stack[-1].append(token)
    root = stack[0][0] if len(stack) == 1 and stack[0] else None
    if not isinstance(root, list) or root[:1] != ["kicad_pcb"]:
        raise ValueError("this is not a complete KiCad board file")
    return root


def _all(node: list, name: str) -> list:
    return [x for x in node if isinstance(x, list) and x and x[0] == name]


def _values(node: list, name: str) -> list:
    """The values after a name, so (start 1 2) gives ['1', '2']."""
    found = _all(node, name)
    return found[0][1:] if found else []


def _point(node: list, name: str) -> tuple[float, float]:
    x, y = _values(node, name)[:2]
    return float(x), float(y)


def _copper_order(name: str) -> int:
    """Sort key that puts copper layers in the order they sit in the board."""
    if name == "F.Cu":
        return 0
    if name == "B.Cu":
        return 1000
    return int(name[2:-3])  # In1.Cu, In2.Cu, ...


def _stackup(root: list) -> list[tuple[str, float | None, float | None]]:
    """The layer heights from Board Setup, if the file has them."""
    found = []
    for setup in _all(root, "setup"):
        for stack in _all(setup, "stackup"):
            for layer in _all(stack, "layer"):
                name = layer[1]
                if not (name.endswith(".Cu") or name.startswith("dielectric")):
                    continue
                # one insulating layer can be several sheets, each with its own thickness and er
                sheets = [float(x[1]) for x in _all(layer, "thickness")]
                ers = [float(x[1]) for x in _all(layer, "epsilon_r")]
                thickness = sum(sheets) if sheets else None
                er = None
                if ers:
                    weights = sheets if len(sheets) == len(ers) else [1.0] * len(ers)
                    er = sum(w * e for w, e in zip(weights, ers)) / sum(weights)
                found.append((name, thickness, er))
    return found


def load_board(path: str) -> BoardModel:
    text = Path(path).read_text(encoding="utf-8")
    # a big board makes millions of small lists, and Python's cleaner keeps rescanning them for nothing
    was_on = gc.isenabled()
    gc.disable()
    try:
        root = _parse(text)
    finally:
        if was_on:
            gc.enable()
    model = BoardModel()
    # Older files have a net table and refer to nets by number. KiCad 10 writes the name everywhere.
    for entry in _all(root, "net"):
        model.nets[int(entry[1])] = entry[2]
    numbered = bool(model.nets)
    numbers: dict[str, int] = {}

    def number_of(item: list) -> int:
        value = (_values(item, "net") or ["0" if numbered else ""])[0]
        if numbered:
            return int(value)
        if value not in numbers:
            numbers[value] = len(numbers) + 1
            model.nets[numbers[value]] = value
        return numbers[value]

    for item in _all(root, "segment"):
        model.segments.append(Segment(
            net=number_of(item), layer=_values(item, "layer")[0], width=float(_values(item, "width")[0]),
            start=_point(item, "start"), end=_point(item, "end")))
    for item in _all(root, "arc"):
        model.arcs.append(Arc(
            net=number_of(item), layer=_values(item, "layer")[0], width=float(_values(item, "width")[0]),
            start=_point(item, "start"), mid=_point(item, "mid"), end=_point(item, "end")))
    for item in _all(root, "via"):
        model.vias.append(Via(
            net=number_of(item), at=_point(item, "at"), size=float(_values(item, "size")[0]),
            drill=float((_values(item, "drill") or [0])[0]), layers=tuple(_values(item, "layers"))))
    for zone in _all(root, "zone"):
        name = model.nets.get(number_of(zone), "")
        fills = _all(zone, "filled_polygon")
        for fill in fills:
            points = [(float(p[1]), float(p[2])) for p in _all(_all(fill, "pts")[0], "xy")]
            model.zones.append(Zone(name, _values(fill, "layer")[0], points))
        if not fills:
            layers = _values(zone, "layers") or _values(zone, "layer")
            model.zones.extend(Zone(name, layer, []) for layer in layers)
    for footprint in _all(root, "footprint"):
        for pad in _all(footprint, "pad"):
            net = _values(pad, "net")
            if net:  # (net "name"), or (net 5 "name") in older files
                model.pad_nets.add(net[-1])
    model.stackup = _stackup(root)
    layer_table = _all(root, "layers")
    names = [x[1] for x in layer_table[0][1:]] if layer_table else []
    model.copper = sorted((n for n in names if n.endswith(".Cu")), key=_copper_order)
    return model