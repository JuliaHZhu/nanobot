#!/usr/bin/env bash
# 增量归档用户原话（gateway.log 中 `Processing message from feishu:ou_<id>: 原话`）。
# 幂等：以已归档最大时间戳为水位。实现见 archive_user_inputs.py。
set -euo pipefail
exec python3 "$(dirname "$0")/archive_user_inputs.py" "$@"
