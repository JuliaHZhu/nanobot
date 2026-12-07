#!/usr/bin/env bash
# 假数据全链路测试：变量 A × 变量 B，题面全假，不碰任何真库。
# 覆盖：建库 → 查 → 判读 → A 轨挂证据 → 重建视图 → 交付包。
# 用法：bash tests/demo_ab.sh            跑完删临时目录
#       KEEP=1 bash tests/demo_ab.sh     保留临时目录，自己翻
#       OUT=./demo-lib bash tests/demo_ab.sh   把假库建在指定目录（examples/build_demo.sh 用的就是这个）
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
PY="${PY:-python3}"
VP="${VP:-$PY}"   # 想测 Excel 导出就指向一个装了 openpyxl 的解释器；不装就只写 CSV
tmp="${OUT:-$(mktemp -d)}"
cleanup() { if [ -n "${OUT:-}" ] || [ "${KEEP:-0}" = "1" ]; then echo "保留：$tmp"; else rm -rf "$tmp"; fi; }
trap cleanup EXIT
export BEE_KNOWLEDGE="$tmp"

fail() { echo "FAIL: $*"; exit 1; }
has()  { grep -q -- "$2" <<<"$1" || fail "$3（缺：$2）"; }

# ---------- 1. 造假数据（变量 A 3 题 / 变量 B 4 题） ----------
mkdir -p "$tmp/sources/scales/registry" "$tmp/sources/registry" \
         "$tmp/measurement/bundle-graph" "$tmp/projects/demo/measurement/bundle-graph"
"$PY" - "$tmp" <<'EOF'
import json, pathlib, sys
r = pathlib.Path(sys.argv[1])

def items(vid, n, code):
    return [{"scale_version_id": vid, "item_id": f"{vid}-i{i:02d}",
             "text": f"{code} 第 {i} 句假题面（作者自造，仅用于测试）",
             "source": {"cite_key": "fake2026", "anchor": {"page": 1, "para": i}},
             "notes": "", "evidence_status": "verbatim"} for i in range(1, n + 1)]

rows = items("A-fake-3", 3, "A") + items("B-fake-4", 4, "B")
(r / "sources/scales/registry/items.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))
(r / "sources/scales/registry/scale-versions.json").write_text(json.dumps([
    {"version_id": "A-fake-3", "construct_id": "A", "label": "变量A 3 题", "item_count": 3},
    {"version_id": "B-fake-4", "construct_id": "B", "label": "变量B 4 题", "item_count": 4}],
    ensure_ascii=False, indent=1))
(r / "sources/scales/registry/constructs.json").write_text(json.dumps(
    [{"code": "A", "name": "变量A"}, {"code": "B", "name": "变量B"}], ensure_ascii=False, indent=1))
(r / "sources/scales/registry/evidence.json").write_text("[]\n")
(r / "sources/registry/sources.json").write_text(json.dumps([{
    "cite_key": "fake2026",
    "citation": {"full": "Fake, A. (2026). A fake paper for testing. Journal of Nothing, 1(1), 1-2."},
    "doi": "10.0000/fake.2026"}], ensure_ascii=False, indent=1))

proj = r / "projects/demo/measurement/bundle-graph"
(proj / "spec.json").write_text(json.dumps({"constructs": [
    {"code": "A", "version": "A-fake-3", "status": "in_use", "source": "假来源 A", "level": "organization"},
    {"code": "B", "version": "B-fake-4", "status": "in_use", "source": "假来源 B", "level": "organization"}]},
    ensure_ascii=False, indent=1))
(proj / "model.json").write_text(json.dumps(
    {"arrows": {"A-B": "H1"}, "antecedents": ["A"], "moderators": [], "note": "假模型：A → B"},
    ensure_ascii=False, indent=1))
(proj / "scope.json").write_text(json.dumps({"versions": ["A-fake-3", "B-fake-4"]}, ensure_ascii=False, indent=1))
(proj / "LIBROOT").write_text("../../../../measurement/bundle-graph")
EOF

# ---------- 2. 建库 ----------
out=$("$PY" "$root/bg/init_lib.py" init --dir "$tmp/measurement/bundle-graph" \
        --spec "$tmp/projects/demo/measurement/bundle-graph/spec.json" 2>&1)
has "$out" "nodes=2" "init 建库"
has "$out" "items=7" "init 题项"
has "$out" "edges+=3" "init 骨架边"

# ---------- 3. 查 ----------
out=$("$root/bin/bgq" --project demo count);  has "$out" "12 格"  "count 格数 = 3×4"
out=$("$root/bin/bgq" --project demo gate);   has "$out" "P0 缺项 0" "gate P0 必须为 0"
out=$("$root/bin/bgq" --project demo arrows); has "$out" "A-B"     "arrows 认得 A-B"

# ---------- 4. B 轨：开台账 → 填 → 入库 ----------
"$root/bin/bgb" --project demo plan --write >/dev/null || fail "plan --write"
out=$("$root/bin/bgb" --project demo walk --a A-fake-3 --b B-fake-4)
has "$out" "判：" "walk 出台账"
ledger="$tmp/projects/demo/measurement/bundle-wiki/judge/A-fake-3__B-fake-4.csv"
"$PY" - "$ledger" <<'EOF'
import csv, pathlib, sys
p = pathlib.Path(sys.argv[1])
rows = list(csv.DictReader(p.open())); hdr = list(rows[0])
for n, r in enumerate(rows):
    r["verdict"] = ["link", "none", "same"][n % 3]
    r["pred"] = ["+2", "0", ""][n % 3]
    r["note"] = "测试"
with p.open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=hdr); w.writeheader(); w.writerows(rows)
EOF
out=$("$root/bin/bgb" --project demo judge --file "$ledger")
has "$out" "12/12" "judge 12 格全部入库"

# 判读库必须落在共用库，不许落进视图目录（2026-12-04 修过的坑）
[ -f "$tmp/measurement/bundle-graph/judgments.csv" ] || fail "judgments.csv 没写进库"
[ -f "$tmp/projects/demo/measurement/bundle-wiki/judgments.csv" ] && fail "judgments.csv 写进了视图目录"

out=$("$root/bin/bgb" --project demo b-report)
has "$out" "已判 12" "b-report 读到 12 格"

# ---------- 5. A 轨：出表 → 挂一条 tier1 ----------
out=$("$root/bin/bga" --project demo a-sheet)
has "$out" "1 条边" "a-sheet 出表"
out=$("$root/bin/bga" --project demo add-edge --a A-fake-3 --b B-fake-4 \
        --tier 1 --study fake2026 --r 0.55 --dir + --no-build)
has "$out" "tier=1" "add-edge 挂证据"
# 挂库之后表里才会出现这一行（a-sheet 从 edges.evidence[] 回流）
"$root/bin/bga" --project demo a-sheet >/dev/null || fail "a-sheet 回流"
out=$("$root/bin/bga" --project demo a-sheet --check)
has "$out" "tier1 1" "a-sheet --check 认这条 tier1"

# ---------- 6. 视图与交付 ----------
out=$("$root/bin/bgk" --project demo build)
has "$out" "nodes" "build 重建视图"
[ -f "$tmp/projects/demo/measurement/bundle-wiki/edges/A-fake-3__B-fake-4.md" ] || fail "build 没出边卡"

if "$VP" -c "import openpyxl" 2>/dev/null; then
  out=$("$VP" "$root/bin/bgb" --project demo export 2>&1);  has "$out" "xlsx" "export 出 Excel"
  out=$("$VP" "$root/bin/bga" --project demo pack 2>&1);    has "$out" "zip"  "pack 出交付包"
else
  echo "[skip] 没有 openpyxl，export / pack 的 Excel 部分跳过"
fi

out=$("$root/bin/bgq" --project demo versions); has "$out" "已入图 2" "versions 盘点"
out=$("$root/bin/bga" --project demo ingest-study --list); has "$out" "研究" "ingest-study --list"
out=$("$root/bin/bgb" --project demo seed);      has "$out" "库"      "seed 回收"

out=$("$root/bin/bgq" --project demo brief 2>&1); has "$out" "brief" "brief"
out=$("$root/bin/bgq" overview);                  has "$out" "demo"  "overview 列出 demo"

# ---------- 7. 白名单 ----------
"$root/bin/bgq" judge --pair A::B >/dev/null 2>&1 && fail "bgq 应拒绝 judge" || true

echo "OK：假数据全链路通（变量 A × 变量 B，12 格判完，view: $tmp）"
