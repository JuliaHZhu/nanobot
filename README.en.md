# nanobot · a research cockpit

English | [中文](README.md)

A personal branch of [HKUDS/nanobot](https://github.com/HKUDS/nanobot) (MIT, based on `93f878f`). It is not a general assistant and not a demo project. It keeps the constructs, scales, papers and evidence behind an organizational-behaviour project in a form you can search, trace and sign off.

## What it fixes

A general agent framework comes with three defaults that cause trouble in research.

Memory gets summarized by the model and rewritten in place. A summary overwrites the original text, and a wrong conclusion leaves no trail. Here the ledger is append-only: the quoted source stays in the record and conclusions are recomputed each time.

Confidence has two states, remembered and not remembered. Most research sits somewhere in between while evidence accumulates. This version has four levels, `speculative → suggestive → provisional → verified`.

Finding sources, detecting duplicates and sorting are deterministic tasks. Handing them to a model spends judgement on work a database can do better. Anything that can be computed locally is computed locally, and the model only receives the few filtered lines.

Three rules hold the whole thing together: only the truth is appended, every view can be recomputed, and `verified` can only be stamped by a person.

## Install and run

On Ubuntu:

```bash
git clone https://github.com/JuliaHZhu/nanobot.git
cd nanobot
uv venv && uv pip install -e ".[dev]"

nanobot onboard                 # minimal config: DeepSeek + Feishu, no wizard
nanobot config set providers.deepseek.apiKey sk-...
nanobot config set channels.feishu.appId cli_...
nanobot config set channels.feishu.appSecret ...
nanobot agent                   # chat in the terminal
nanobot gateway                 # background: Feishu plus cron
```

Config changes go through the CLI, not hand-edited JSON:

```bash
nanobot config show             # raw file (--effective for the merged config)
nanobot config get agents.defaults.model
nanobot config set agents.defaults.model deepseek/deepseek-v4-pro
nanobot config unset channels.feishu.appSecret
nanobot config edit             # open in $EDITOR, validate on save
```

Unknown keys and bad values fail at write time, not at startup.

### Keep the playground away from the real instance

This checkout runs against its own instance home, never `~/.nanobot`:

```bash
scripts/dev-home.sh onboard
scripts/dev-home.sh config set providers.deepseek.apiKey sk-...
scripts/dev-home.sh agent
```

Config, workspace, sessions and cron live in `.dev-home/` (gitignored). Delete that directory and you are back to a clean slate; the real instance under `~/.nanobot` is untouched.

No bun, node or Rust toolchain. The browser frontend, the desktop shell and the native TUI have been removed. The WebSocket channel still exists, it just has no web interface.

## What is inside

| Piece | What it does | Where it lives |
|---|---|---|
| Evidence ledger | Quoted sources, four confidence levels, queues for stamps and re-checks | `<workspace>/evidence/evidence.sqlite3` |
| Local search | Inverted index with BM25, bigram segmentation for Chinese, field filters | Same file, in-memory index |
| Rule packs | One pack per day, at most 10 seats, promoted by survival | `<workspace>/rules/packs/YYYY-MM-DD.md` |
| Branch replays | Fork at an event, compare two futures side by side, never merge | `<workspace>/branches/<name>/` |
| Strategy record | Append-only wins and losses, ranked by a Wilson lower bound | `<workspace>/strategies/strategies.sqlite3` |
| Citation graph | PageRank, HITS, co-citation, structural state | `<workspace>/citations/citations.sqlite3` |
| Skill search | Find skills by task, name or section, and read a long skill chapter by chapter | `<workspace>/skills/` |
| Skill echo | Every round ends with the skill that was used, or `none` | Terminal |

## Commands

```bash
# conversation
nanobot agent                       # terminal
nanobot gateway                     # long-running channels

# evidence
nanobot evidence list                # every target, level and count
nanobot evidence show <target>       # self-report: level plus quoted lines
nanobot evidence review --stale 90   # waiting for a stamp or a re-check
nanobot evidence stamp <target>      # your stamp is what makes it verified

# branches, strategies, citations
nanobot branch fork <name> --at N
nanobot branch compare <target>
nanobot strategy record <name> -o win --context "one line"
nanobot strategy list               # ranked by evidence, not by win rate
nanobot strategy avoid              # the no-go list that accumulated
nanobot citation ingest export.jsonl
nanobot citation rank               # foundational papers and reviews
nanobot citation fronts             # co-citation: what gets read together
nanobot citation structure          # school, forming, or unsettled
nanobot citation refresh            # once a month is enough
```

## Hard limits

These are enforced in code, not offered as advice.

- At most 8 evidence lines and 10 rule seats per round, 200 characters per line, 120 characters per skill index entry
- Append-only ledger: SQLite triggers reject `UPDATE` and `DELETE`
- Evidence needs a quote and a location; nothing without a citation can be stamped
- `verified` is human-only. Readings the AI accumulates enter a re-check queue after 90 days
- Branches never merge, and the strategy record keeps the raw wins and losses without overwriting them

## Verification

```bash
pytest tests/evidence tests/branch tests/strategy tests/citation -q
pytest tests/rules tests/agent/test_skill_search.py tests/cli/test_lab_commands.py -q
ruff check nanobot tests
```

Windows already produces a batch of environment failures around sandboxing, paths and permissions, so do not use it as the baseline. On Linux, run `pytest -q -n auto` once to establish one.

## Updating

A source install has two routes, pick one:

```bash
git pull && uv pip install -e ".[dev]"   # pull, then reinstall in place
nanobot update --dev                     # same thing via the CLI's editable install
```

If you built a wheel yourself, install that wheel (`uv pip install nanobot_ai-*.whl`) instead of letting pip fetch the name from PyPI.

None of these is plain `nanobot update`, which resolves `nanobot-ai` on PyPI and replaces this fork with the upstream release.

## Relation to upstream

This branch does not track upstream `main`. It removes a large part of what upstream is still evolving, so `merge` produces thousands of conflicts. Take an upstream fix with `git cherry-pick <sha>`.

Do not run plain `nanobot update`. It resolves `nanobot-ai` on PyPI and would replace this install with the upstream release. The version string carries a local segment (`0.4.2+cockpit.2`) so that cannot happen silently, and the source fallback clone points at this fork. The upgrade commands are in the previous section.

Any two builds of the same version work together. Gateway and channel compatibility across versions follows the upstream convention, with no extra promise from this fork.

## License

A personal fork. Not an official HKUDS release, and no compatibility guarantee is offered for its behaviour. Original documentation, channels and providers are under [docs/](docs/).

MIT License, see [LICENSE](LICENSE).
