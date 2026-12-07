#!/usr/bin/env bash
# 回归冒烟测试：全项目共用库的读 / 写 / 重建链路，全程在临时目录，不碰真库。
# 覆盖：overview / count / arrows / gate / plan / a-sheet --check / b-report / build
#       + 写路径（judge 一格）+ 方向无关（B×A 与 A×B 同格）+ 篡改检测（build --check）
# 用法：bash tests/run.sh
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/.." && pwd)"
cli="$root/bg/workbench.py"
KB="${BEE_KNOWLEDGE:-$HOME/bg-library}"
PROJECTS="${PROJECTS:-demo}"   # 逗号分隔；默认示例项目
LIB="$KB/measurement/bundle-graph"
PY="${PY:-python3}"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

fail() { echo "FAIL: $*"; exit 1; }

[ -d "$LIB" ] || fail "共用库不存在：$LIB"
mkdir -p "$tmp/lib" "$tmp/projects"
cp "$LIB"/nodes.jsonl "$LIB"/items.jsonl "$LIB"/edges.jsonl "$LIB"/judgments.csv "$tmp/lib"/

for p in ${PROJECTS//,/ }; do
  src="$KB/projects/$p/measurement/bundle-graph"
  dst="$tmp/projects/$p/measurement/bundle-graph"
  mkdir -p "$dst"
  cp "$src"/model.json "$src"/spec.json "$src"/scope.json "$dst"/
  printf '%s' '../../../../lib' > "$dst"/LIBROOT
done

q() { "$PY" "$cli" --project "$tmp/projects/$1/measurement" "${@:2}"; }

echo "[1/6] 只读命令"
for p in ${PROJECTS//,/ }; do
  q "$p" count        >/dev/null || fail "$p count"
  q "$p" arrows       >/dev/null || fail "$p arrows"
  q "$p" gate         >/dev/null || fail "$p gate"
  q "$p" plan         >/dev/null || fail "$p plan"
  q "$p" a-sheet --check >/dev/null || fail "$p a-sheet --check"
  q "$p" b-report     >/dev/null || fail "$p b-report"
done

echo "[2/6] 数字与真库一致"
for p in ${PROJECTS//,/ }; do
  a="$("$PY" "$cli" --project "$p" arrows | awk '/^合计/{print $2, $3}')"
  b="$(q "$p" arrows | awk '/^合计/{print $2, $3}')"
  [ "$a" = "$b" ] || fail "$p 边数/格数与真库不一致：真库[$a] 副本[$b]"
done

echo "[3/6] 写路径：judge 回写一格"
FIRST="${PROJECTS%%,*}"
pair="$("$PY" - "$tmp/lib/nodes.jsonl" <<'EOS'
import json, sys
ids = [json.loads(l)["id"] for l in open(sys.argv[1]) if l.strip()][:2]
print("::".join(sorted(ids)))
EOS
)"
q "$FIRST" walk --pair "$pair" >/dev/null || fail "walk $pair"
sheet="$tmp/projects/$FIRST/measurement/bundle-wiki/judge/${pair/::/__}.csv"
[ -s "$sheet" ] || fail "walk 未生成工作表"
"$PY" - "$sheet" <<'PY'
import csv, sys
p = sys.argv[1]
rows = list(csv.DictReader(open(p, encoding="utf-8")))
for r in rows:
    r["verdict"] = "link"
with open(p, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader(); w.writerows(rows)
PY
q "$FIRST" judge --file "$sheet" --no-build >/dev/null || fail "judge --file"
"$PY" - "$tmp/lib/judgments.csv" "$pair" <<'PY'
import csv, sys
lib, pair = sys.argv[1], sys.argv[2]
a, b = pair.split("::")
rows = [r for r in csv.DictReader(open(lib, encoding="utf-8"))
        if r["a"] == a and r["b"] == b]
assert rows, "判读库里找不到这条边"
assert all(r["verdict"] == "link" for r in rows), rows[:2]
print(f"OK: 回写 {len(rows)} 格")
PY

echo "[4/6] 方向无关：B×A 与 A×B 同格"
"$PY" - "$tmp/lib" <<'PY'
import csv, sys
lib = sys.argv[1]
pairs = set()
for r in csv.DictReader(open(lib + "/judgments.csv")):
    pairs.add((r["a"], r["b"], r["i"], r["j"]))
bad = [p for p in pairs if (p[1], p[0], p[3], p[2]) in pairs]
rows = list(csv.DictReader(open(lib + "/judgments.csv")))
for r in rows:
    assert r["a"] < r["b"], r
print(f"OK: {len(rows)} 行，a<b 全成立")
PY

echo "[5/6] 视图重建"
q "$FIRST" build >/dev/null || fail "build"
for f in home.md manifest.yaml moderators.md; do
  [ -s "$tmp/projects/$FIRST/measurement/bundle-wiki/$f" ] || fail "缺 $f"
done
q "$FIRST" brief >/dev/null || fail "brief"
[ -s "$tmp/projects/$FIRST/measurement/bundle-wiki/brief.md" ] || fail "缺 brief.md"
[ -n "$(ls -A "$tmp/projects/$FIRST/measurement/bundle-wiki/edges")" ] || fail "edges/ 为空"

echo "[6/6] 结构校验：重复键必须报错"
cp "$tmp/lib/edges.jsonl" "$tmp/edges.bak"
"$PY" - "$tmp/lib/edges.jsonl" <<'PY'
import sys, pathlib
p = pathlib.Path(sys.argv[1])
lines = p.read_text(encoding="utf-8").splitlines()
p.write_text("\n".join(lines + [lines[0]]) + "\n", encoding="utf-8")
PY
if q "$FIRST" build --check >/dev/null 2>&1; then
  fail "重复键未被 build --check 拦下"
fi
cp "$tmp/edges.bak" "$tmp/lib/edges.jsonl"
q "$FIRST" build --check >/dev/null || fail "恢复后 --check 仍报错"

echo "OK: 多项目只读链路 / 写回路 / 方向无关 / 重建 / 结构校验（真库未被触碰）"
