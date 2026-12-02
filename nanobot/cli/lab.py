"""Human-facing commands for the local-only parts of the cockpit.

Branch/replay and strategy effectiveness are deterministic local operations. They
belong on the command line rather than in the model's tool list: you drive them,
they cost nothing per turn, and their output is inspectable.
"""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from nanobot.branch import MAIN, compare, delete_branch, fork, list_branches
from nanobot.strategy import OUTCOMES, StrategyStore


def _resolve_workspace(config: str | None, workspace: str | None) -> Path:
    """An explicit --workspace never reads the global config."""
    if workspace:
        return Path(workspace).expanduser()
    from nanobot.config.loader import load_config

    loaded = load_config(Path(config).expanduser() if config else None)
    return loaded.workspace_path


def create_branch_app(*, console: Console) -> typer.Typer:
    branch_app = typer.Typer(help="Fork the evidence ledger and compare futures.")

    def workspace_of(config: str | None, workspace: str | None) -> Path:
        return _resolve_workspace(config, workspace)

    @branch_app.command("list")
    def list_command(
        config: str | None = typer.Option(None, "--config", "-c"),
        workspace: str | None = typer.Option(None, "--workspace", "-w"),
    ) -> None:
        """Show every branch with its fork point."""
        root = workspace_of(config, workspace)
        branches = list_branches(root)
        if not branches:
            console.print("[dim]No branches. Use `nanobot branch fork <name>`.[/dim]")
            return
        table = Table(title=f"Branches under {root}")
        table.add_column("branch")
        table.add_column("parent")
        table.add_column("forked at", justify="right")
        table.add_column("events", justify="right")
        for info in branches:
            table.add_row(info.name, info.parent, str(info.forked_at), str(info.events))
        console.print(table)

    @branch_app.command("fork")
    def fork_command(
        name: str = typer.Argument(..., help="New branch name."),
        at_event: int | None = typer.Option(None, "--at", help="Fork at this event id (default: head)."),
        parent: str = typer.Option(MAIN, "--parent", help="Branch to fork from."),
        config: str | None = typer.Option(None, "--config", "-c"),
        workspace: str | None = typer.Option(None, "--workspace", "-w"),
    ) -> None:
        """Copy history up to a point into an independent branch."""
        root = workspace_of(config, workspace)
        try:
            info = fork(root, name, at_event=at_event, parent=parent)
        except ValueError as exc:
            console.print(f"[red]Error:[/red] {exc}")
            raise typer.Exit(1) from exc
        console.print(
            f"[green]Forked[/green] {info.name} from {info.parent} at event {info.forked_at} "
            f"({info.events} events copied)"
        )

    @branch_app.command("compare")
    def compare_command(
        target: str = typer.Argument(..., help="Target whose reading is compared."),
        branches: str | None = typer.Option(None, "--branches", help="Comma-separated subset."),
        config: str | None = typer.Option(None, "--config", "-c"),
        workspace: str | None = typer.Option(None, "--workspace", "-w"),
    ) -> None:
        """Show each branch's reading of one target, side by side."""
        root = workspace_of(config, workspace)
        selected = [part.strip() for part in branches.split(",")] if branches else None
        readings = compare(root, target, branches=selected)
        if not readings:
            console.print("[yellow]No readings yet.[/yellow]")
            return
        table = Table(title=f"Reading of {target!r}")
        table.add_column("branch")
        table.add_column("tier")
        table.add_column("sources", justify="right")
        table.add_column("contradicting", justify="right")
        for name, reading in readings.items():
            label = f"{reading.tier}{' (contested)' if reading.contested else ''}"
            table.add_row(
                name, label, str(len(reading.support_sources)), str(len(reading.contradict_sources))
            )
        console.print(table)

    @branch_app.command("delete")
    def delete_command(
        name: str = typer.Argument(...),
        yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation."),
        config: str | None = typer.Option(None, "--config", "-c"),
        workspace: str | None = typer.Option(None, "--workspace", "-w"),
    ) -> None:
        """Remove one branch directory (never `main`)."""
        root = workspace_of(config, workspace)
        if not yes and not typer.confirm(f"Delete branch {name}?"):
            raise typer.Exit(1)
        try:
            delete_branch(root, name)
        except ValueError as exc:
            console.print(f"[red]Error:[/red] {exc}")
            raise typer.Exit(1) from exc
        console.print(f"[green]Deleted[/green] {name}")

    return branch_app


def create_strategy_app(*, console: Console) -> typer.Typer:
    strategy_app = typer.Typer(help="Record what worked, and rank strategies by evidence.")

    @strategy_app.command("record")
    def record_command(
        name: str = typer.Argument(..., help="Strategy name, e.g. '先画概念图再找文献'."),
        outcome: str = typer.Option(..., "--outcome", "-o", help=f"One of {OUTCOMES}."),
        context: str = typer.Option("", "--context", help="What happened, in one line."),
        config: str | None = typer.Option(None, "--config", "-c"),
        workspace: str | None = typer.Option(None, "--workspace", "-w"),
    ) -> None:
        """Append one attempt. Nothing is ever overwritten."""
        root = _resolve_workspace(config, workspace)
        store = StrategyStore(root)
        try:
            store.record(name, outcome, context=context)
        except ValueError as exc:
            console.print(f"[red]Error:[/red] {exc}")
            raise typer.Exit(1) from exc
        effectiveness = store.effectiveness(name)
        console.print(
            f"[green]Recorded[/green] {name}: {outcome} "
            f"({effectiveness.wins}W/{effectiveness.losses}L, verdict {effectiveness.verdict})"
        )

    @strategy_app.command("list")
    def list_command(
        config: str | None = typer.Option(None, "--config", "-c"),
        workspace: str | None = typer.Option(None, "--workspace", "-w"),
    ) -> None:
        """Rank strategies by Wilson lower bound (evidence, not luck)."""
        root = _resolve_workspace(config, workspace)
        ranked = StrategyStore(root).ranking()
        if not ranked:
            console.print("[dim]No attempts recorded yet.[/dim]")
            return
        table = Table(title="Strategies")
        table.add_column("strategy")
        table.add_column("W", justify="right")
        table.add_column("L", justify="right")
        table.add_column("rate", justify="right")
        table.add_column("lower", justify="right")
        table.add_column("verdict")
        for item in ranked:
            table.add_row(
                item.strategy,
                str(item.wins),
                str(item.losses),
                f"{item.rate:.0%}",
                f"{item.lower_bound:.2f}",
                item.verdict,
            )
        console.print(table)

    @strategy_app.command("avoid")
    def avoid_command(
        config: str | None = typer.Option(None, "--config", "-c"),
        workspace: str | None = typer.Option(None, "--workspace", "-w"),
    ) -> None:
        """Strategies whose record says stop — the accumulated forbidden zone."""
        root = _resolve_workspace(config, workspace)
        avoided = StrategyStore(root).avoided()
        if not avoided:
            console.print("[dim]Nothing in the forbidden zone yet.[/dim]")
            return
        for item in avoided:
            console.print(
                f"[red]avoid[/red] {item.strategy}  ({item.wins}W/{item.losses}L, "
                f"upper bound {item.upper_bound:.2f})"
            )

    @strategy_app.command("show")
    def show_command(
        name: str = typer.Argument(...),
        config: str | None = typer.Option(None, "--config", "-c"),
        workspace: str | None = typer.Option(None, "--workspace", "-w"),
    ) -> None:
        """Every attempt recorded for one strategy, oldest first."""
        root = _resolve_workspace(config, workspace)
        store = StrategyStore(root)
        attempts = store.attempts(name)
        if not attempts:
            console.print(f"[dim]No attempts for {name}.[/dim]")
            return
        for attempt in attempts:
            console.print(f"{attempt.created_at}  {attempt.outcome:4}  {attempt.context}")

    return strategy_app
