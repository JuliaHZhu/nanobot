---
name: literature-request
description: 文献欠单账本。两类单子共用一本账——kind=term（还不知道是哪几篇，先要检索式）与 kind=pdf（已经知道是哪一篇，缺的是文件）。pdf 单从 A 轨 a_sheets 自动扫出来，一直挂着不催，用户集中一批取件，到手后按 DOI/首页/Crossref 三重核验、登记 inbox、逐条核销。当用户说「列个单子」「哪些文献缺」「欠着」「统一验收」「核销单子」「集中一批去拿 PDF」「这个术语该找哪几篇」时激活。不适用于：判断 gap 是否已被填（走 six-step-2-landscape）、已拿到 PDF 后的升主库（走 source-registry-manager）、量表题项 verbatim 核验（走 scale-verbatim-auditor）。
---

# literature-request · 文献欠单

用户是可调用的资源，不是终点。这个 skill 管一本账：**欠了什么、欠多久、哪天真拿到了、怎么算销账。**

两类单子共用一个账本 `bee-knowledge/candidates/requests.json`：

| kind | 什么时候用 | 一张单子长什么样 |
|---|---|---|
| `term` | 还不知道是哪几篇，先要检索式 | 待锚对象 + 检索式 + 候选 |
| `pdf` | 已经知道是哪一篇，缺的是文件 | cite-key + full citation + DOI + 用于哪条边 |

## pdf 欠单的生命周期

```
open（欠着）──receive──▶ received（PDF 到手，待核）──verify──▶ verified（已核 + 已登记 inbox）
   │
   └──close --status dropped──▶ dropped（不取：查无匹配 / 博士论文不可引 / 已有替代）
```

规则三条：

1. **欠单只增不催。** 出单不等于催件，攒着；用户哪天集中去拿一批，一次交付。
2. **核销靠证据，不靠文件名。** DOI 一致或（首页标题 + Crossref 标题）双重命中才算核过。
3. **核过自动登记 inbox，不升主库。** 走 `source-intake-governor`，升主库必须用户点头。

## 命令

```bash
S=skills/literature-request/scripts/requests.py

# 出单：从某项目的 A 轨表扫出缺件（出单前先重核库内三层，不看表上的 library 列）
python3 $S feed --project thesis [--dry-run]

# 单条补录（带上项目，清单里就带 [thesis] 标签）
python3 $S add-pdf --cite-key liu2023-ceo-curiosity --doi 10.1016/j.technovation.2023.102848 \
  --citation "Liu, Z.; Li, J.; Zhang, X. (2023). How does CEO curiosity affect firm innovation? Technovation, 127, 102848." \
  --edge BSS-Sidhu2007-16::OI-Huang2013-13 --priority 1 --project thesis

# 看单 / 导出可整段复制的取件清单（每条带 [项目] 前缀，文件名带项目）
python3 $S list --kind pdf
python3 $S export --project thesis            # 只导这个项目的
python3 $S export --project thesis --since "2026-12-04 10:00"   # 只要某时点后新增的（按 created 前缀比较，可只给日期）
python3 $S export --project thesis --note 引文追踪              # 只导 note 含某标记的（分批出单用）
python3 $S export --project thesis --out bee-knowledge/projects/thesis/deliverables/thesis_pdf_shortfall_$(date +%F).txt

# 她给了一批 PDF（文件或目录都行）：按 DOI / 标题自动配对
python3 $S receive ~/nanobot/media/feishu/*.pdf ~/Downloads/

# 验收：Crossref + 首页标题 + DOI 三查，过一条销一条，顺手登记 inbox
python3 $S verify --all [--no-intake] [--project thesis]

# 一条龙（她一次丢一个目录/一批文件进来，跑这一条就收口）
# 配对 → 三查核销 → 登记 inbox → 升主库 → 回写 A 轨 library / pdf 列
# 目录、多个 PDF、或一个 .zip 都行（zip 自动解到临时目录再扫）；文件名不重要，DOI 从首页文本读
python3 $S ingest ~/Downloads/thesis_batch/ --project thesis [--roles support] [--no-promote] [--no-sync]
python3 $S ingest ~/.nanobot/media/feishu/batch.zip --project thesis

# 不取的关掉、看欠账总额、题录按 Crossref 重刷、library 列回写
python3 $S close <cite-key> --status dropped --note "Crossref 查无匹配，疑误标"
python3 $S stats
python3 $S refresh --open-only
python3 $S sync-library --project thesis [--dry-run]

# 题录子字段补全（老条目只有 full 串、title/authors/journal 空着时用）
python3 $S backfill-meta --dir <某批目录> | --keys <cite-key> ...

# 开放获取直取：先查 OpenAlex oa 位置，再查 Unpaywall；只收 %PDF 头且 >40KB，落 inbox/oa_fetch_<日期>/，可直接交 ingest
python3 $S fetch-oa --project thesis [--limit 20]

# 账本瘦身：verified / closed / dropped 归档到 candidates/requests_archive.json，主账只留 open
python3 $S compact
```

## 项目标签与批量接口（2026-11-18）

欠单的每条都记 `project`，`list` / `export` 行首带 `[thesis]` 这类标签，一批下载下来不会混到别的项目。`feed --project <P>` 同时会把账上已存在但 `project` 空着的历史单回填（thesis 一次回填 26 条）。

`ingest` 是「一批进来 → 一条龙收口」的接口，四步串起来：

1. `receive` 配对（按 DOI / 标题，空壳文件跳过）
2. `verify` 三查（DOI + 首页标题 + Crossref）
3. 升主库（`source_registry_manager.py add`，roles 默认 `support`，used-in 填项目名，anchor 记「p1 · 首页标题与 DOI 双命中」）；题录子字段（title / authors / journal / year / volume / pages）从 Crossref 一次拉齐，不只写 `full` 串
4. `sync-library` 回写 A 轨的 `library` 与 `pdf` 两列

**升库授权：** 默认只核销登记 inbox；`ingest` 带升库是 2026-11-18 用户为本批 thesis 取件明确授权的做法（「我一批下载下来 你升库」）。别的场景仍走「升库要人拍板」，去掉升库用 `--no-promote`。

已升过的不重复升（`promoted` 标记 + registry 里已有 cite-key 就跳过），所以整批重跑是安全的。

## term 单的收口（2026-11-26）

term 单（kind=term，词还没找到文献落脚）与 pdf 单不同类：产物是检索式与候选，缺的是锚定这一步。它本来没有 `project` 字段，也没有自动核销链，所以会一直堆着。

出单与打标签：

```bash
# 新开 term 单，顺手带项目
python3 $S add --item "词" --why "为什么需要它" --query "检索式" --candidate "候选全引" --project thesis
# 老单补标签（term 单原本没有 project）
python3 $S tag <id> --project SP7 [--priority 1]
```

`add --candidate` 只接受单值（不可重复），一条单要挂多条候选时直接改 `bee-knowledge/candidates/requests.json`。

清理时按四类走，一类一个动作，不留幽灵单：

| 真实状态 | 判据 | 动作 |
|---|---|---|
| 已到手 | 候选经 `libmatch` 三层核到 registry / pdfs | `close --status closed`，note 写命中的 cite-key |
| 放错类 | 单子本身就是作者+年份+刊，缺的只是文件 | `add-pdf` 建 pdf 单 → `close` 原 term 单 |
| 死单 | 所属研究路线已撤销，或与别的单重复 | `close --status dropped`，note 写撤线依据或合入哪条 |
| 真欠 | 上面都不成立 | 留 open，必须打 `project` |

清理结果落 `bee-knowledge/candidates/term_cleanup_<日期>.md`，逐条记开单日、词、动作、依据。

## 夜间 term 单推进（cron `literature-request-nightly`，04:00）

接在 `bee-capture` 之后跑一轮，只推进 term 单，不碰 pdf 单（pdf 单等她集中取件）。固定五步：

1. 读最新候选池与 `requests.json` 里 open 的 term 单，挑 3–5 条，不贪多。
2. 逐条走库内三层：`sources/registry` → `sources/pdfs/` → `sources/inbox/external/`；库内已有就 `close --status closed`，note 写命中的 cite-key。
3. 三层皆空才外搜：先 `web_search`，再用 Crossref 逐条核 DOI；遇 429 sleep 3–5 秒、串行，不加并发。
4. 结果写回账本：核到候选就 `add --candidate`（单值，多条直接改 json），核不到留 open、note 写试过哪些库与检索式。
5. 不建重复单、不升主库、不动 dict；结果只落账本，不做逐条推送。

## 优先级怎么定

不按「哪条引用多」排，按**它挡不挡得住论文的空白判断**排：

| 档 | 判据 | 典型 |
|---|---|---|
| P1 | 该边涉及 OI；或 BR→CA（H7 是否有先例）；或该文献是某段唯一实测证据 | 决定贡献能不能这么写 |
| P2 | 其他 BSS→CA / BSS→BR 的实测对照 | 补实证档 |
| P3 | EMC / OM / CC / IC 前因段底料 | 用作前提，不决定空白 |

规则写在 `priority_for()` 里，出单时自动算，不手填。

## 取不到的时候（2026-11-19 实测）

MDPI、PMC、Wiley、ScienceDirect、SSRN 全站 403，拦截在 IP 层，camoufox 同样打不开（MDPI 返回 Access Denied、cookie 0 条）。**MDPI 例外一条：** `https://www.mdpi.com/…` 走 jina reader（`https://r.jina.ai/<url>`）能拿到全文，doi.org 与 `/htm` 直连仍 403。这类条目别重复尝试直连，等用户走机构权限；自己能跑的路是 `fetch-oa`（OpenAlex 的 oa 位置 → Unpaywall）+ 这一条。

`receive` 的配对有两个坑：JSTOR / 老 AMR 扫描件首页没有 DOI，原逻辑要求文件名 == cite-key 会配不上；现加文件名前缀兜底（`cohen1990.pdf` → `cohen1990-absorptive-capacity`），多候选用首页标题消歧，最终防错仍由 `verify` 的 Crossref 三查兜住。

## A 轨固定做法（踩过的坑都在这里）

A 轨就是「这条边被人测过没有、报了什么数」。做法固定成六步，不跳步：

1. **出表**：`a-sheet` 生成十五列 REF 表，一条边一张。
2. **先核库，再填表**：每条的库内状态以 `registry`（按 cite-key 与 DOI 双查）→ `sources/pdfs/` → `sources/inbox/` 三处为准。**表上的 `library` 列不可信**——2026-11-18 就出过「8 篇已在主库却被标成库外待入库」，白列了一次取件清单；收口前跑 `sync-library --project <P>`，把这一列按库内实况回写（thesis 一次回了 30 处）。
3. **题录用 Crossref 覆盖**：表里的 citation 常有「Xiao, ?」「Park, & Lee.」这类半截题录；有 DOI 就 `refresh`，以 Crossref 返回为准，卷期页一并校正（已修：`liu2020` 是 TASM 33(1) 18–30、`yang2021` BJM 16(3) 446–464）。
4. **挂档位**：1 = 报了 r/β/相关矩阵的实测；2 = 间接（构念邻近、样本不同、只报显著性）；3 = 未查。**文献档次不改变 tier**，库外文献只进表不挂边。
5. **缺件出单**：`feed` 一次扫全部 a_sheets，库内没有的自动进欠单，按 P1/P2/P3 分组导出。
6. **到手核销**：`receive` 配对 → `verify` 三查 → 自动登记 inbox → 状态置 verified → `ingest` 直接升主库 → A 轨的 `library` 与 `pdf` 两列自动回写（不用手填）。

## 出单前的自查

1. **三层核过没有？** registry / pdfs / inbox 都查，只有三处皆无才写成缺口。
2. **DOI 是这轮核的还是记忆里的？** 未核的写「无 DOI」，不占位。
3. **这条真的必须外部拿吗？** 能在库内解决的不要出单。
4. **该不该取？** 博士论文、会议摘要、Crossref 查无匹配的疑似误标条目——`close --status dropped`，别留在单上假装欠着。

## 不做

1. 不替用户决定要不要那篇文献。
2. 不把「我没查到」写成「不存在」。
3. 不在 `term` 单里堆十几条同类，先挑最关键的 3–5 条。
4. 不在 `receive` 里凭文件名硬配——配不上就报「没配对」，让人来看。

---

## 迁自 AGENTS.md（2026-11-30，按需加载）

本节由 AGENTS.md 原文整段迁入，判据一字未改；AGENTS.md 只保留触发句。

### 文献批次一次收口协议（confirmed, 2026-11-24）

**触发场景：** 她发来一个 zip 或一个目录的 PDF 批次，我在做接收、核对、升库。

**正向动作：**
- 收到即回一行回执：份数 + 正在核什么 + 大概多久出结果；不静默处理，不让她来问「有看吗」。
- 同一个任务一次做到底：核对 → 升库 → 重复件按 sha256 字节级比对挑出 → 收口行报四类数（升库 N ／ 重复已删 M ／ 范围外留 inbox K 及原因 ／ commit）。
- 重复件（与 `sources/pdfs/` sha256 逐字节相同）直接删、不留副本、不重复登记；不把「N 篇升主库、M 篇重复未升」当结尾等她补一句「重复的删了」。
- 内容有问题的件（扫描错页 / 正文不完整 / 版本或内容与 cite-key 不符）直接删、不进主库、不留 note，在收口行报数。
- 范围外的件（工作论文版 / 会议论文集 / 非 Scopus 期刊 / 无正式出版编号）留 `inbox/external` 并单列告知：不擅自删、不擅自升。

**自检：**
- 这条回复里，升库数、重复已删数、范围外数、commit 四个数齐了吗？
- 有没有留一句「要不要删」去换她下一轮补话？
- 她问「有看吗」的时候，说明上一轮的回执没发。

### 文献缺口与取件前对账协议（confirmed, 2026-10-21）

**触发场景：** 准备说某篇文献「缺 / 不在库 / 需要你下载 / 待补」，生成下载清单、引用清单或量表页状态标记，或准备外搜 PDF 之前。

**正向动作：**
- 先核主库：`source_registry_manager.py list|get|counts` → `sources/pdfs/` → `sources/inbox/external/`，三处都核过才算核完。
- 清单里每一条都标注库内状态：在库（canonical 路径）/ 仅 inbox / 仅 HTML 全文 / 仅题录 / 确实缺。只有最后一档才写成缺口。
- 未核库之前不写 PENDING、待补、需下载，也不启动 web_search 找 PDF。

**自检：**
- 这份清单里每条的在库状态是我核过的，还是凭印象写的？
- 有没有在核库前就外搜或让用户下载？
- 页面/表格上的状态标记（PENDING / 已核）与实际库内文件是否一致？

### 不存在性断言的证据门槛（confirmed, 2026-10-23）

**触发场景：** 准备说某物「没有 / 找不到 / 不在库里 / 没有现成的 / 0 命中」，或回复里出现这类结论之前。对象包括文献、文件、目录、仓库（含 GitHub 远端）与工作产物。

**正向动作：**
- 按对象核到对应层级：文献走主库三层（registry → pdfs → inbox/external）；文件与目录做本地实扫，范围须含 `/tmp` 等临时工作目录；仓库必须查远端（`gh repo list` / GitHub 搜索），不能只扫本地。
- 回复里写明核查位置与命中数，例如「registry 0 / pdfs 0 / inbox 0 / 远端 1 命中」。
- 只核了部分层级就下结论时，写成「已核 A、B 两层未见，C 层未查」，不写成「没有」。

**自检：**
- 这个「没有」背后有几个核查位置、各是多少命中？
- 远端仓库和临时目录我查了吗？
- 有没有把「我没查到」写成「不存在」？
