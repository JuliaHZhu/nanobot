#!/usr/bin/env bash
# 用纯假数据建一套可翻看的示例库，落在 examples/demo-lib/（gitignore）。
# 跑完可以自己改 examples/demo-lib/projects/demo/measurement/bundle-wiki/ 里的东西。
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
out="$root/examples/demo-lib"
rm -rf "$out"
OUT="$out" bash "$root/tests/demo_ab.sh"
echo
echo "示例库：$out"
echo "  视图首页  $out/projects/demo/measurement/bundle-wiki/home.md"
echo "  判读台账  $out/measurement/bundle-graph/judgments.csv"
echo "  边卡      $out/projects/demo/measurement/bundle-wiki/edges/"
