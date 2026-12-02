# Updating nanobot

This checkout's default install is an editable source checkout. It is not published to PyPI, so the release-based update path is switched off: a bare `nanobot update` exits with status 2 and explains why rather than replacing the fork with the upstream package.

## Installation Owners

This fork has two installation routes; both update from the checkout or from a wheel you built, never from PyPI.

### Source checkout (recommended)

```bash
nanobot update --dev
```

`--dev` fetches this branch's own remote, requires a fast-forward, and reinstalls the checkout as an editable package. It refuses a dirty worktree and any branch with local commits or divergence. The equivalent by hand:

```bash
git pull && uv pip install -e ".[dev]"
```

### Wheel

```bash
uv pip uninstall nanobot-ai
uv pip install /path/to/nanobot_ai-<version>-py3-none-any.whl
```

Install the wheel you built. Do not let pip resolve the name from PyPI, and do not run a bare `nanobot update`.

## Before and after

1. `git status` should be clean, and no other process should share the Python environment while it is being reinstalled.
2. Update, then restart nanobot and its gateway. `nanobot --version` reports the installed package, not the process already running.
3. Runtime data lives under `<workspace>/` — `evidence`, `rules`, `branches`, `strategies`, `citations` — and a code update does not touch it.

## Rollback

```bash
git checkout <previous-commit>
uv pip install -e ".[dev]"
```

The workspace is untouched, so rolling the code back does not move any evidence, rule packs, or citations.
