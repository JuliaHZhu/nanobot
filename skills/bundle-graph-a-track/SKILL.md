---
name: bundle-graph-a-track
description: bundle-graph 的 A 轨：同一条版本对上查「这对构念有没有被实证测过」。出 REF 表（一条边一张）、填表、把 tier 1/2 的实测回挂到边、消化一篇定量研究、欠 PDF 出单、打包交付。当用户说「跑 A 轨」「这条边有没有人测过」「A 轨 REF 表」「拿这篇更新图」「滚动执行 A 轨」时激活。
---

# bundle-graph-a-track · 实证对照

边与 B 轨同构：**同一个版本对**。B 轨挂一张题×题语义表，A 轨挂一张「已被测量过的东西」的 REF 表，一行一篇文献。

## 口径（唯一依据）

`~/bundle-graph/references/a-track-rules.md`（十五列定义、三档、什么不能挂边）。动手前先读。

**三档只看证据形态，不看文献档次**：1 实测（报了 r / β / 相关矩阵）/ 2 间接 / 3 未查。

## 三步，一步落实一步，不跳

1. **出表（零成本）**：`bga a-sheet` → 每条必要边一张 `evidence/a_sheets/<A>__<B>.csv`，表头固定，`edges.jsonl` 已有的 `evidence[]` 自动铺进去，其余留空。
2. **填表（体力活）**：一条边一条边检索，命中一行写一行。**每边至少落 3 条检索式（含排除词）再开筛**；进表 ≠ 挂边，检索不设门槛。每边同时写检索记录 `<A>__<B>.log.md`（`a-sheet` 自动出 stub）：检索对象 / 检索式表 / 排除词 / 逐篇筛除理由 / 本边结论。
3. **挂库（收口）**：只有「tier 1/2 + 库内 cite-key + 页码级证据」才能回挂；库外文献只进表。

```bash
~/bundle-graph/bin/bga --project <P> a-sheet            # 出表（默认只出必要边）
~/bundle-graph/bin/bga --project <P> a-sheet --all-edges   # 全组合边也出
~/bundle-graph/bin/bga --project <P> a-sheet --check    # 报缺项与漂移，不改文件
~/bundle-graph/bin/bga --project <P> add-edge --a <vid> --b <vid> --tier 1 \
    --study <cite-key> --r 0.42 --dir + --note "…" [--scope version|construct]
```

**十五列**：`ref / citation / doi / constructs / version_scope / sample / n / reported / es_type / r / tier / evidence / pdf / library / note`。后五列是为攒够 r 与 N 后直接算元分析留的。

## 消化一篇定量研究

```bash
~/bundle-graph/bin/bga --project <P> ingest-study --study <cite-key|pdf>   # 1) 出骨架
~/bundle-graph/bin/bga --project <P> ingest-study --spec <study.json> --apply --set-dir   # 2) 填完写库
~/bundle-graph/bin/bga --project <P> ingest-study --list                  # 看已消化的研究
~/bundle-graph/bin/bgk --project <P> build                                # 3) 重出视图
```

一次写回两处：节点的测量表现（α / CR / AVE / 题量 / N / 样本）与边的证据行（r、N、位置、方向）。四条硬规矩：① 题量不一致不写节点；② `--set-dir` 只写 p<.05 的方向；③ 图里没这个版本对就不挂边；④ 每行必须带 `where` 页码。

## 滚动执行（无人值守）

```bash
python3 ~/bundle-graph/bg/a_run.py start --project <P>   # 排进队列，报下一条边与收口命令
python3 ~/bundle-graph/bg/a_run.py tick --project <P>    # 一个 tick 的动作单（写式→筛→核书目→填表→done→feed）
python3 ~/bundle-graph/bg/a_run.py status                # 全队列进度
python3 ~/bundle-graph/bg/a_run.py finish                # 收口检查 + 出 deliverables/<P>_A_track_<日期>.md
```

每轮只干一条边，15 分钟预算，不问不确认；`tick` 报 QUEUE_EMPTY 就 `finish` + 删 cron。

## 缺件：只进表，不下载

```bash
python3 ~/.nanobot/workspace/skills/literature-request/scripts/requests.py feed --project <P>
```

扫全部 a_sheets，库内三层（registry → `pdfs/` → `inbox/`）没有的自动进 PDF 欠单；她集中给一批就 `receive` + `verify`（DOI / 首页标题 / Crossref 三查）核销。**表上的 `library` 列不作数。**

## 常见坑

| 表现 | 处理 |
|---|---|
| citation 半截（「Xiao, ?」） | 有 DOI 就跑 `requests.py refresh`，用 Crossref 覆盖并校正卷期页 |
| `a_run.py done` 静默记 0 行 | 边分隔符只认 `__` 或 `::`，不认 `×`；收口前先核行数 |
| `requests.py feed` 报 unrecognized | `feed` 是全局命令，不带 `--project`；项目标签写在欠单条目里 |
| 把 0 命中写成「没人做过」 | 只写「本轮扫描未见」，注明来源与检索式 |

## 交付

`~/bundle-graph/bin/bgq --project <P> pack` 打两轨合订包（全集边一张一 CSV + 报告 + Excel + 判读库 + 视图 → `projects/<P>/deliverables/`）。
