"""`nanobot config` — read and change config values without hand-editing JSON.

The file is validated with the real schema after every write, so a typo fails
loudly here instead of being silently ignored at startup.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

import typer
from pydantic import ValidationError
from rich.console import Console
from rich.syntax import Syntax

from nanobot.config.loader import get_config_path, load_config
from nanobot.config.schema import Config
from nanobot.utils.file_io import write_text_atomic

console = Console()

config_app = typer.Typer(
    help="Read and edit config values (validated, no hand-editing JSON).",
    no_args_is_help=True,
)


def _resolve_path(ctx: typer.Context) -> Path:
    raw = (ctx.obj or {}).get("config") if isinstance(ctx.obj, dict) else None
    return Path(raw).expanduser().resolve() if raw else get_config_path()


@config_app.callback()
def _main(
    ctx: typer.Context,
    config: str | None = typer.Option(None, "--config", "-c", help="Path to config file"),
) -> None:
    ctx.obj = {"config": config}


def _read_raw(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise typer.BadParameter(f"{path} is not a JSON object")
    return data


def _camel(segment: str) -> str:
    head, *rest = segment.split("_")
    return head + "".join(part[:1].upper() + part[1:] for part in rest)


def _dig(data: Any, parts: list[str]) -> tuple[bool, Any]:
    node = data
    for part in parts:
        if isinstance(node, dict) and part in node:
            node = node[part]
            continue
        alt = _camel(part)
        if isinstance(node, dict) and alt in node:
            node = node[alt]
            continue
        return False, None
    return True, node


def _canonical_parts(effective: Any, parts: list[str]) -> list[str]:
    """Map snake_case segments to the camelCase names used in the file."""
    node = effective
    out: list[str] = []
    for part in parts:
        if isinstance(node, dict) and part in node:
            out.append(part)
            node = node[part]
            continue
        alt = _camel(part)
        if isinstance(node, dict) and alt in node:
            out.append(alt)
            node = node[alt]
            continue
        out.append(part)
        node = None
    return out


def _validate(data: dict[str, Any], parts: list[str]) -> dict[str, Any]:
    """Validate the whole file and make sure the edited path really exists."""
    try:
        config = Config.model_validate(data)
    except ValidationError as exc:
        console.print(f"[red]Invalid config[/red]\n{exc}")
        raise typer.Exit(1)
    effective = config.model_dump(mode="json", by_alias=True)
    ok, _ = _dig(effective, parts)
    if not ok:
        console.print(
            f"[red]Unknown key:[/red] {'.'.join(parts)}\n"
            "[dim]Run `nanobot config show` to see the exact keys in your file.[/dim]"
        )
        raise typer.Exit(1)
    return effective


@config_app.command("path")
def config_path(ctx: typer.Context) -> None:
    """Print the config file path."""
    typer.echo(_resolve_path(ctx))


@config_app.command("show")
def config_show(
    ctx: typer.Context,
    effective: bool = typer.Option(False, "--effective", help="Show the merged config instead of the raw file"),
) -> None:
    """Print the config file."""
    path = _resolve_path(ctx)
    if effective:
        data = load_config(path).model_dump(mode="json", by_alias=True)
    else:
        data = _read_raw(path)
    console.print(Syntax(json.dumps(data, indent=2, ensure_ascii=False), "json", word_wrap=True))


@config_app.command("get")
def config_get(ctx: typer.Context, key: str = typer.Argument(..., help="Dotted key, e.g. agents.defaults.model")) -> None:
    """Print one value."""
    parts = [p for p in key.split(".") if p]
    path = _resolve_path(ctx)
    effective = load_config(path).model_dump(mode="json", by_alias=True)
    ok, value = _dig(effective, parts)
    if not ok:
        console.print(f"[red]Unknown key:[/red] {key}")
        raise typer.Exit(1)
    typer.echo(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))


@config_app.command("set")
def config_set(
    ctx: typer.Context,
    key: str = typer.Argument(..., help="Dotted key, e.g. providers.deepseek.apiKey"),
    value: str = typer.Argument(..., help="New value (JSON for lists/objects)"),
) -> None:
    """Set one value and validate the whole file."""
    parts = [p for p in key.split(".") if p]
    if not parts:
        raise typer.BadParameter("Empty key")
    path = _resolve_path(ctx)
    data = _read_raw(path)
    try:
        current = Config.model_validate(data)
    except ValidationError:
        current = Config()
    parts = _canonical_parts(current.model_dump(mode="json", by_alias=True), parts)
    node = data
    for part in parts[:-1]:
        child = node.get(part)
        if not isinstance(child, dict):
            child = {}
            node[part] = child
        node = child
    leaf = parts[-1]
    raw = value
    if raw in {"true", "false"}:
        parsed: Any = raw == "true"
    elif raw == "null":
        parsed = None
    elif raw[:1] in "[{":
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            parsed = raw
    else:
        parsed = raw
    node[leaf] = parsed
    _validate(data, parts)
    write_text_atomic(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    console.print(f"[green]✓[/green] {key} = {json.dumps(parsed, ensure_ascii=False)}")


@config_app.command("unset")
def config_unset(ctx: typer.Context, key: str = typer.Argument(..., help="Dotted key to remove")) -> None:
    """Remove one value and fall back to the schema default."""
    parts = [p for p in key.split(".") if p]
    path = _resolve_path(ctx)
    data = _read_raw(path)
    try:
        current = Config.model_validate(data)
    except ValidationError:
        current = Config()
    parts = _canonical_parts(current.model_dump(mode="json", by_alias=True), parts)
    node: Any = data
    for part in parts[:-1]:
        node = node.get(part) if isinstance(node, dict) else None
        if not isinstance(node, dict):
            console.print(f"[red]Unknown key:[/red] {key}")
            raise typer.Exit(1)
    if parts[-1] not in node:
        console.print(f"[red]Unknown key:[/red] {key}")
        raise typer.Exit(1)
    node.pop(parts[-1])
    _validate(data, [])
    write_text_atomic(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    console.print(f"[green]✓[/green] removed {key}")


@config_app.command("edit")
def config_edit(ctx: typer.Context) -> None:
    """Open the file in $EDITOR, then validate it."""
    path = _resolve_path(ctx)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(exist_ok=True)
    editor = os.environ.get("VISUAL") or os.environ.get("EDITOR") or "nano"
    subprocess.run([editor, str(path)], check=False)
    try:
        Config.model_validate(_read_raw(path))
    except ValidationError as exc:
        console.print(f"[red]Saved, but the config is invalid:[/red]\n{exc}")
        raise typer.Exit(1)
    console.print(f"[green]✓[/green] {path} is valid")


__all__ = ["config_app"]
