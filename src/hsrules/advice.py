"""What a failed check means and what to do about it, in plain words."""

# rule kind -> (what it means, what to do)
ADVICE = {
    "skew": ("The two wires of the pair are not the same length, so the signal halves arrive apart.",
             "Make the shorter wire longer with a small zig-zag: in KiCad, Route > Tune Skew of a Differential Pair."),
    "length": ("The wire is longer than this kind of signal allows.",
               "Move the two parts closer together, or take a more direct path."),
    "via_count": ("The wire jumps between layers too many times, and each jump disturbs the signal.",
                  "Draw it again so it stays on one layer for longer."),
    "reference_plane": ("Part of the wire has no ground copper next to it, so the signal has no clean way back.",
                        "Close the gap in the ground zone there or move the wire, then press B to refill zones."),
    "return_via": ("The wire changes layer with no ground via nearby for the return current to follow.",
                   "Add a ground via right next to the signal via."),
    "lane_skew": ("A data wire of this memory byte lane does not match the length of its DQS timing pair.",
                  "Change that wire's length: in KiCad, Route > Tune Length of a Single Track."),
    "lane_vias": ("The wires of this byte lane do not all jump layers the same number of times.",
                  "Give every wire in the lane the same number of vias, and no more than the limit."),
}
UNKNOWN = ("This limit was not met.", "Compare what was measured with the limit.")


def explain(findings) -> list[tuple[str, str, list]]:
    """The failures grouped by kind, as (meaning, fix, findings), so each explanation appears once."""
    groups: dict[str, list] = {}
    for f in findings:
        if not f.ok:
            groups.setdefault(f.kind, []).append(f)
    return [(*ADVICE.get(kind, UNKNOWN), found) for kind, found in groups.items()]
