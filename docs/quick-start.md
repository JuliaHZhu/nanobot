# Install and Quick Start

Get your first reply from nanobot in a few minutes. Skip chat apps, MCP servers, and deployment until this basic setup works.

If terminals, Python, or API keys are new to you, start with the [beginner walkthrough](./start-without-technical-background.md) instead.

## What You Need

- Python 3.11 or newer.
- Access to a supported AI provider, company endpoint, or local model server (such as Ollama).
- The API key (or sign-in) and model ID for that service.

## Install from Source

This fork is not published to PyPI. Clone it and install it into its own environment:

```bash
git clone https://github.com/JuliaHZhu/nanobot.git
cd nanobot
uv venv && uv pip install -e ".[dev]"
```

No Node, bun, or Rust toolchain is needed: the WebUI and the TUI were removed from this fork.

## Set Up a Provider

```bash
nanobot onboard
nanobot config set providers.deepseek.apiKey sk-...
nanobot config set channels.feishu.appId cli_...
nanobot config set channels.feishu.appSecret ...
```

`onboard` writes a minimal `~/.nanobot/config.json` (DeepSeek + Feishu only) and creates the workspace. `nanobot onboard --wizard` still exists if you want prompts. To inspect or change any value later, use `nanobot config show|get|set|unset|edit`; every write is validated against the schema.

If you prefer to edit the file yourself, follow [Providers](./providers.md) and see [configuration.md](./configuration.md) for every key.

## Get Your First Reply

```bash
nanobot agent -m "Hello!"
```

Any normal reply confirms that your config, provider, and workspace are working. Keep chatting in the terminal with:

```bash
nanobot agent
```

## Run in the Background

`nanobot agent` is a foreground chat. To keep chat channels, cron, heartbeat, and Dream running, start the gateway:

```bash
nanobot gateway --background
nanobot status
```

Logs and health are exposed on the gateway port (`18790` by default); the WebSocket channel listens on `8765` when it is configured.

To stop the gateway, run `nanobot gateway --help` for the process commands or kill the background process it reports.

## Connect a Chat App

Channels are configured in `~/.nanobot/config.json` and started by the gateway. Pick one:

- [Telegram](./chat-apps.md#telegram)
- [Discord](./chat-apps.md#discord)
- [Slack](./chat-apps.md#slack)
- [Feishu / Lark](./chat-apps.md#feishu--lark)
- [WebSocket](./websocket.md) for a custom client

After editing the config, restart the gateway and check the connection:

```bash
nanobot gateway --background
nanobot channels status
```

## Pick a Workspace

The workspace holds sessions, memory, skills, and files the agent can read. The default is `~/.nanobot/workspace`; override it per run or per config:

```bash
nanobot agent --workspace /path/to/project
```

See [concepts.md](./concepts.md) for what lives where.

## Troubleshooting

Change one thing at a time. Start with:

```bash
nanobot --version
nanobot status
nanobot agent -m "Hello!"
```

| Symptom | First check |
|---|---|
| `nanobot: command not found` | Activate the environment where you installed it: `source .venv/bin/activate` |
| JSON parse error | Check commas and braces; remember that doc examples are snippets to merge |
| `401` or invalid API key | Confirm the key belongs to the selected provider and has no extra spaces |
| Model not found | Use a model ID available to your account on the selected provider |
| Gateway does not stay up | Run `nanobot gateway --foreground` and read the first error it prints |
| A chat app does not answer | Run `nanobot channels status`, then check the channel block in `config.json` |

Continue with [Troubleshooting](./troubleshooting.md) if the cause is still unclear.
