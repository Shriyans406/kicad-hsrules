"""How the tool talks to people: colours, tables and questions."""
import sys

import click
from rich.console import Console
from rich.prompt import FloatPrompt, Prompt
from rich.table import Table
from rich.theme import Theme

console = Console(theme=Theme({"ok": "bold green", "bad": "bold red", "warn": "yellow", "hint": "dim", "title": "bold cyan"}),
                  highlight=False)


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


def hint(text):
    console.print(f"[hint]{text}[/]")
