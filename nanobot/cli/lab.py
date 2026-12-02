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


def create_evidence_app(*, console: Console) -> typer.Typer:
    evidence_app = typer.Typer(help="Read the evidence ledger, and stamp what you have verified.")

    def store_of(config: str | None, workspace: str | None):
        from nanobot.evidence import EvidenceStore

        return EvidenceStore(_resolve_workspace(config, workspace))

    @evidence_app.command("list")
    def list_command(
        config: str | None = typer.Option(None, "--config", "-c"),
        workspace: str | None = typer.Option(None, "--workspace", "-w"),
    ) -> None:
        """Every target with its tier and counts, weakest evidence first."""
        from nanobot.evidence import aggregate_all

        with store_of(config, workspace) as store:
            readings = sorted(
                aggregate_all(store).values(), key=lambda item: (item.tier, item.target)
            )
        if not readings:
            console.print("[dim]Empty ledger.[/dim]")
            return
        table = Table(title="Evidence")
        table.add_column("target")
        table.add_column("tier")
        table.add_column("sources", justify="right")
        table.add_column("contra", justify="right")
        for reading in readings:
            label = f"{reading.tier}{' (contested)' if reading.contested else ''}"
            table.add_row(reading.target, label, str(len(reading.support_sources)),
                          str(len(reading.contradict_sources)))
        console.print(table)

    @evidence_app.command("show")
    def show_command(
        target: str = typer.Argument(...),
        config: str | None = typer.Option(None, "--config", "-c"),
        workspace: str | None = typer.Option(None, "--workspace", "-w"),
    ) -> None:
        """The reading plus every quote behind it."""
        from nanobot.evidence import aggregate

        with store_of(config, workspace) as store:
            reading = aggregate(store, target)
            chain = store.get_many(list(reading.evidence_ids))
        console.print(reading.summary())
        if not chain:
            console.print("[dim]No evidence cited.[/dim]")
            return
        for event in chain:
            console.print(
                f"  #{event.id}  {event.source_id}  {event.payload.get('locator', '')}\n"
                f"      {event.quote}"
            )

    @evidence_app.command("review")
    def review_command(
        stale: int | None = typer.Option(None, "--stale", help="Also list evidence older than N days."),
        config: str | None = typer.Option(None, "--config", "-c"),
        workspace: str | None = typer.Option(None, "--workspace", "-w"),
    ) -> None:
        """What needs a human stamp, and what has aged out."""
        from nanobot.evidence.review import recheck_queue, stamp_queue

        with store_of(config, workspace) as store:
            pending = stamp_queue(store)
            aged = recheck_queue(store, older_than_days=stale) if stale else []
        if not pending:
            console.print("[green]Nothing waiting for a stamp.[/green]")
        for item in pending:
            console.print(f"stamp?   {item.reading.summary()}")
        for item in aged:
            console.print(f"recheck  {item.target} (evidence {item.age_days}d old)")

    @evidence_app.command("stamp")
    def stamp_command(
        target: str = typer.Argument(...),
        evidence: str | None = typer.Option(None, "--evidence", help="Comma-separated ids."),
        config: str | None = typer.Option(None, "--config", "-c"),
        workspace: str | None = typer.Option(None, "--workspace", "-w"),
    ) -> None:
        """Mark a target verified as you. This is the only path to `verified`."""
        from nanobot.evidence import aggregate
        from nanobot.evidence.store import EvidenceError

        with store_of(config, workspace) as store:
            reading = aggregate(store, target)
            if evidence:
                ids = [int(part) for part in evidence.split(",") if part.strip()]
            else:
                ids = list(reading.evidence_ids)
            if not ids:
                console.print("[red]Error:[/red] this target cites no evidence; add some first")
                raise typer.Exit(1)
            try:
                store.add_mark(
                    target=target,
                    tier="verified",
                    evidence_ids=ids,
                    source_kind="human",
                    comment="stamped from the CLI",
                )
            except EvidenceError as exc:
                console.print(f"[red]Error:[/red] {exc}")
                raise typer.Exit(1) from exc
            updated = aggregate(store, target)
        console.print(f"[green]Verified[/green] {updated.summary()}")

    return evidence_app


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


def create_citation_app(*, console: Console) -> typer.Typer:
    citation_app = typer.Typer(help="Local citation graph: ingest, rank, refresh monthly.")

    def store_of(config: str | None, workspace: str | None):
        from nanobot.citation import CitationStore

        return CitationStore(_resolve_workspace(config, workspace))

    @citation_app.command("ingest")
    def ingest_command(
        path: str = typer.Argument(..., help="JSONL export: one record per line."),
        config: str | None = typer.Option(None, "--config", "-c"),
        workspace: str | None = typer.Option(None, "--workspace", "-w"),
    ) -> None:
        """Load an offline export into the graph (no network)."""
        import json

        from nanobot.citation import ingest_records

        source = Path(path).expanduser()
        if not source.is_file():
            console.print(f"[red]Error:[/red] no such file: {source}")
            raise typer.Exit(1)
        records = []
        skipped = 0
        # utf-8-sig: PowerShell and Notepad write a BOM, which would make the
        # first record unparsable and silently drop one source.
        for line in source.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                skipped += 1
        with store_of(config, workspace) as store:
            count = ingest_records(store, records)
        console.print(f"[green]Ingested[/green] {count} source(s) from {source.name}")
        if skipped:
            # Silent skips are data loss: say how many lines were unusable.
            console.print(f"[yellow]Skipped[/yellow] {skipped} unparsable line(s)")

    @citation_app.command("rank")
    def rank_command(
        limit: int = typer.Option(20, "--limit", "-n"),
        config: str | None = typer.Option(None, "--config", "-c"),
        workspace: str | None = typer.Option(None, "--workspace", "-w"),
    ) -> None:
        """Authority ranking (PageRank + HITS) over the local graph."""
        from nanobot.citation import ranks

        with store_of(config, workspace) as store:
            rows = ranks(store.graph(), limit=limit)
        if not rows:
            console.print("[dim]Empty graph. Use `nanobot citation ingest`.[/dim]")
            return
        table = Table(title="Citation graph")
        table.add_column("key")
        table.add_column("pagerank", justify="right")
        table.add_column("authority", justify="right")
        table.add_column("hub", justify="right")
        table.add_column("cited by", justify="right")
        for row in rows:
            table.add_row(
                str(row["key"]),
                f"{row['pagerank']:.4f}",
                f"{row['authority']:.4f}",
                f"{row['hub']:.4f}",
                str(row["cited_by"]),
            )
        console.print(table)

    @citation_app.command("fronts")
    def fronts_command(
        minimum: int = typer.Option(2, "--min", help="Minimum co-citations."),
        config: str | None = typer.Option(None, "--config", "-c"),
        workspace: str | None = typer.Option(None, "--workspace", "-w"),
    ) -> None:
        """Works that are read together — the local research-front signal."""
        from nanobot.citation import co_citation

        with store_of(config, workspace) as store:
            pairs = co_citation(store.graph(), minimum=minimum)
        if not pairs:
            console.print("[dim]No co-citation pairs at this threshold.[/dim]")
            return
        for left, right, count in pairs[:20]:
            console.print(f"{count:3}  {left}  +  {right}")

    @citation_app.command("structure")
    def structure_command(
        config: str | None = typer.Option(None, "--config", "-c"),
        workspace: str | None = typer.Option(None, "--workspace", "-w"),
    ) -> None:
        """Name how far the field is from having clear schools (chaos is a state)."""
        from nanobot.citation import structure

        with store_of(config, workspace) as store:
            readout = structure(store.graph(), metadata=len(store.sources()))
        state = readout["state"]
        colour = {"structured": "green", "emerging": "yellow", "chaotic": "red"}.get(str(state), "dim")
        console.print(
            f"[{colour}]{state}[/{colour}]  "
            f"{readout['nodes']} nodes "
            f"({readout['with_metadata']} with metadata, {readout['cited_only']} cited-only), "
            f"{readout['edges']} edges, "
            f"{readout['communities']} communities, "
            f"largest {readout['largest_share']:.0%}, "
            f"modularity {readout['modularity']}"
        )
        if state == "chaotic":
            console.print(
                "[dim]No schools yet. That is a normal state, not a defect: "
                "the graph is telling you the field has not split.[/dim]"
            )

    @citation_app.command("stale")
    def stale_command(
        max_age_days: int = typer.Option(30, "--max-age"),
        config: str | None = typer.Option(None, "--config", "-c"),
        workspace: str | None = typer.Option(None, "--workspace", "-w"),
    ) -> None:
        """Sources whose metadata is older than the refresh window."""
        with store_of(config, workspace) as store:
            stale = store.stale(max_age_days=max_age_days)
            has_sources = bool(store.sources())
        if not has_sources:
            # An empty graph is not "current": nothing has been fetched yet.
            console.print("[dim]No sources yet — run `nanobot citation ingest` first.[/dim]")
            return
        if not stale:
            console.print("[green]Everything is current.[/green]")
            return
        for row in stale[:50]:
            console.print(f"{row.fetched_at[:10]}  {row.key}")

    @citation_app.command("refresh")
    def refresh_command(
        max_age_days: int = typer.Option(30, "--max-age"),
        limit: int = typer.Option(50, "--limit", "-n"),
        config: str | None = typer.Option(None, "--config", "-c"),
        workspace: str | None = typer.Option(None, "--workspace", "-w"),
    ) -> None:
        """Fetch stale metadata from OpenAlex. Run this monthly, not per turn."""
        from nanobot.citation import refresh

        with store_of(config, workspace) as store:
            result = refresh(store, max_age_days=max_age_days, limit=limit)
        console.print(
            f"refreshed {result.refreshed}, failed {result.failed}, "
            f"remaining {result.remaining}"
        )

    return citation_app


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
