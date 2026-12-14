---
name: org-ai-scan
description: 「组织 × AI」前沿文献扫描。扫 arXiv 近 N 天的 cs.MA / cs.AI / cs.CL / cs.CY / econ.GN，抓 LLM 智能体模拟组织、团队、层级、协调、治理的论文，去重、粗排、出一期中文简报。当用户说「扫一下这周的」「有什么新论文」「文献扫描」「出周报」「这条线现在谁在做」「追踪领域方向」时激活。也可用 landscape 模式补扫存量，建威胁清单。
---

# org-ai-scan

## 1. 什么时候用

用：

- 用户说「扫一下」「有什么新的」「出周报」「这周的文献」。
- 用户问「这条线现在谁在做」「有没有人在做我的题」——这时跑 landscape 模式，不跑 weekly。
- 用户问的是「人」这一层（人格、出身与成长史、人际摩擦、关系、情绪累积、微观决策）——跑 micro 模式，不跑 weekly。
- 要写综述、要报导师、要判断课题是否有前人占位。

不用：

- 找某一篇具体论文的原文（直接抓 arXiv abstract 页或 PDF）。
- 需要正文级别的逐字引用（本 skill 只到摘要层，构念定义句必须回 PDF 原页）。
- 期刊与会议 proceedings（本 skill 只自动覆盖 arXiv；期刊走 Scopus）——见 1.1。

### 1.1 信源边界（2026-12-06 老大定）

**只用两个：arXiv + Scopus。**

| 源 | 怎么接 | 现状 |
|---|---|---|
| arXiv | `scan.py` 自动扫 cs.MA / cs.CY / econ.GN + 三条关键词 | 已跑通 |
| Scopus | ① 有 API key：`export ELSEVIER_API_KEY=...`；② 没 key：网页检索 → Export → CSV，存 `scans/scopus-<日期>.csv` | 没 key、没导出文件，只有壳 |

**不用**：OpenAlex、Semantic Scholar、Google Scholar、DBLP、Hugging Face Papers、Papers with Code。
Crossref 不是检索源，只用于核 DOI 与把参考文献解析成 DOI。

Scopus CSV 读法（拿到文件后）：按列名取 `Title` / `Authors` / `Year` / `DOI` / `Source title` / `Abstract`，转成与 `candidates.tsv` 同样的字段，再走同一套判层标准。不要按列位置读，Scopus 导出列序会变。

## 2. 谁来做

我在对话里做。cron `48a3dafd`（每周一 09:00 Asia/Shanghai）跑的是短链：扫描 → 去重 → 只交 3 篇以内候选（每篇一行）→ 追加 seen_ids。**cron 不写 report.md、不下 PDF、不接 citation 图**（2026-12-06 老大定：「只用得上几篇，用不着看那么多」）。旧的长链 message 备份在 `scans/cron_weekly_message_backup_2026-12-06.txt`。

分层判读由 agent 读摘要后手写，脚本给不出 A/B 层结论。cron 里的 message 已经把七步写死，改行为要改 message，不是改本文。

## 3. 具体动作

### 3.1 每周主任务

```bash
cd ~/.nanobot/workspace
python3 skills/org-ai-scan/scripts/scan.py --mode weekly --days 7 \
  --out ~/.nanobot/workspace/scans/$(date +%F)
```

约 30 秒。会依次请求：3 条关键词式（每条约 180 篇命中）、cs.MA / cs.CY / econ.GN 三个分类全量。每条请求间隔 3 秒（arXiv 礼貌限制，写在脚本里，不要手动并发）。

顶层结果看三行，缺一说明跑坏了：

```
[kw:llm_x_org] reported=180 fetched=180 new=180
[cat:cs.MA] reported=63 fetched=63 new=44
[done] scanned=308 kept=192 A=2 B=84 C?=106
```

`reported=0` 说明查询语法被 arXiv 判失败了，不是这周没论文。

### 3.2 判读（这一步是人工的，不许省）

1. 打开 `~/.nanobot/workspace/scans/<日期>/candidates.tsv`，先按标题砍。经验值：一周 300 篇里 200 篇是 AI 系统工程（机器人、视觉、芯片、检索），与组织无关。
2. 剩下的取摘要，批量抓：

```bash
cd ~/.nanobot/workspace/scans
python3 - <<'EOF' > deep_dive.txt
import urllib.request, xml.etree.ElementTree as ET
NS={'a':'http://www.w3.org/2005/Atom'}
ids=["2612.04464","2612.03791"]   # ← 换成上一步留下的 id
url="https://export.arxiv.org/api/query?id_list="+",".join(ids)+"&max_results=60"
req=urllib.request.Request(url,headers={'User-Agent':'org-ai-scan/2.0'})
root=ET.fromstring(urllib.request.urlopen(req,timeout=60).read())
for e in root.findall('a:entry',NS):
    i=e.findtext('a:id','',NS).rsplit('/',1)[-1]
    print(f"\n=== {i} | {e.findtext('a:published','',NS)[:10]} | {e.find('{http://arxiv.org/schemas/atom}primary_category').get('term')}")
    print(' '.join(e.findtext('a:title','',NS).split()))
    print(' '.join(e.findtext('a:summary','',NS).split()))
EOF
```

3. 逐篇判层。判据见第 5 节。
4. 写 `~/.nanobot/workspace/scans/<日期>/report.md`，八节固定：概览 / A 层详解 / B 层速览 / 值得警惕 / 值得借鉴 / 空位 / ID 列表 / 粗筛偏差说明。

### 3.3 存量补扫（每月一次，或用户问「谁在做」时）
```bash
cd ~/.nanobot/workspace
python3 skills/org-ai-scan/scripts/scan.py --mode landscape --days 540 \
  --out ~/.nanobot/workspace/scans/landscape-$(date +%F) --max-per-query 250
```

约 45 秒，扫 1500 篇，去重后 800 左右。按主题词查，`sortBy=relevance`。

**不要直接读 candidates.tsv，噪声太大。** 按主题筛：

```bash
cd ~/.nanobot/workspace/scans/landscape-2026-12-05
python3 - <<'EOF'
import json
d=json.load(open('candidates.json'))
its=[r for r in d['items'] if 'org_sim' in r['themes']]   # 最精准的一批
its.sort(key=lambda r:r['published'],reverse=True)
for r in its:
    print(f"{r['published'][:10]} {r['arxiv_id']} {r['primary_category']:9s} {r['title'][:105]}")
EOF
```

`org_sim` 主题是精确短语查询（simulated firm / organization simulation / AI workforce / silicon samplers 等），命中约 50–70 篇，这批就是「谁在做我的题」的全部候选。

### 3.4 去重

每期报告末尾的 ID 列表就是下一期的排除集。人工比对即可（一期 20 个 ID 左右，不做自动化）。同一篇 arXiv 初稿与会议正式版按 arXiv ID 去重，正式版信息补在 `journal_ref` 字段。

### 3.5 micro 模式：「人」这一层的存量

用于沙盒 person 模型找文献：人格、出身与成长史、人际摩擦、关系状态、情绪累积、微观决策、多人互动。不查组织层，与 weekly / landscape 互不替代。

```bash
cd ~/.nanobot/workspace
python3 skills/org-ai-scan/scripts/scan.py --mode micro --days 1095 \
  --out ~/.nanobot/workspace/scans/micro-$(date +%F) --max-per-query 120
```

- 七条主题式，每条都与 AI 关键词求交，窗口默认三年。约 40 秒，去重后 700 到 800 篇。
- 粗排用 `score_micro`：不奖励组织词，奖励「人 + 模拟 + 多智能体」，并对非社科分类降权。
- `NOISE` 与 `OFFTOPIC_CATS` 同样生效，所以机器人、视觉域的论文仍会被压到 C。
- 产出与 weekly 同格式（candidates.json / candidates.tsv / query_log.json），没有 report.md；这一层不写周报，只出候选单给用户挑。

判据：`query_log.json` 里七条 `total_reported` 都要 > 0。已知坑：写裸 `abs:affect` 会匹配到 safety 里的 "affects"（12497 命中，全是噪声），裸 `abs:stress` 会匹配压测，已改成精确词。


## 4. 做到哪算完

1. `scans/<日期>/candidates.json`、`candidates.tsv`、`query_log.json` 三个文件在。
2. `scans/<日期>/report.md` 在，八节齐全，A 层每篇含六个字段：标题 / 作者机构 / 出处日期 / 一句话贡献 / 与沙盒的关系 / 威胁度。
3. 报告的 ID 列表与下一期去重用的清单一致。

## 5. 判据

| 层 | 定义 | 判据（读摘要后判，不看词） |
|---|---|---|
| A | 用 LLM / 生成式智能体研究组织现象：团队、层级、协调、治理、越轨、知识、决策权 | 有组织层观测量，不是只测单 agent 任务分 |
| B | 模拟效度与验证方法、多智能体评估、LLM 替代人类被试的方法论 | 方法本身可搬到我的流水线上 |
| C | 丢弃 | AI 系统工程、提示工程、纯应用、与组织无关的多智能体博弈 |

边界情况：

- **「AI 在组织里的采用」算不算 A？** 算 A，但单列，不要与「模拟组织」混。前者研究对象是真人组织，后者研究对象是 agent 组织。混了会误判威胁度。
- **只有标题相关、摘要无关** → 降 B 或丢，并在报告里注明「只到标题层」。
- **abstract 抓不到** → 标「未见」，不许拿标题推测贡献。
- **同一篇作者自评「不声称效果」** → 照抄这个声明，不升格成结论。例：Labtune 自己说「not a benchmark result」，报告里就不能写成「实验发现」。

## 6. 怎么验

```bash
d=~/.nanobot/workspace/scans/$(date +%F)
ls -la "$d"
grep -c '^### ' "$d/report.md"      # A 层篇数
grep -c '^| ' "$d/report.md"        # B 层表行数（含表头）
jq -r '.total_scanned, .kept' "$d/candidates.json"
```

`query_log.json` 里每条 `total_reported` 必须 > 0；有 0 的就是那条查询语法坏了，改 `WEEKLY_QUERIES` 或 `THEMES` 里对应的表达式。

## 7. 已知局限（写报告时要照实说）

1. 脚本粗筛精度差：一周 308 篇里脚本判 A=2，人工判 A=10。`coordination`、`team`、`governance` 在机器人域是高频词，污染严重。所以分层必须人工。
2. 只自动覆盖 arXiv。期刊与会议（Organization Science、ASQ、AMJ、CMOT、AAMAS、IC2S2 等）走 Scopus：有 key 就用 API，没 key 就人工导出 CSV。本 skill 不碰其他检索源。
3. arXiv API 单次 `max_results` 上限 2000，但要礼貌，别超 300。
4. `sortBy=relevance` 在 arXiv 上是粗排，landscape 模式只能当召回用，不能当排序用。

## 8. 检索式（改这里就改全部行为）

脚本里四个常量：

- `AI` / `ORG`：宽网的关键词，决定 weekly 第一条查询的召回。
- `THEMES`：landscape 模式的七条主题词，其中 `org_sim` 最精准（约 70 篇），`hierarchy` / `validity` 太宽（上万命中），只当召回。
- `WEEKLY_QUERIES`：weekly 三条。`org_simulation` 常只有 1–2 篇命中，不要以为坏了。
- `WEEKLY_CATS`：`cs.MA` / `cs.CY` / `econ.GN` 三周量在 60–80 篇，可扫全量。`cs.AI` 一周 1200 篇、`cs.CL` 470 篇，**不要加进去**。
- `MICRO_THEMES`：micro 模式的七条，`life_history` / `personality` / `friction` / `relationship_state` / `affect_accum` / `micro_decision` / `multi_party`。每条对应沙盒 person 模型的一个槽，改槽就改这里。

改完跑一次 `--days 3` 验证，看 `query_log.json` 里 `total_reported` 是否都大于 0。

## 9. 把扫到的论文接进本地 citation 图

### 9.1 先下载 PDF

```bash
mkdir -p ~/.nanobot/workspace/reading/<批次名> && cd ~/.nanobot/workspace/reading/<批次名>
for id in 2609.36739 1904.09267; do
  curl -sSL -m 90 -A 'Mozilla/5.0' -o "$id.pdf" "https://arxiv.org/pdf/$id"
  head -c4 "$id.pdf" | grep -q '%PDF' && echo "$id ok" || echo "$id FAIL"
done
```

判据：每个文件 `head -c4` 必须是 `%PDF`。HTML 错误页也会返回 200。

### 9.2 建 key 与 meta

cite_key 格式跟 library 一致：`第一作者姓小写 + 年份 + 短 slug`，例 `ghosh2026-frontier-autolab`、`lera2019-discrete-hierarchies`。
同名同年不同文时靠 slug 区分（`li2026-hume` 与 `li2026-relational-fidelity`）。

meta.json 按 arXiv id 建：

```json
{"2609.36739": {"title": "...", "authors": ["Bravish Ghosh"], "year": "2026", "comment": "17 pages"}}
```

一次拉全部：`https://export.arxiv.org/api/query?id_list=id1,id2&max_results=40`，取 Atom 的 `title` / `author/name` / `published[:4]`。

### 9.3 建边，两条路都要跑

```bash
~/nanobot/.venv/bin/python ~/.nanobot/workspace/skills/org-ai-scan/scripts/ingest_refs.py \
  --pdfs . --meta meta.json --keymap keymap.json \
  --db ~/.nanobot/workspace/citations/citations.sqlite3 \
  --out refs.jsonl
```

第二条路是 `refs_crossref.py`，全程 Crossref，不碰 OpenAlex（它的免费额度会 429，`referenced_works` 还是 W 号要二次转换）：

```bash
cd ~/.nanobot/workspace
~/nanobot/.venv/bin/python skills/org-ai-scan/scripts/refs_crossref.py \
  --ledger reading-log/reading-log.json \
  --db citations/citations.sqlite3 \
  --out reading-log/.work/crossref_refs.jsonl \
  --add-nodes --dry-run
```

两段式：

1. **本地标题匹配（零 API）**：把 registry 里 1424 条可用标题规范化后，去 PDF 的 References 区里找整串，命中即建边。先跑这段，零误配。
2. **Crossref 解析**：剩下的参考文献条目逐条 `works?query.bibliographic=`。命中要同时过三关：标题相似度 ≥ 0.60（`--min-score` 可调）、条目年份与记录年份差 ≤ 1、记录第一作者姓出现在条目文本里。拿到的 DOI 在 registry 里就建边，不在就 `--add-nodes` 建新节点。

去掍 `--dry-run` 才写库。第二次跑走 `reading-log/.work/crossref_cache.json`，几乎秒回。耗时参考：46 篇、1399 次查询、冷启动 28 分钟，暖缓存 5 秒。

两种输入都支持：`--ledger reading-log/reading-log.json`，或 `--pdfs <PDF 目录> --meta meta.json --keymap keymap.json`。后者文件名可以是 arXiv 编号（用 meta/keymap 查），也可以是已经入图的 cite_key（直接用）；两者都不是就 `[skip ]` 掉，不建悬空边。写边前还会再核一次：src 必须在 `sources` 里。

过滤规则：整本 proceedings、book、monograph、component、dataset 这类「容器」DOI 一律不用（典型如 `10.18653/v1/2025.naacl-long` 是 NAACL 整本，不是一篇文章）。

**为什么会有大量节点是新建的**：这 46 篇 CS 论文引的是 CS 文献，registry 里 1539 条主要是管理学。Crossref 解得出的 DOI，八成都不在库里，只能先建节点再连边。

### 9.4 写 JSONL 并 ingest

```json
{"key":"ghosh2026-frontier-autolab","doi":"10.48550/arxiv.2609.36739","title":"...","year":"2026","cited_by_count":0,"references":["march1991-exploration-exploitation-learning"],"fetched_at":"2026-12-06T00:00:00+00:00"}
```

```bash
nanobot citation ingest citation_nodes.jsonl
nanobot citation rank -n 12
```

硬规矩：`references` 里放**已存在的 key**。放不存在的 key 会造出悬空节点，图上看得见、rank 算不对。弱匹配（只靠姓氏+年）一律不写入，单存一个 `weak_edges.json` 等人工核。

### 9.5 判据与实测

- 判据一：`sources` 行数 = 原行数 + 新增篇数（本次 1486 → 1496）。
- 判据二：`edges` 行数增加量 = JSONL 里 `references` 的总长（本次 2208 → 2212）。
- 判据三：新增 key 不能与已有 key 撞车，撞了就换 slug。

**实测（2026-12-06，阅读台账 46 篇，Crossref 两段式）**：第一轮本地标题匹配 24 条边、Crossref 查 1399 次解析出 194 个 DOI（含重复），过滤容器 DOI 后剩 176 条边、170 个新节点，写入 194 条；第二轮新节点进了库，本地匹配又多出 56 条；第三轮 0 条。最终 `sources` 1539 → 1709，`edges` 2212 → 2462。旧路（PDF 抽 DOI）同一批只出 1 条。

**实测（2026-12-06，组织×AI Top10，PDF 抽 DOI 路）**：420 个被引作品只连上 4 条，占 1%。不是脚本坏，是这两条线（LLM 组织模拟 vs 组织行为学）几乎不互相引用。要在综述里搭桥，就得先把这个缺口写出来。

### 9.6 一个坑

`nanobot citation refresh` 只刷新**已在图里**且超期的节点，不会自动发现新论文。新论文必须自己建 node 再 ingest。
