"""Turn check results into files that people and GitHub can read."""
from datetime import datetime
from html import escape

HEAD = ["result", "rule", "pair", "measured", "limit"]


def summary(findings) -> str:
    failed = sum(not f.ok for f in findings)
    return f"{failed} of {len(findings)} checks failed" if failed else f"All {len(findings)} checks passed"


def _rows(findings):
    return [["PASS" if f.ok else "FAIL", f.rule, f.pair, f.measured, f.allowed] for f in findings]


def _notes(skipped, unverified):
    notes = [f"Not checked: {', '.join(skipped)}"] if skipped else []
    if unverified:
        notes.append(f"{unverified} rules in this template are not yet verified against a primary source.")
    return notes


def to_html(board: str, interface: str, findings, skipped, unverified: int) -> str:
    """One self-contained page. Everything that came from a file is escaped."""
    head = "".join(f"<th>{h}</th>" for h in HEAD)
    body = "".join(
        f'<tr class="{row[0].lower()}">' + "".join(f"<td>{escape(cell)}</td>" for cell in row) + "</tr>"
        for row in _rows(findings))
    state = "fail" if any(not f.ok for f in findings) else "pass"
    notes = "".join(f"<p class='note'>{escape(n)}</p>" for n in _notes(skipped, unverified))
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>hsrules: {escape(board)}</title>
<style>
body {{ font-family: system-ui, sans-serif; margin: 2rem auto; max-width: 60rem; padding: 0 1rem; color: #1c2430; }}
h1 {{ font-size: 1.4rem; }}
.banner {{ padding: .8rem 1rem; border-radius: .4rem; font-weight: 600; }}
.banner.pass {{ background: #e3f6e8; color: #14652f; }}
.banner.fail {{ background: #fde8e8; color: #9b1c1c; }}
.wrap {{ overflow-x: auto; }}
table {{ border-collapse: collapse; width: 100%; margin-top: 1rem; }}
th, td {{ text-align: left; padding: .5rem .7rem; border-bottom: 1px solid #dfe3ea; }}
tr.pass td:first-child {{ color: #14652f; font-weight: 700; }}
tr.fail td:first-child {{ color: #9b1c1c; font-weight: 700; }}
tr.fail {{ background: #fff5f5; }}
.note {{ color: #5b6573; }}
</style>
</head>
<body>
<h1>{escape(board)}</h1>
<p class="note">Interface {escape(interface)}, checked {datetime.now():%Y-%m-%d %H:%M}</p>
<div class="banner {state}">{escape(summary(findings))}</div>
<div class="wrap"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>
{notes}
</body>
</html>
"""


def to_markdown(board: str, findings, skipped, unverified: int) -> str:
    """The table GitHub shows on the page of a workflow run."""
    def cell(text):
        return escape(text, quote=False).replace("|", "\\|")
    lines = [f"### {cell(board)}: {summary(findings)}", "",
             "| " + " | ".join(HEAD) + " |", "|" + "---|" * len(HEAD)]
    lines += ["| " + " | ".join(cell(c) for c in row) + " |" for row in _rows(findings)]
    for note in _notes(skipped, unverified):
        lines += ["", cell(note)]
    return "\n".join(lines) + "\n"


def github_errors(findings) -> list[str]:
    """Lines that GitHub turns into red error marks."""
    def clean(text):
        return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    return [f"::error title=hsrules {clean(f.rule)}::{clean(f'{f.pair}: {f.measured} (limit {f.allowed})')}"
            for f in findings if not f.ok]