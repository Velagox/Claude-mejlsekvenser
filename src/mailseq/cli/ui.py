from __future__ import annotations

from typing import Sequence

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, IntPrompt, Prompt
from rich.table import Table

console = Console()
err_console = Console(stderr=True)


def info(msg: str) -> None:
    console.print(msg)


def success(msg: str) -> None:
    console.print(f"[green]✓[/green] {msg}")


def warn(msg: str) -> None:
    err_console.print(f"[yellow]![/yellow] {msg}")


def error(msg: str) -> None:
    err_console.print(f"[red]x[/red] {msg}")


def heading(msg: str) -> None:
    console.print()
    console.print(Panel.fit(f"[bold]{msg}[/bold]", border_style="cyan"))


def step(n: int, total: int, msg: str) -> None:
    console.print(f"\n[bold cyan]Steg {n}/{total}[/bold cyan]  {msg}")


def ask(prompt: str, default: str | None = None, password: bool = False) -> str:
    return Prompt.ask(prompt, default=default, password=password, console=console)


def ask_int(prompt: str, default: int | None = None) -> int:
    return IntPrompt.ask(prompt, default=default, console=console)


def confirm(prompt: str, default: bool = True) -> bool:
    return Confirm.ask(prompt, default=default, console=console)


def choose(prompt: str, options: Sequence[tuple[str, str]]) -> str:
    """Visa ett numrerat menyval. `options` är [(värde, beskrivning), ...]. Returnerar valt värde."""
    for idx, (_, label) in enumerate(options, 1):
        console.print(f"  [cyan]{idx}[/cyan]. {label}")
    while True:
        choice = IntPrompt.ask(prompt, default=1, console=console)
        if 1 <= choice <= len(options):
            return options[choice - 1][0]
        error(f"Ange en siffra mellan 1 och {len(options)}.")


def new_table(title: str, *columns: str) -> Table:
    table = Table(title=title, show_lines=False, header_style="bold")
    for col in columns:
        table.add_column(col)
    return table
