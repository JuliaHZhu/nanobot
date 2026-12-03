#!/usr/bin/env bash
# Run this checkout against its own instance home, never ~/.nanobot.
# Everything (config, workspace, sessions, cron) lands in .dev-home/.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
home="${NANOBOT_DEV_HOME:-$root/.dev-home}"

bin="$root/.venv/bin/nanobot"
if [[ -x "$bin" ]]; then
  exec "$bin" --home "$home" "$@"
fi

exec python3 -c 'from nanobot.cli.entry import main; main()' --home "$home" "$@"
