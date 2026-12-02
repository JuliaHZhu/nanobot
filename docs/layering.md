# Layering

This page states what each layer owns, so a stripped build keeps the boundaries the cockpit depends on. It is the loading model, not a feature list.

## The five layers

| Layer | Owns | Lives in |
|---|---|---|
| Session | The conversation stream, including instruction acceptance: a request is a turn with an outcome, not only text | `nanobot/session/`, `nanobot/agent/loop.py` |
| Software (CLI) | The real programs being operated on — a Python script, MATLAB, a query tool | the workspace, invoked through `exec` |
| Hands (skills) | Packs that teach the agent a repeatable procedure and point at the scripts that implement it | `<workspace>/skills/<name>/SKILL.md` plus its `scripts/` |
| Macros (skills, again) | The same packs, triggered by a phrase, that fan out to those CLIs with a fixed output shape | the skill `description`, which is what the model sees |
| Truth (evidence) | What may be asserted, and how strongly | `nanobot/evidence/`, `<workspace>/evidence/evidence.sqlite3` |

The kernel's own surface stays narrow: it appends events, recomputes projections, enforces the confidence rules, and mounts a budgeted view into the prompt. Everything that knows about a domain belongs in a skill.

## What a skill must ship

A skill is discoverable when its directory contains `SKILL.md`; the directory name is the skill name. A skill that operates a CLI must point at a script that actually exists, because the agent runs it through `exec` rather than reimplementing it. `tests/agent/test_layering.py` pins both halves: the skill is discoverable, and the advertised script path resolves.

Frontmatter `description` is the only thing the model sees before loading a skill, so it carries the trigger. A skill without a description is listed by its name alone and will not be called.

## Budgets

Growth is bounded by construction, not by convention:

- the evidence projection mounts at most 8 lines per turn (`nanobot/evidence/view.py`);
- the rule-pack mount fills at most 10 slots per turn, five of them long-term (`nanobot/rules/packs.py`);
- resident memory files (`AGENTS.md`, `SOUL.md`, `USER.md`, `memory/MEMORY.md`) load every turn, so a rule that belongs in conversation does not belong there;
- a skill body loads only when the skill is selected.

## Rule packs

A skill compiles a day's reflection into an immutable pack at `<workspace>/rules/packs/YYYY-MM-DD.md`; bullet lines are rules, everything else is ignored. The kernel never authors a pack, it only decides which rules occupy the fixed slots: a rule that reappears in three distinct packs is promoted to the long-term slots, and the remaining slots come from the newest pack. Rules that stop surviving fall out of the mount, but the pack itself stays on disk, so nothing is lost by eviction.

## Branches and strategies

Two local-only subsystems sit beside the ledger. Both are driven from the command line rather than by tools, because they are deterministic and cost nothing per turn:

- `nanobot branch fork|list|compare|delete` copies the ledger up to an event and keeps the copy independent. A branch is a variation, not a draft: nothing merges back, and `compare` puts each branch's reading of the same target side by side.
- `nanobot strategy record|list|avoid|show` appends attempts to an effectiveness log. Ranking uses the Wilson lower bound, so two lucky wins cannot outrank ninety honest ones, and the verdict (`pick` / `neutral` / `avoid`) is mechanical. The `avoid` list is the accumulated forbidden zone.

## Where Dream went

Dream rewrote resident memory in place, which let a summary outlive the quotes behind it. It is disabled by default; claims now go to the evidence ledger, where confidence is recomputed from marks instead of being edited into a document. See [`memory.md`](./memory.md).
