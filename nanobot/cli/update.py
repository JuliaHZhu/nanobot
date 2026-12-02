import typer


def update(
    dev: bool = typer.Option(False, "--dev", "--update-dev", help="Fetch this branch's own remote, require a fast-forward, and reinstall the source checkout as editable."),
) -> None:
    """Update nanobot from this fork's own repository."""
    if not dev:
        typer.echo(
            "This fork does not update from PyPI: it would replace the fork with "
            "upstream nanobot. Use `nanobot update --dev` (git pull + reinstall).",
            err=True,
        )
        raise typer.Exit(2)

    from nanobot.update import update_installation

    try:
        result = update_installation(dev=True, output=typer.echo)
    except (RuntimeError, OSError, ValueError) as exc:
        typer.echo(f"Update failed: {exc}", err=True)
        raise typer.Exit(1) from exc
    if result["requires_restart"]:
        typer.echo(f"Installed nanobot {result['version']}. Restart nanobot to use it; the running process has not been verified.")
    else:
        typer.echo(f"nanobot {result['version']} is already installed. No files changed.")
