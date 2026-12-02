# Concepts

This page explains how nanobot's main pieces fit together in plain language, so you can configure models, workspaces, memory, and automations with confidence.

For source-code structure and contributor details, see [Architecture](./architecture.md).

## Main Building Blocks

```mermaid
flowchart LR
    U["Terminal / Chat Apps"] --> G["Gateway"]
    G --> A["Agent"]
    A --> P["AI Provider"]
    A --> T["Tools (Files, Shell, Web, MCP)"]
    A --> M["Workspace & Memory"]
```

| Part | What it does |
|---|---|
| Agent | Reads your message and conversation context, runs enabled tools when needed, and writes the reply |
| Providers | AI services or local servers (OpenRouter, Anthropic, OpenAI, Bedrock, Ollama, vLLM, and more) |
| Channels | Ways to talk to nanobot: terminal (CLI), Telegram, Discord, Slack, Feishu, WeChat, Email, Mattermost, Linear, and others |
| Tools | Capabilities the agent can use, such as files, shell commands, web search, MCP servers, image generation, automations, and subagents |
| Memory | Saved conversation history and long-term workspace notes that carry context forward |
| Gateway | The background service that keeps chat apps and automations running |

To send a single test message, run `nanobot agent -m "Hello!"`. For everyday use with chat apps or scheduled tasks, nanobot runs the gateway in the background.

## Config vs Workspace

By default, everything lives under `~/.nanobot/`:

| Path | What it stores |
|---|---|
| `~/.nanobot/config.json` | Settings: providers, model presets, channels, tools, and security options |
| `~/.nanobot/workspace/` | Agent state: long-term memory, skills, `HEARTBEAT.md`, automations, and generated files |
| `~/.nanobot/sessions/` | Saved conversation history (stored separately from the workspace) |

The **config file** controls what nanobot is allowed to use. The **workspace** holds the agent's durable state. You can point commands at a different config or workspace with `--config` and `--workspace` (or `--home`; see [Multiple Instances](./multiple-instances.md)).

## Entry Points: CLI and Gateway

| Entry point | Command | Best for |
|---|---|---|
| One-shot CLI | `nanobot agent -m "..."` | Quick checks, scripts, and troubleshooting |
| Interactive CLI | `nanobot` (or `nanobot agent`) | Terminal chat with saved session history |
| Gateway | `nanobot gateway` | Headless servers, chat apps, and background automations |

The WebSocket channel listens on port `8765` when configured. The gateway health check runs on port `18790`.

## Providers and Model Presets

Configure your providers and models in `~/.nanobot/config.json`, or run `nanobot onboard --wizard` and answer the prompts. Then pick a preset in the chat.

A **model preset** pairs a provider with a model ID (and optional settings). Pinning the provider explicitly inside each preset is the easiest way to avoid setup mistakes. OAuth providers (such as OpenAI Codex, xAI Grok, and GitHub Copilot) require signing in first and selecting that provider in your preset.

<details>
<summary>Manual configuration example</summary>

```json
{
  "modelPresets": {
    "primary": {
      "provider": "openrouter",
      "model": "anthropic/claude-opus-4.5"
    }
  },
  "agents": {
    "defaults": {
      "modelPreset": "primary"
    }
  }
}
```

</details>

See [Providers and Models](./providers.md) and the [Provider Cookbook](./provider-cookbook.md) for provider-specific setup.

## Sessions, Memory, and Dream

nanobot separates short-term chat history from long-term memory:

- **Sessions** keep the messages of each conversation. By default, each terminal session and each chat-app thread has its own session.
- **Long-term memory** lives in your agent workspace (`SOUL.md`, `USER.md`, `memory/MEMORY.md`, and optional `memory/wiki/` pages).
- **Dream** is a periodic background job that reviews summarized conversations and updates your long-term memory so important preferences and facts carry across topics.

See [Memory](./memory.md) for how memory works and how to inspect or restore it.

## Apps, Plugins, and Skills

You can extend nanobot with plugins, skills, and MCP servers:

| Concept | What it does |
|---|---|
| Agent Plugin | An installable package that bundles skills, MCP servers, or both |
| Skill | Reusable instructions loaded when relevant or invoked with `$skill-name` |
| MCP server | External tools exposed to the agent over Model Context Protocol |
| CLI App | A local command-line tool adapter |

Manage them from the terminal with `nanobot plugins list`.

## Tools and Safety

nanobot includes built-in tools for files, shell commands, web search/fetch, image generation, automations, and subagents, plus any tools added through plugins.

- For chat apps, use pairing or `allowFrom` allowlists so only people you approve can talk to your bot.
- For tighter restrictions, sandboxing, and network rules, see [Configuration: Security](./configuration.md#security).

## Subagents

nanobot can delegate parts of a complex request to subagents while staying responsible for your final answer. Inside the same conversation, you can ask it to check progress, send follow-up instructions, wait for results, or cancel a specific subtask.

- Background subtasks report back to the conversation that started them.
- `/stop` stops the current session and its subagents without affecting other sessions (it does not undo file changes already made).
- Subagents belong to their parent conversation: deleting that conversation stops and removes them, and forking does not copy them.
- If the gateway restarts while a subtask is running, unfinished subtasks are marked interrupted with any partial results saved; ask nanobot to start a new task if you want to continue.

## Automations and Background Jobs

While the gateway is running, nanobot can act on its own in three ways:

- **Scheduled automations:** Tasks you ask nanobot to run at a specific time or on a schedule, replying back in the same chat.
- **Local triggers:** Created with `/trigger <name>` so a local script or webhook can wake nanobot in that chat with `nanobot trigger <id> "<message>"`.
- **Heartbeat:** A quiet periodic check driven by `<workspace>/HEARTBEAT.md` that only messages you when something needs attention.

See [Automations](./automations.md) for the full guide.

## Where to Go Next

| Need | Read |
|---|---|
| First working install | [Install and Quick Start](./quick-start.md) |
| Provider and model setup | [Providers and Models](./providers.md) |
| Chat app setup | [Chat Apps](./chat-apps.md) |
| Complete config reference | [Configuration](./configuration.md) |
| Runtime debugging | [Troubleshooting](./troubleshooting.md) |
