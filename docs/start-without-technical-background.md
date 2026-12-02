# Start Without Technical Background

This walkthrough is for people who have not used a terminal, API key, or config file before. The goal is simple: get your first reply from nanobot in a web browser. You do not need to edit any code or config files by hand.

## What You Will Need

- A Windows, macOS, or Linux computer.
- Python 3.11 or newer.
- An AI model service (such as OpenRouter, OpenAI, Anthropic, or a local model like Ollama) and its login or API key.

> [!CAUTION]
> Treat an API key like a password. Never paste it into screenshots, chats, or public support requests.

## A Few Useful Words

| Word | What it means |
|---|---|
| Terminal | A text window where you paste a command and press Enter |
| Command | One line of instructions you run in the terminal |
| Provider | The AI service (or local app like Ollama) that runs the model |
| Model ID | The exact model name your provider expects |
| API key | A secret key that lets nanobot connect to your provider |

## 1. Install Python

If you do not already have Python 3.11 or newer, download it from [python.org](https://www.python.org/downloads/). On Windows, check the box labeled **Add python.exe to PATH** during installation so your terminal can find Python automatically.

Open your terminal:

| System | How to open |
|---|---|
| Windows | Press `Win`, type `PowerShell`, and open **Windows PowerShell** |
| macOS | Press `Command+Space`, type `Terminal`, and press Enter |
| Linux | Open your app menu and search for **Terminal** |

Type this command and press Enter:

```bash
python --version
```

You should see something like `Python 3.12.x` (any version `3.11` or higher works). If you get an error saying `python` is not recognized, close and reopen the terminal, or try `python3 --version` (macOS/Linux) or `py --version` (Windows).

## 2. Prepare Your Model Details

Having a regular chat website subscription (like ChatGPT Plus or Claude Pro) does not automatically give you API access. Before continuing, make sure you have an AI provider ready.

If you do not have a provider yet, [OpenRouter](https://openrouter.ai/) is a simple starting point (any supported provider works):

1. Create an account at [OpenRouter](https://openrouter.ai/).
2. Open [API Keys](https://openrouter.ai/settings/keys) and create a key. Keep it somewhere private for Step 4.
3. Pick a model from the [model catalog](https://openrouter.ai/models) and copy its model ID. Pick a model that supports tools (often labeled **Tools**) if you want nanobot to read files or run actions for you.

If you prefer a model that runs locally on your own computer with no API key, see the [Ollama recipe](./provider-cookbook.md#recipe-ollama-local-model). If you are using a company-managed AI service, ask your administrator for the endpoint URL, key, and model ID.

Whatever provider you choose, make sure the **provider, key, and model ID all belong to the same service**.

## 3. Install nanobot

This fork is installed from its Git repository, not from the upstream one-line installer. You need `git` and [`uv`](https://docs.astral.sh/uv/). If `uv` is missing, install it first:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Then clone the repository and install it into a local virtual environment:

```bash
git clone https://github.com/JuliaHZhu/nanobot.git
cd nanobot
uv venv && uv pip install -e ".[dev]"
source .venv/bin/activate
```

The last line makes the `nanobot` command available in this terminal; run it again in any new terminal, or call `.venv/bin/nanobot` directly. Installation takes a few minutes the first time.

> [!TIP]
> `scripts/install.sh` inside the clone installs and starts the same fork, for people who prefer the scripted route. Neither route supports Windows PowerShell one-liners; on Windows use `uv` and the same three commands in the clone.

## 4. Configure Your Model

Run the terminal wizard and follow its prompts:

```bash
nanobot onboard --wizard
```

Choose your provider, paste its API key, and pick a model. The wizard writes `~/.nanobot/config.json`.

## 5. Get the First Reply

Send a first message from the terminal:

Type this in the chat box and send it:

```text
Hello!
```

Any normal reply means nanobot is set up and working. By default, nanobot only runs locally on your computer and cannot be reached by other devices on your network.

## 6. Add One Thing at a Time

Now that nanobot replies, ask it in chat to guide your next goal—for example: *"Help me connect Telegram and allow only my account."*

| What you want to do | Where to do it |
|---|---|
| Change your AI model or add a provider | `nanobot onboard --wizard`, or `~/.nanobot/config.json` |
| Connect Telegram, Discord, Slack, Feishu, WeChat, or another chat app | the `channels` block in `~/.nanobot/config.json` (see [Chat Apps](./chat-apps.md) for platform steps) |
| Add tools, plugins, or MCP integrations | `nanobot plugins list`, or the `mcpServers` block |
| Set a reminder or recurring task | Ask nanobot in chat, then `nanobot cron list` |
| Work with files on your computer | [Your first file task](#your-first-file-task) below |

If a setting asks you to restart nanobot, run `nanobot gateway restart`.

## Your First File Task

1. Create a practice folder (for example `Documents/nanobot-practice`) and copy a short text file into it so your originals stay safe.
2. Start chat with that folder as the workspace: `nanobot agent --workspace ~/Documents/nanobot-practice`.
3. Send: *"Read notes.txt and write a short summary to summary.md in this folder."* (Replace `notes.txt` with your file's name.)

Open your practice folder—you should see a new `summary.md` file there.

> [!NOTE]
> Choosing a workspace folder sets where nanobot reads and writes files. Attaching a file only shares that file with the chat. Also, starting a new chat or choosing a different folder does not separate long-term memory—if you need completely separate memory (for example, for different clients), see [Multiple Instances](./multiple-instances.md).

## Open nanobot Later

Whenever you want to chat again, run:

```bash
nanobot agent
```

With the official installer, nanobot stays running in the background. You can check or stop it anytime with `nanobot gateway status`, `nanobot gateway restart`, or `nanobot gateway stop`.

## If Something Fails

Run these commands one by one to narrow down the issue:

```bash
nanobot --version
nanobot status
nanobot agent -m "Hello!"
```

| What you see | What to check |
|---|---|
| `nanobot: command not found` | Reuse the full command printed by the installer |
| `401`, unauthorized, or invalid API key | Check that the key is complete, active, and belongs to the selected provider |
| Model not found | Double-check the spelling of the model ID and confirm your account can use it |
| Browser does not open | Copy the complete login link from the terminal (including everything after `#`) |
| Browser opens, but messages fail | Run `nanobot agent -m "Hello!"` to check whether the problem is the model or the browser |
| Saved a setting, but nothing changed | Restart nanobot so the new setting takes effect |

If you ask for help, share your operating system, `nanobot --version`, `nanobot status`, and the exact error—with all API keys, tokens, and passwords removed. For step-by-step diagnosis, see [Troubleshooting](./troubleshooting.md).
