# Phase 1 guide: the board reader and length report

Goal: a command that opens a KiCad board file and prints how long every net is.

```
> hsrules lengths tests\boards\pair_basic\pair_basic.kicad_pcb
net      length mm  vias  layers
/USB_N      55.700     2  F.Cu 55.700
/USB_P      50.000     0  F.Cu 50.000
```

You will do this in 15 small steps. Do them in order. After each step there is a check, so you know it worked
before moving on. If a check fails, stop and look at the "If it goes wrong" table at the end.

## Words you need

- **Terminal**: a window where you type commands. You use PowerShell.
- **Virtual environment (venv)**: a private box of Python tools for this project. It already exists in `.venv`.
- **Package**: a folder of Python files that Python can import. Ours is called `hsrules`.
- **Model**: plain Python objects (a Segment, a Via) that describe the board. Checkers will only use these.
- **Net**: all the copper that is meant to be one connected wire, for example `/USB_P`.
- **Segment**: one straight piece of trace. **Arc**: one curved piece. **Via**: a hole joining layers.

## Step 1. Open a terminal in the project folder

1. Open PowerShell.
2. Type this and press Enter:

```powershell
cd C:\Users\HP\OneDrive\Desktop\kicad-hsrules
```

3. Switch on the venv:

```powershell
.\.venv\Scripts\Activate.ps1
```

Check: the line now starts with `(.venv)`.

If PowerShell says "running scripts is disabled", run this once, then repeat the activate command. It lets your
own user run local scripts and does not affect other users:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

Keep this terminal open. Every command below goes in it.

## Step 2. Make the folders

```powershell
mkdir src\hsrules
```

Check: `dir src` shows a folder named `hsrules`. (The `tests` folder already exists.)

## Step 3. How you will create files

For each file below: open the project folder in any editor (VS Code is best), create a new file at the exact path
shown, paste the code, and save. If you use Notepad, choose "Save as type: All files" so it does not add `.txt`.
Indentation matters in Python: use 4 spaces, never the Tab key mixed with spaces. Copy the code exactly.

## Step 4. Create `pyproject.toml` (project root)

This file tells Python what our project is called and what it needs.

```toml
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "hsrules"
version = "0.1.0"
description = "KiCad high-speed rule generator and board checker"
requires-python = ">=3.11"
dependencies = ["kiutils==1.4.8", "shapely==2.2.0", "PyYAML==6.0.4", "click==8.5.1"]

[project.optional-dependencies]
dev = ["pytest"]

[project.scripts]
hsrules = "hsrules.cli:main"

[tool.setuptools.packages.find]
where = ["src"]

[tool.pytest.ini_options]
testpaths = ["tests"]
```

The `[project.scripts]` lines are what create the `hsrules` command.

## Step 5. Create `src\hsrules\__init__.py`

One line. This empty-looking file is what makes the folder a Python package.

```python
"""hsrules: KiCad high-speed rule generator and board checker."""
```

## Step 6. Create `src\hsrules\model.py`

This holds the plain objects. The `length` of a segment is the straight-line distance between its two ends. The
`length` of an arc needs a little geometry: a KiCad arc is stored as three points (start, a point in the middle,
end). Three points define exactly one circle. We find the circle's centre and radius, work out how far round the
circle the arc goes, and multiply: length = radius x angle.

```python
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
class BoardModel:
    nets: dict[int, str] = field(default_factory=dict)
    segments: list[Segment] = field(default_factory=list)
    arcs: list[Arc] = field(default_factory=list)
    vias: list[Via] = field(default_factory=list)
```

## Step 7. Create `src\hsrules\reader.py`

This is the only file that knows about KiCad's file format. It uses the `kiutils` library to read the file and
copies what we need into our own model.

```python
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
```

## Step 8. Create `src\hsrules\lengths.py`

This adds up the length of every net, per layer and in total, and counts its vias. Net number 0 means "no net",
so we skip it.

```python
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
```

## Step 9. Create `src\hsrules\cli.py`

This is the command you type. It uses `click`, which turns a Python function into a command.

```python
"""Command line entry point: hsrules lengths BOARD.kicad_pcb"""
import click

from .lengths import net_lengths
from .reader import load_board


@click.group()
def main():
    """hsrules: KiCad high-speed rule generator and board checker."""


@main.command()
@click.argument("pcb", type=click.Path(exists=True, dir_okay=False))
def lengths(pcb):
    """Print the routed length and via count of every net."""
    model = load_board(pcb)
    rows = sorted(net_lengths(model).values(), key=lambda n: n.name)
    if not rows:
        click.echo("No routed nets found.")
        return
    width = max(len(r.name) for r in rows)
    click.echo(f"{'net'.ljust(width)}  {'length mm':>10}  {'vias':>4}  layers")
    for r in rows:
        layers = ", ".join(f"{k} {v:.3f}" for k, v in sorted(r.per_layer.items()))
        click.echo(f"{r.name.ljust(width)}  {r.total:>10.3f}  {r.vias:>4}  {layers}")
```

## Step 10. Install the project into the venv and try it

```powershell
pip install -e ".[dev]"
```

The `-e` means "editable": when you change a file, the command picks it up with no reinstall.

```powershell
hsrules --help
```

Check: you see "Usage: hsrules [OPTIONS] COMMAND [ARGS]..." and `lengths` in the list of commands.

```powershell
hsrules lengths tests\boards\pair_basic\pair_basic.kicad_pcb
```

Check: you see the table from the top of this guide, with 55.700 and 50.000. If the numbers match, the reader
works. That is the main milestone of this phase.

## Step 11. Make an arc test board

Curved traces are where length bugs hide, so we test one. The board has: a 10 mm straight piece, a half circle
of radius 5 mm (length 5 x pi = 15.708 mm), and another 10 mm straight piece. Expected total: 35.708 mm.

1. Copy the folder and rename its three files:

```powershell
Copy-Item -Recurse tests\boards\pair_basic tests\boards\arc_basic
Rename-Item tests\boards\arc_basic\pair_basic.kicad_pcb arc_basic.kicad_pcb
Rename-Item tests\boards\arc_basic\pair_basic.kicad_pro arc_basic.kicad_pro
Rename-Item tests\boards\arc_basic\pair_basic.kicad_dru arc_basic.kicad_dru
```

2. Open `tests\boards\arc_basic\arc_basic.kicad_pcb` in your editor. Find the line `(net 0 "")`. Delete that
   line and **everything after it** to the end of the file, then paste this in its place:

```
	(net 0 "")
	(net 1 "/ARC")
	(gr_rect
		(start 0 0)
		(end 80 30)
		(stroke
			(width 0.1)
			(type default)
		)
		(fill none)
		(layer "Edge.Cuts")
	)
	(segment
		(start 10 20)
		(end 20 20)
		(width 0.2)
		(layer "F.Cu")
		(net 1)
	)
	(arc
		(start 20 20)
		(mid 25 15)
		(end 30 20)
		(width 0.2)
		(layer "F.Cu")
		(net 1)
	)
	(segment
		(start 30 20)
		(end 40 20)
		(width 0.2)
		(layer "F.Cu")
		(net 1)
	)
)
```

3. Open `arc_basic.kicad_pro` and change the text `pair_basic.kicad_pro` to `arc_basic.kicad_pro`.
4. Replace the entire contents of `arc_basic.kicad_dru` with this (it is only used in Step 13):

```
(version 1)

(rule "arc length probe"
	(constraint length (max 1mm)))
```

5. Run:

```powershell
hsrules lengths tests\boards\arc_basic\arc_basic.kicad_pcb
```

Check: `/ARC` shows `35.708`.

## Step 12. Write the automatic tests

A test is a small program that checks your program gives the right answer, so you find out immediately if a later
change breaks it. Create `tests\test_lengths.py`:

```python
from pathlib import Path

import pytest

from hsrules.lengths import net_lengths
from hsrules.reader import load_board

BOARDS = Path(__file__).parent / "boards"


def test_pair_basic_lengths():
    lengths = net_lengths(load_board(str(BOARDS / "pair_basic" / "pair_basic.kicad_pcb")))
    assert lengths["/USB_P"].total == pytest.approx(50.0, abs=0.01)
    assert lengths["/USB_N"].total == pytest.approx(55.7, abs=0.01)
    assert lengths["/USB_N"].vias == 2
    assert lengths["/USB_P"].vias == 0


def test_arc_length_matches_kicad():
    lengths = net_lengths(load_board(str(BOARDS / "arc_basic" / "arc_basic.kicad_pcb")))
    assert lengths["/ARC"].total == pytest.approx(35.708, abs=0.001)
```

Run them:

```powershell
pytest
```

Check: the last line says `2 passed`.

## Step 13. Ask KiCad itself for the arc length

This proves our number is KiCad's number, not just a number we agree with ourselves on. The probe rule says
"no net may be longer than 1 mm", so KiCad complains and prints the real length.

```powershell
& 'C:\Program Files\KiCad\10.0\bin\kicad-cli.exe' pcb drc --severity-all -o arc_check.rpt tests\boards\arc_basic\arc_basic.kicad_pcb
Select-String -Path arc_check.rpt -Pattern 'length_out_of_range'
```

Check: the line contains `actual 35.7080 mm`. Then delete the temporary report:

```powershell
Remove-Item arc_check.rpt
```

## Step 14. Ignore the generated files

Python creates folders you do not want in git. Open `.gitignore` (it already ignores `.venv/`, `__pycache__/` and
`*.egg-info/`). Check that those lines are there. Then run:

```powershell
git status --short
```

Check: you see only `pyproject.toml`, `src/`, `tests/test_lengths.py`, `tests/boards/arc_basic/` and the `docs`
files. No `.venv`, no `__pycache__`, no `.rpt` file.

## Step 15. Commit and push

Two commits. Use plain messages in your own style, with nothing else added to them:

```powershell
git add pyproject.toml src
git commit -m "phase 1- board reader and per net length report"
```

```powershell
git add tests docs
git commit -m "phase 1- arc test board, length tests and the phase 1 guide"
```

```powershell
git push origin main
```

Check: `git log --oneline` shows your two new commits at the top, and they appear on
https://github.com/Shriyans406/kicad-hsrules.

## Phase 1 is done when

- [ ] `hsrules lengths` prints 55.700 and 50.000 for `pair_basic`.
- [ ] It prints 35.708 for `arc_basic`.
- [ ] `pytest` says `2 passed`.
- [ ] KiCad's own DRC says 35.7080 for the arc board (Step 13).
- [ ] Both commits are pushed.

## Known limits (on purpose, for later)

- Only copper trace length is counted. KiCad can also add via height (when a board stackup is set) and pad-to-die
  length from footprints. On real boards our number can differ from KiCad's by a small amount for this reason.
  In Phase 5 we will compare against KiCad on a real board and decide how to handle it.
- Only segments, arcs and vias are read. Zones, pads and the stackup arrive in later phases.
- Net names include the sheet prefix as KiCad stores it, for example `/USB_P`.

## If it goes wrong

| What you see | What it means | What to do |
|---|---|---|
| `hsrules : The term 'hsrules' is not recognized` | venv is off, or install not done | Redo Step 1 (look for `(.venv)`), then Step 10 |
| `ModuleNotFoundError: No module named 'kiutils'` | wrong Python is running | Redo Step 1, then `pip install -r requirements.txt` |
| `IndentationError` or `unexpected indent` | spaces got mixed up while pasting | Re-paste the file, keep 4 spaces, no Tabs |
| `No routed nets found.` | the file has no segments, or the paste in Step 11 cut off | Check the `(segment` blocks are inside the final `)` |
| Arc number is far off | typo in the arc maths or in the pasted points | Compare `model.py` with Step 6 letter by letter |
| `pytest` says `0 tests ran` | test file in the wrong folder or name | It must be `tests\test_lengths.py` |
| `ParseError` or other error on the board file | the pasted board text has a missing bracket | Every `(` needs a matching `)`. Re-paste Step 11 |
| `git push` is rejected | GitHub has a commit you do not have | Tell me the message and I will help |
