"""How the tool talks to people: colours, tables and questions."""
import sys

import click
import questionary
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.prompt import FloatPrompt, Prompt
from rich.table import Table
from rich.theme import Theme

console = Console(theme=Theme({"ok": "bold green", "bad": "bold red", "warn": "yellow", "hint": "dim", "title": "bold cyan"}),
                  highlight=False)


STYLE = questionary.Style([
    ("qmark", "fg:cyan bold"), ("question", "bold"), ("pointer", "fg:cyan bold"),
    ("highlighted", "fg:cyan bold"), ("selected", "fg:green"), ("answer", "fg:cyan bold"),
    ("instruction", "fg:ansibrightblack")])


def _answer(question):
    """The answer, or None when the person pressed Ctrl-C (quietly, without the library's own message)."""
    try:
        return question.unsafe_ask()
    except KeyboardInterrupt:
        return None


def pick(message, choices, **kw):
    """A menu. Move with the arrow keys, or type a word to narrow the list. choices: [(label, value)].
    Returns the value, or None if the person pressed Ctrl-C."""
    return _answer(questionary.select(
        message, [questionary.Choice(label, value) for label, value in choices], style=STYLE,
        use_arrow_keys=True, use_jk_keys=False, use_search_filter=True,
        instruction="(arrow keys, or type a word)", **kw))


def pick_many(message, choices, **kw):
    """Like pick, but several can be ticked with the space bar. A choice may be (label, value, ticked).
    Returns a list, or None on Ctrl-C."""
    return _answer(questionary.checkbox(
        message, [questionary.Choice(label, value, checked=bool(rest and rest[0])) for label, value, *rest in choices],
        style=STYLE,
        instruction="(space ticks, enter confirms)", **kw))


def ask_line(message, valid=None, default="", **kw):
    """Ask for a line of text. valid(text) returns True, or a message that is shown while the person retypes."""
    return _answer(questionary.text(message, default=default, style=STYLE,
                                    validate=(lambda t: valid(t)) if valid else None, **kw))


def banner(version):
    console.print(Panel.fit(
        f"[title]hsrules[/] [hint]{version}[/]\nCheck your fast KiCad signals before the board is made.\n"
        "[hint]Move with the arrow keys, or type a word. Ctrl-C goes back.[/]",
        border_style="cyan", padding=(1, 3)))


def interactive() -> bool:
    return sys.stdin.isatty()


def ask(label, value=None, flag=None, default=None, kind=str, choices=None):
    """Return value if it was given. Otherwise ask (in a terminal) or say which option to pass."""
    if value is not None:
        return value
    if not interactive():
        if default is None:
            raise click.UsageError(f"{flag or label} is required")
        return default
    extra = {} if default is None else {"default": default}
    if kind is float:
        answer = FloatPrompt.ask(f"[title]{label}[/]", console=console, **extra)
        if answer <= 0:
            raise click.UsageError(f"{label} must be greater than 0")
        return answer
    return Prompt.ask(f"[title]{label}[/]", console=console, choices=choices, **extra)


def table(title, columns, rows):
    """Print a table. Cells may use colour markup such as [ok]PASS[/]; escape data with rich.markup.escape."""
    t = Table(title=title, title_justify="left", header_style="title")
    for i, column in enumerate(columns):
        t.add_column(column, no_wrap=(i == 0))  # names stay in one piece; long text columns wrap
    for row in rows:
        t.add_row(*[str(cell) for cell in row])
    console.print(t)


def show_findings(title, findings, skipped):
    """The PASS and FAIL table, and what could not be checked."""
    table(f"Check: {title}", ["result", "rule", "pair", "measured", "limit"],
          [["[ok]PASS[/]" if f.ok else "[bad]FAIL[/]", f.rule, escape(f.pair), escape(f.measured), f.allowed]
           for f in findings])
    if skipped:
        hint(f"Not checked: {escape(', '.join(skipped))}")
    if {"reference_plane", "return_via"} & set(skipped):
        hint("Ground checks need a filled ground zone: in KiCad press B, then save.")


def hint(text):
    console.print(f"[hint]{text}[/]")
