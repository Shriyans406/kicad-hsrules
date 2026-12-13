# Roadmap

Revised after Phase 0 (see `phase0-findings.md`). Existing tools already cover much of the checking side, so the
generator and a sourced template library come first. The checker stays small and readable.

| Phase | Goal | Done when |
|---|---|---|
| 0 | Prior art, KiCad 10 rule support, test boards | Done |
| 1 | Board reader and per-net length report | `hsrules lengths` matches KiCad's own DRC lengths on the test boards, arcs included |
| 2 | Template format (YAML) and the first template, USB 2 | Template loads and validates. Every number has a source field |
| 3 | Rule generator | `hsrules generate` writes a `.kicad_dru` that KiCad loads, and DRC flags a deliberately bad board |
| 4 | Impedance helper | Approximate width for a target impedance, labelled approximate, checked against one reference calculator |
| 5 | Length, skew and via-count checker | Results agree with KiCad DRC where the two overlap |
| 6 | Reference plane gap checker | `plane_gap` test board flagged, a clean board gives no false positives |
| 7 | Layer-change return via checker | Same pass and fail test style |
| 8 | Report, CLI polish, CI output | HTML and JSON report, exit codes, runs in a GitHub Action |
| 9 | More interfaces | Ethernet, USB 3, PCIe, then DDR last |

Fixed decisions: KiCad 10 target, Python 3.11+, parser behind a plain model so checkers never touch the file
format, every template value cited, impedance results labelled approximate.
