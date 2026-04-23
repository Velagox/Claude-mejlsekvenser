from __future__ import annotations

from rich.console import Console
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


def new_table(title: str, *columns: str) -> Table:
    table = Table(title=title, show_lines=False, header_style="bold")
    for col in columns:
        table.add_column(col)
    return table
