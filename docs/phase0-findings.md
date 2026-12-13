# Phase 0 findings

Date: 2026-12-13. Target: KiCad 10.0.8 (board format version 20260206), Windows.

## 1. Prior art (GitHub search)

Searched GitHub repository search for: "kicad high speed rules", "kicad_dru", "kicad custom design rules
generator", "kicad reference plane", "kicad length matching", "kicad impedance calculator", "kicad signal
integrity", "kicad pcb checker python", "kicad skew diff pair", "kicad return path". Not exhaustive: it only
covers repository names and descriptions, not code search or the KiCad forum.

| Project | What it does | Licence | Overlap with this project |
|---|---|---|---|
| riehlies/kisi | Whole-board signal and power integrity in Rust/WASM: impedance, interface profiles (PCIe, USB, DDR, Ethernet...), skew, vias, return paths, field views | GPL-3.0 | Checker side, heavily. Much larger in scope |
| impedora/board-check | GitHub Action: impedance, length and lane skew, via stubs, reference plane gaps, return vias, crosstalk. Runs an npm package | MIT (action); engine licence not checked | Checker side and CI output |
| firedanceio/kicad-zcheck | Python CLI: width for a target impedance per layer, share of routed copper in tolerance, return-path distance at layer changes | Apache-2.0 | Impedance helper and layer-change check. Reads planes from zone fill |
| Kevin-Davees/Kicad_GND_return_path_identifier | Tkinter tool: ground return path strength score for a selected component | not checked | Partial, component-centred |
| mithro/kicad-length-matching-checks, esden/KiBus, AleksaBjelogrlic/kicad_delay_tuner | Length matching scripts | not checked | Old or narrow |
| labtroll/KiCad-DesignRules, Cimos/kicad-druid | `.kicad_dru` files for fab capabilities (JLCPCB, PCBWay) | not checked | Same file type, different purpose (manufacturing limits, not interfaces) |

What I did not find: a tool that takes an interface (USB, Ethernet, PCIe, DDR) plus the board's stackup and net
names and writes a `.kicad_dru` file, with a cited source for each number. Not verified for kisi, which had one
code-search hit for "kicad_dru" that I did not open.

Implication: the checking half (plane gaps, return vias, skew, impedance) already has several tools. The
generator and an open, sourced template library look like the open space.

## 2. What KiCad 10 already does

From the KiCad 10 manual (custom design rules section) and a test run on KiCad 10.0.8:

- Constraints that exist: `length`, `skew` (with `within_diff_pairs`), `via_count`, `track_width`, `diff_pair_gap`,
  `diff_pair_uncoupled`, `via_diameter`, `hole_size`, and the clearance family.
- Net matching in conditions: `A.NetClass`, `A.hasNetclass('x')`, `A.inDiffPair('/NAME')` (matches `/NAME_P` and
  `/NAME_N`, wildcards allowed), `A.isCoupledDiffPair()`, `A.NetName`.
- Rule file: first line `(version 1)`, then `(rule "name" (condition "...") (constraint ...))`. Rules are checked
  in reverse file order and the first match wins, so specific rules go later in the file.
- The manual says the file is managed by KiCad and should not be hand-edited from outside. A generator writes it
  anyway; the generated file should carry a header comment saying so.
- The manual has no mention of reference planes or return paths in rules.
- Observation, not yet investigated: the DRC report on KiCad 10 lists "Tuning profile track geometries" among its
  ignored checks, so KiCad 10 may have delay-based tuning profiles that overlap with length rules.

## 3. Hand-written rules confirmed in KiCad 10.0.8

`tests/boards/pair_basic/` has a two-net pair with deliberate flaws and a hand-written `.kicad_dru`. Running
`kicad-cli pcb drc` fired every rule:

| Rule | Flaw in the board | DRC result |
|---|---|---|
| `skew (max 0.15mm) (within_diff_pairs)` | pair lengths 50.0 and 55.7 mm | `skew_out_of_range`, actual -5.7 mm, reported on the shorter net |
| `via_count (max 1)` | two vias on one net | `too_many_vias`, actual 2, reported at the second via |
| `track_width (min 0.25mm)` | 0.2 mm tracks | `track_width`, once per segment |
| `diff_pair_gap (min 0.2mm)` | 0.1 mm edge gap | `diff_pair_gap_out_of_range` |
| `length (max 52mm)` | 55.7 mm net | `length_out_of_range` |

KiCad's length for the long net (55.7 mm) equals the sum of the segment lengths (30 + 3.7 + 22), which is the
number the board reader has to reproduce in Phase 1.

## 4. What KiCad does not check: the reference plane gap

`tests/boards/plane_gap/` has one signal trace on F.Cu crossing a 4 mm gap between two ground zones on B.Cu.
DRC (with and without `--refill-zones`) reports only a dangling track and isolated copper, because the test
board has no connections. Nothing mentions the gap crossing. This is the gap the plane checker would fill.

## 5. Board file notes

- `kicad-cli pcb drc --refill-zones --save-board` refills zones and writes the fills back into the file, so a
  checker pipeline can guarantee fresh fills. Zone fills are stored as `filled_polygon` inside each `zone`.
- Refilled copper comes back with rounded corners, so plane tests should use the saved polygons, not the
  zone outline.
- `kiutils` 1.4.8 parses both a version 20240108 board and a board saved by KiCad 10 (version 20260206) for these
  two tiny test boards. Real boards with stackups, footprints and arcs are not tested yet.
- Python 3.13 and 3.14 are installed; the project venv uses 3.13 with kiutils, shapely, pyyaml and click.

## 6. Scope recommendation

1. Lead with the interface template library and the `.kicad_dru` generator.
2. Keep the checker small and readable: length and skew report, via count, plane gap check, JSON output.
3. Do not try to match kisi or impedora on impedance solving. Keep impedance as an approximate helper.

## 7. Open questions

- Read the kisi and impedora sources enough to confirm neither generates `.kicad_dru` files.
- Check whether KiCad 10 tuning profiles change how the length and skew rules should be generated.
- Test kiutils on a real, large KiCad 10 board.
