# cloud-seminar — 云组会综合讲义

把一个理论做成一份能直接开讲的「云组会讲义」：概念骨架 → 测量谱系 → 影响力高的定量实证（含 F1 定位）→ 当下情境的研究点位 + 近三年新文清单。

**什么时候用：** 用户说「弄个云组会 / 开个组会讲这个理论 / 把 XX 做成讲义 / 我要 2 万字的综合讲义 / 云组会 skill」。
**不适用于：** 单篇文献精读（走 `that-julia-cares`）、量表题项 verbatim 核验（走 `scale-verbatim-auditor`）、一句话速览项目（走 `project-brief`）、检索执行与欠单（走 `literature-request`）。

**一句话定位：专家看得不出错，本科生看得懂。** 深度不降，只降门槛。

## 一、讲义的四段（固定，不增不减）

| 段 | 内容 | 占比 | 目标（2 万字口径） |
|---|---|---|---|
| 01 `concepts` | 核心概念 / 概念被挪了几次 / 边界扩缩 / 争议现状 | 22% | ~4,400 |
| 02 `measurement` | 版本谱系（侧重 + 被批评点）/ 逐版展开 / 共同的病 | 20% | ~4,000 |
| 03 `empirics` | 影响力高的定量实证 5–9 篇，每篇落到 F1 部件 | 26% | ~5,200 |
| 04 `ai-it` | 目标行业叙事 / AI 冲击落点 / 近 3 年 10 篇 / 可做点位 | 32% | ~6,400 |

外加 `99-references.md`（full ref list）与 `00-README.md`（怎么用这份讲义）。

**拆卡连携（2026-12-01）：** 开写前先 `bee.py cards plan <构念>`。若 `bee-knowledge/cards/<构念>/` 已拆过卡，01 的定义句从母卡（`00-<构念>.md` 的 `**Definition**` 行）原样抄，02 按子卡的切法组织（判断型 / 档案型 / 话语型各一张），**不在讲义里重新拆**；讲义里出现与母卡冲突的定义句，先报冲突等她裁，不改母卡。

**四段就是三轮搜索。** 01 = 第一轮：搜理论核心（定义、概念移动、边界、争议）；02 = 第二轮：搜量表与构念流派（有哪几套测法、各自测的是什么、被谁批过）；03 = 第三轮：搜最新定量研究（近三年谁在同一个构念上跑过数据、报了什么）。**第三轮横跨两个文件**：03 放高影响实证（要带 PDF 页码），04 里专讲文献的那一节（常是 4.3，也可能叫「近三年十篇」）放近三年清单（期刊卷期可查、PDF 页码多半没有）；`stage` 按内容计数，不认固定节号。04 的其余部分（行业叙事 / AI 落点 / 可做点位）不是第四轮搜索，是用前三轮结果判当下的研究点位。`stage` 按这三轮报进度。
每段的具体要素见 `references/section-spec.md`，怎么写见 `references/writing-rules.md`，怎么让本科生看懂见 `references/reading-level.md`，每一轮怎么搜、搜多少条、怎么把结果写成一张能直接取件的单子见 `references/search-protocol.md`。

## 二、写作铁律

1. **分阶段写，不一口气产完。** 一次只写一段，写完跑 `check` 报字数，再进下一段。用户要的是「每段都很多字很丰满」，薄段落等于没写。
2. **字数可超不可低。** 每段写到目标 90% 以下就是没写完，`check` 会判 THIN。
3. **事实带锚。** 定义句、题项、系数、页码必须能指到 PDF；不凭记忆写数字。
4. **判断与事实分开。** 「我的判断是」可以写，但要标出来；判断写清「如果错了会看到什么」。
5. **F1 只做定位器。** 讲清「这是车队哪一块、坏了掉多少、这个部件当年靠什么钱养着」。不拿它改论文模型、不加构念、不当证据。
6. **10 篇新文逐条核 DOI。** 核不到的换成能核到的，不留裸条目。
7. **出稿前必须过 humanizer**（只改文风与结构，事实、数字、DOI、页码与原意一处不动），改完重出 md 与 docx，再跑 `check` 的 ai-tells 段——`bold_labels / bold_inline / not_x_but_y / em_dash` 必须全 0。唯一例外是期刊正式名里带的破折号（如 CBE—Life Sciences Education），属原刊名，不为凑 `em_dash=0` 改字。
8. **过本科线。** 每节要有导语、每个术语要有白话解释、全篇有一个贯穿案例（见第三节）。
9. **段 3 每篇实证必须写样本 / 量表 / 系数三样**，不能只写情境与机制；原文没报就标「未报」，库里没 PDF 就换一篇，不猜数字。
10. **引用年份按刊期年，不按在线首发年**——Chang 2025（MD 63(3)）、Tallarico 2025（EJIM 28(6)）、Stettler 2025（JPIM 42(1)）均 2024 年在线首发，正文、表与 ref list 统一写 2025。
11. **写连贯段落，不写标签腔。** 小节靠句子衔接推进；不写「谁、发在哪。什么情境。」这种两三词一顿的填空句，正文里也不拿行内加粗当路标——结构交给标题、编号和表格，一个段落只说一件事。

## 三、本科线：什么算「本科生也看得懂」

判断标准只有一条：**一个没学过这个理论的本科生，读完能用自己的话讲给别人听，还讲得不错。**

深度不减：概念移动表、争议的三方立场、测量的信效度数字，全部照写。降的是进门门槛，不是内容。

### 3.1 四件固定配件

1. **节首导语。** 每个 `##` 节的第一段先说两件事：这节在解决什么问题、读完能带走哪个判断。30 字起，一般不超 150 字。直接说问题，不写「本节将介绍」。
2. **术语当场翻译。** 缩写第一次出现写全：吸收能力（absorptive capacity，ACAP）。每个抽象名词后面跟一句大白话，写在同一句里，不另起括号注释堆。
3. **贯穿案例（carry case）。** 段 1 的 1.1 之后立刻立一个具体企业：卖什么、多少人、卡在哪一步。此后每节至少回扣两次，写法是「回到那家厂」。案例只做解释，不做证据；案例里的数字一律标「示意」。
4. **公式拆三层。** 遇到比例、指数、阈值，先答：分子是什么、分母是什么、这个数大了说明什么。

### 3.2 翻译对照（照这个手感写）

| 不行 | 改成 |
|---|---|
| 效率因子 η 衡量潜在吸收能力变成实现吸收能力的比例 | η 就是转化率：拿进来 100 份，最后变成产品的有几份 |
| ACAP 是研发投入的副产品，具有路径依赖 | 它像肌肉不像设备：花钱买不到，只能练出来，而且停练会掉 |
| 结构性惯性是重组速度与环境变化速度的比值 | 一家公司一年只改一次架构，它所在的行业一年变十次，它就是惯性的；反过来不是 |
| 转换与消化是并列的两条通道 | 消化是把别人的话听懂，转换是把听懂的话改写成自己能用的版本，两条路都能走通，不必先听懂再改写 |
| 该量表的 CR = .92，AVE = .71 | 内部一致性 .92（题与题答得齐），平均解释力 .71（题能撑起这个构念七成） |

### 3.3 类比的四条边界

1. **只进文字层。** 类比不写进模型、不加构念、不改假设。
2. **不改定义。** 定义句永远用原文措辞 + 页码，类比只是它旁边的一句话，不能替代。
3. **不当证据。** 「像肌肉」不构成任何实证主张，不能出现在讨论段当论据。
4. **一个类比只说一件事。** 说清「像肌肉」就别再延伸「所以要做康复训练」，延伸一步就开始骗人。

### 3.4 机器判据（`check` 的 readability 段）

- `short_intro`：某节首段不足 30 字，或以表格 / 列表开头 → 缺导语。
- `glossary_gaps`：全大写缩写首次出现，前后 150 字内没有括号解释 → 补全称。
- `case_callbacks`：`new --case "关键词"` 设了贯穿案例，但某段回扣少于 2 次 → 补回扣。
- `long_sentences`：汉字 > 70 的句子超过 8 条 → 拆句。

四项任一触发即 FAIL，不算写完。

## 四、命令

```bash
# 装一次：把入口挂到 PATH（换机器重装时跑这两条）
ln -sf /home/ubuntu/.nanobot/workspace/skills/cloud-seminar/bin/seminar ~/.local/bin/seminar
ln -sf /home/ubuntu/.nanobot/workspace/skills/cloud-seminar/bin/seminar ~/.local/bin/cs

seminar ls                              # 全部期次 + 字数 + 当前标记（*）
seminar use acap                        # 记住当前期；之后所有命令都不写 --slug / --workspace

seminar new oric --title "机会识别（OR）" --target 20000 --case "衡石软件"
seminar status                          # 各段字数 / 目标
seminar stage                           # 三阶段进度 + 缺哪几条 + 下一步（含核验推荐）
seminar stage --json                    # 机器读
seminar stage --snapshot                # 存一版进度快照
seminar stage --diff                    # 与上一版快照比增量

seminar search --stage 1                # 生成该轮检索记录模板
seminar search --stage 1 --show
seminar refs                            # 三轮取件单 + 闸状态
seminar refs --from-refs                # 从 99-references × 正文引用位置自动开单（手工行保留）
seminar refs --stage 3 --add --cite "<full citation>" --use "3.2 系数对照"   # 中途补一条
seminar refs --stage 3 --add --from-txt 补件.txt   # 中途补一批，一行一篇
seminar refs --stage 3 --text           # 导纯文本，一行一篇，直接发出去取件
seminar refs --all                      # 全部期 P1 按 DOI 去重 → _refs_all_P1_<date>.txt
seminar refs --strict                   # 只认主库（交付前用）

seminar verify                          # 三道本地核验：书目 / 页码锚 / 待核对账
seminar verify --write                  # 同上，并落 verification.md

seminar inbox                           # 收件对账：每轮 P1 到库 / 到手未登记 / 还缺
seminar inbox --stage 3                 # 只看第 3 轮
seminar inbox --dir ~/Downloads/2026-11 # 顺手扫刚下的一批，列出对不上任何一张单的野文件
seminar pdftext <pdf> --pages 1         # 核页码时抽原文，抽不出就是扫描件
seminar pdftext <pdf> --grep "absorptive capacity"

seminar check                           # 结构 + 证据两档
seminar check --only 01,02              # 演进期只查已写段
seminar outline                         # 每段版本号 + 每节行区间 / 字数
seminar outline --section 03 --json
seminar read --section 03 --heading 3.2 # 只读这一节
seminar bump --section 03 --note "v2 补三篇实证"
seminar snap --section 03 --label sec-before
seminar restore --to <快照名> --section 03
seminar restore --list
seminar assemble --docx --snap --label "v2 补近三年实证"
seminar log --kind del --text "02-measurement.md 删掉 Senyard 2013 那版，原文查无此版"

**入口（2026-11-23 改成 CLI）：** `seminar` 就是 `bin/seminar` → `scripts/seminar.py`，`cs` 是短别名。**默认工作区写死在 `seminars/`，当前期记在 `.current`**——`seminar use <期>` 之后所有命令都省掉 `--slug` 与 `--workspace`；换期就再 `use` 一次。`--slug` / `--workspace` 仍然可用，只是不用每次敲。`new` 拒绝覆盖已存在的期次（要重建先换名）。

**`verify`（2026-11-23 建）：** 三道本地核验，一次过完——① 书目：三轮 `refs/` 各自 P1 有几条、到库几条、缺的是哪几条（账本里 `status=closed` 但 `got.path` 空单列成「关单未取件」，那不等于核销）；② 页码锚：每段读数有没有指到 PDF 页，不到下限就报差几条；③ 待核：正文 `（待核：cite-key）` 还剩几条、账本各是什么状态。`--write` 落一份 `verification.md`（30d 时效、可重出）。**它不联网**：书目 DOI 逐步核对交 `source-metadata-verifier --doi`，缺件进 `literature-request`。退出码 0 全过 / 3 有 WARN。
```

**`inbox`（2026-11-23 建）：** 收件对账——按三轮取件单逐条报「到库 / 到手未登记 / 缺」，到手但没登记的会直接把文件名指给你（`✓ 文件在、未登记  shane2000  ← sources/inbox/external/shane2000-….pdf`）。`--dir <目录>` 顺手扫刚下载的那批，列出文件名对不上任何一张单的野文件（这批里混进来的别的文章）。判据和 `refs` 同一套：registry → `pdfs/` → `inbox/external`，文件名里的「姓+年」兑回单上条目。它不是闸，只出清单；闸仍然由 `refs` / `check` 判。

**`pdftext`（2026-11-23 建）：** 按页抽 PDF 文本，核页码锚时用——`--pages 1-3,7` 指定页，`--grep` 只打含该词的行。三条后端依次试 PyMuPDF → pdfplumber → 系统 `pdftotext`，哪条失败都把原因带出来（不会把文件不存在说成缺库）。整份抽不出文字就明说多半是扫描件，让她换一份带文字层的，不拿扫描件当原文引。

**`refs`（2026-11-23 建）**：三轮各一张取件单——`refs/01-core.md`、`refs/02-scales.md`、`refs/03-empirics.md`。`new` 会自动建三张空模板；已有项目跑一次 `refs` 补齐。每条一行：`- [P1] cite-key ｜ full citation（带 DOI） ｜ 填哪一句 ｜ 库内状态`，没有 cite-key 就留空第一段、靠 DOI 匹配。不带旗标时打印闸状态（P1 几条 / 到库几条 / 闸开闸关）；`--text` 导纯文本一行一篇，直接发出去取件；`--strict` 只认 registry 主库（到手但未升库不算开闸）。**闸的口径：** P1 只要有一条既不在 registry、账本里也不是「已核 / 到手待核」，该轮就不许写正文；允许「到手未升库」写机制与情境，写读数必须回 PDF 核页码。2026-11-23 之前建的项目按历史欠账豁免，只在 `check` 里标出来不扣分。

**`refs --from-refs`（2026-11-23 补）：** 从 `99-references.md` × 正文引用位置自动开单，解决“模板建了但全是空的”。规则四条——① 归轮看正文引用最多那一轮（01→第 1 轮、02→第 2 轮、03 与 04→第 3 轮），持平取较早；② `[P1]` ＝ 正文引了、registry 与 `pdfs/` 与 `inbox/external` 三处都没有（真要取）；`[P2]` ＝ 到库或到手（写读数时到手未升库的仍要核页码）；③ 认文献按 DOI → 首作者姓+年 → 年份+刊期页 三级兑回，中文题录与英译题名对不上时靠刊期页兑；④ 99 里有、正文一次没引的单独列出来（要么补引，要么删），不进取件单。跑之前若这三张单手工加过条目且要保留，先 `snap`。

**中途补单（2026-11-23 晚加）：** 取件是分几轮的，单子要能一路往后加。`refs --stage N --add --cite "<full citation>"`（可带 `--key` / `--pr` / `--use`）补一条，`--add --from-txt <文件>` 补一批（一行一篇，带不带 `- [P1]` 前缀都行，`#` 开头的行跳过）；按 DOI → cite-key → 题录前 60 字去重，已在任一张单里的直接跳过并报出它在哪张单。手工追加的行全部落在「## 手工追加（`--from-refs` 不覆盖）」段下。

**重跑不丢手工行，也不留死行：** `--from-refs` 只重生成带 `<!-- auto -->` 隐身标记的自动行，无标记的行当手工行原样保留，同一条文献手工版优先；旧版本开出来、没有标记的单子第一次重跑时按题录逐字比对认成自动行、补上标记，既不重复列也不丢。正文把某条引用删掉后重跑，对应的自动行会消失，手工行不动。`--all` 把六期（或任意多期）的 P1 按 DOI 去重汇总成一份 `_refs_all_P1_<日期>.txt`，可直接发出去批量取件。

**无 DOI 的判定（2026-11-23 改）：** 只有「既没有 DOI、又没写「无 DOI」」才算结构 issue；写了「无 DOI」并给替代标识（ISBN / 出版社 / 会议库 URL）的不扣分，只打一行提示建议补标识。专著与 ICIS / AMCIS 这类会议论文本来就无 DOI，不应当成缺陷。

工作区只能在 `$BEE_KNOWLEDGE/personal-experience/that-julia-cares/seminars/`（`~/.nanobot/bee-knowledge` 不存在，指过去只会报 file not found）。

`new` 建四个空段 + refs + state.json（记住目标字数与贯穿案例关键词）；`--case` 传专名（如「越信」），传泛指类名（「定制软件小厂」「企业软件公司」）会被直接拦下，确实要用类名就加 `--case-generic` 显式确认。`check` 把判据分成两档——**结构**（字数 / 禁用词 / ai-tells / refs 带 DOI / 待核「账已取文未更」/ 本科线四件 / 案例回扣）与**证据**（每段页码锚 ≥ `ANCHOR_MIN`、待核里「关单未取件」「账上无单」、04 近三年清单一条页码锚都没有）。退出码：全过 `0`；结构有 issue `2`（FAIL）；只有证据欠 `3`（EVIDENCE-WARN）。证据欠账不再被结构 PASS 遮住。`assemble` 合成单文件 md，加 `--docx` 同时出 Word。

**`stage`（2026-11-23 建，同日晚改，11-23 晚二改）**：按三阶段报进度，不看总字数而看证据面。每段一行给五列——字数/目标、页码锚/下限（01·02·04 各 6、03 要 8）、检索记录（齐 / 缺 / 空模板 n/4 / **缺\***＝历史欠账）、待核条数、散文缺口行数，再给状态（`闭环` 或 `卡在检索/待核/缺口`）与一句下一步。**检索闸只卡 2026-11-23 之后建的项目**：此日之前建的项目，`search/` 为空记「历史欠账」、不计入 S1，补不补由人定；此日之后建的（如 opportunity-recognition）照常卡。后面四块：

1. **阶段3 细分**：03 的锚数与写满情况 + 04 里讲文献那一节列了几条近三年条目、带 PDF 页码几处、refs 里近三年共几条。**计数按内容不按标题**：不要求挂在 `## 4.3` 下、也不要求写「第X篇」——`### 1.`、`1.`、「第X条」、无编号正文段（数全角括号年份）、表格行都算，只看这一条里有没有 ≥ 今年−2 的年份；只数标题含「近三年/近五年/十篇/已有研究/文献」的节，点位与现场描述不计。
2. **待核条目对账**：把正文里 `（待核：a；b）` 解析成 cite-key 去重，逐条对账本——`已核` / `到手待核` / `关单未取件`（status=closed 但 `got.path` 为空，不是核销）/ `账上无单`（漏开）。正文与账本 cite-key 不同名时按「作者+年份」前缀兜底，标「同名族」。
3. **欠单**：按证据态分四类，不只报 open 数。
4. **项目档 + 下一步**：三阶段都闭环才是 `S3`；任一阶段缺检索记录是 `S1 在搜`；检索留痕但待核未清是 `S2 补证`。

`--snapshot` 往 `state.json` 的 `history[]` 追加一版（每段记字数 / 锚 / 待核 / 检索 / 状态），`--diff` 报与上一版的差——这是 8.6「每版只报增量」的工具。`check --only` 只查指定段，用于前两阶段还没写完时的体检，不然空段永远报 THIN。

## 四点五、正本就一份、就地改；回滚靠快照（2026-11-23 立，同日晚改）

**正文永远只有一份，就地改；要能退回去。** 不另存 ver1 / ver2 多份文件，旧版只在 `history/` 里留快照。动手大改之前跑一次 `snap`，改坏了 `restore --to` 退回来；`restore` 会先把当前状态自动存一份 `-pre-restore`，所以连「退错了」也能再退回去。

```bash
seminar snap --label v2-before-rewrite
seminar restore --list
seminar restore --to 20261123-165315-v2-before-rewrite
```

- **快照存什么**：顶层 md/json（state / 正本 md / README / CHANGELOG）+ `refs/` + `search/`，跳过 `history/` 本身，docx 不进快照（要就重跑 `assemble --docx`）。每交一版就 `assemble --snap --label "vN 改了什么"`，自动存一份；只想存不合成用 `snap`。
- **restore 只覆盖快照里有的文件**，不删快照之后新增的文件；删文件仍要手动，删前先 `snap`。

每次改动往 `CHANGELOG.md` 追加一行：`时间 ｜ 动作 ｜ 一句话说清改了什么`。动作三档：`add` 新增 / `change` 改动 / `del` 删除。日志记「为什么改」，快照记「改成了什么」，两样都要：

```bash
seminar log --kind del --text "02 删掉 Senyard 2013 那版（原文查无此版）"
seminar log --text "01 补 K&L 1990 定义句，p.128"
```

- **自动记的六处**：`new` 建骨架、`refs` 补模板、`search` 建检索记录、`assemble` 出正本与 docx、`snap` 存快照、`restore` 回退。
- **要人手动记的**：删了哪一条、改了哪一句、换了哪版量表、撤了哪条判断。删之前先 `snap` 再写一行日志。
- **骨架被推翻的表态写这里**（8.7 第 2 条）：哪一节、因为哪篇、旧判断与新判断各一句。

## 四点六、章节预拆：按节读、按节记版本（2026-11-23 立）

**两万字的讲义不整篇读，按节读。** 四个段文件 `01-concepts.md` … `04-ai-it.md` 就是四个篇章；每个篇章内部再按 `##` 切成节。改哪节读哪节，定位靠 `outline`，不靠翻全篇。

| 命令 | 干什么 |
|---|---|
| `outline` | 每段一行（`v3` / 字数 / 目标 / 几节），下面每节一行：节号 · 标题 · 行区间 · 字数 |
| `read --section 03 --heading 3.2` | 只打印这一节原文；不带 `--heading` 就打整段 |
| `bump --section 03 --note "…"` | 这一段的版本号 +1，并写一行 CHANGELOG |
| `snap --section 03` | 只快照这一段（`03-empirics.md` + `refs/03-*.md`），用于单章回滚 |
| `restore --to <快照> --section 03` | 只退这一段，连该段的版本号一起退回 |

**版本号按篇章走，不按整份讲义走。** 一个段文件 = 一个篇章 = 一个独立版本号：段 3 已经到 v2、段 1 还停在 v1 是正常状态，不强行拉平。阶段 3 横跨 03 与 04 两个篇章，改动落在哪个文件就 bump 哪个，两个各自累。`state.json` 的 `chapters.<段号>` 存 `{ver, note, updated}`，`assemble` 不碰它。

**读法固定：先 `outline` 定位到节，再 `read` 那一节。** 一次改动只碰 1–2 节；整篇读只留给 `assemble` 与最后一遍总校。`check --only 03` 同理，只体检这一段。

## 四点七、批量跑：`queue`（2026-11-23 建）

**一批构念一起开工时用这个。** 一条构念一个期次，队列记在 `<workspace>/_queue.json`；一个 15 分钟的后台 tick 取一条，只做到**阶段 1**（理论核心：`01-concepts.md` + `refs/01-core.md`），收口后标 `done`，下一条留给下一个 tick。

```bash
seminar queue load list.txt              # 一行一条：slug ｜ 中文名 ｜ 贯穿案例
seminar queue add --slug oric --title "机会识别（OR）" --case "衡石软件"
seminar queue list                       # 全部条目 + 状态 + 次数 + 备注
seminar queue next                       # 取一条：标 running、次数 +1，并打出这一轮该跑的命令
seminar queue done --slug oric --note "P1 6 条 / 到库 2 条 / 01 4,380 字"
seminar queue fail --slug oric --reason "检索全空，开不出 P1"
seminar queue reset --slug oric          # 重排回 pending（次数清零）
seminar queue rm --slug oric             # 从队列删掉
```

**清单格式：** `slug ｜ 中文名 ｜ 贯穿案例`，`｜`（全角）与 tab 都认；只写英文名也行（`absorptive capacity` → slug `absorptive-capacity`）；只写中文名会报「没 slug」——目录名必须是 ASCII。`#` 开头是注释。已在队列里的 slug 自动跳过，不重复入队。

**`next` 的规矩：** 先续跑 `running` 的（断点接着做，不重头来），没有 running 才取 `pending`；同一条连跑 5 次仍没 `done` 就自动标 `failed`，下一次 `next` 换下一条——不把队列卡死在一个构念上。队列空了只打 `QUEUE_EMPTY`。

**并发闸（`_tick.lock`）：** `next` 开工时在 workspace 写 `_tick.lock`，`done` / `fail` / `rm` 收口时删；下一次 `next` 若发现锁还在且 25 分钟内写过，打 `BUSY` 直接退出，不叠两个 agent 写同一个 `01-concepts.md`。tick 挂掉留下死锁，25 分钟后自动作废。

**tick 怎么挂：** cron 每 15 分钟一条，消息里只写「跑 `seminar queue next`，按它打出的 1–7 步做完，收口 `queue done`」。`next` 已经把这一轮要跑的命令、判据、收口命令全打出来了，cron 消息不需要再描述流程——流程写死在脚本里，改流程只改脚本。

**边界：** 队列只管阶段 1。阶段 2（量表流派）与阶段 3（最新实证）等阶段 1 的 P1 单据回过件、01 立住之后再排，不混在一个 tick 里。

**提交纪律：** `_queue.json` 里的运行状态（`running` / `done` / `tries` 等）只留本地、不进 git；只有 seed 清单与结构改动才提交。追加条目走 seed 文件再 `queue load`（已在队列里的 slug 自动跳过，可重复跑）。

**落盘与可查：** 每期的阶段 1 正文与取件单必须固定落在 `<workspace>/<slug>/01-concepts.md` 与 `refs/01-core.md`，不能只活在会话上下文里；查用 `seminar read --section 01`、`seminar refs --stage 1`。

**每轮收口固定三步：** `seminar verify` → `seminar check --only 01` → `seminar queue done --slug <slug> --note '<01 字数 / P1 条数>'`。一轮只写这三样（正文、取件单、01 段版本号），不碰 02/03/04，不改 skill 脚本，不 `git commit` / `push`。

**推送：** tick 任务是 `deliver: false`，输出不会自动进飞书——收口后必须自己调 message 工具推到 `channel=feishu, chat_id=ou_1db5a116c768a094cef3fe7238c34aaf`，只推一行：成功 `✅ <slug>｜01 段完成｜N 字｜P1 N 条｜队列 done X / 剩 Y`，失败 `⚠️ <slug>｜失败｜<原因>`。`QUEUE_EMPTY` 时一个字都不发（连「队列已空」也不发）；最终回复不算推送。

**ref_list 批量跑（2026-11-24 加，同日改工作池）：** 阶段 1 收口另挂 cron `seminar-reflist-tick`，按 `_queue.json` 顺序逐期出 `ref_list.md` 并推附件。**跑法是槽位池，不做波次**：cron 每 3 分钟调 `~/.nanobot/workspace/scripts/reflist_pool.py --slots N`——并发由 cron payload 的 `--slots` 决定（脚本默认 3；首设 1 串行，理由是多个 worker 共用同一出口 IP 必撞 Crossref 429；2026-11-24 下午改 2），已在跑的不杀、等自然结束再补位；脚本数在跑几个 worker、缺几个槽就起几个独立进程（`nanobot agent -m <单期 prompt> -s cli:reflist-<slug>`），起完立刻返回；某期慢只占一个槽，一期僵死也不停摆（锁 40 分钟超时或持锁 pid 已死即回收）。`POOL_FULL` / `QUEUE_EMPTY` 属正常状态，不上报。抢期靠目录内独占锁 `.reflist_running`，规格见 `references/reflist-v2.md` 第七节。

**worker 是单期工，边界写死：** 只写指定那一期，不推送、不 `git commit` / `push`、不改 01–04 正文与 `99-references.md`、不动 skill 脚本、不碰别的期。交付**一份** `ref_list.md`（头三行生成时间 / 时效 30d / 重核条件，加一句话概括 + L1–L4 + 检索留痕 + 汇总表 + 最该先拿三条）；库外条目**不另起文件**，就在同表里标 **库外** 并列刊名与采购优先级（2026-11-26 改：`ref_list_external.md` 已废止，51 份旧文件全删）——版式抄 `seminars/slack-of-exploration/ref_list.md`。四层配额 L1 ≥8 / L2 ≥6 / L3 ≥10 / L4 ≥4，每条三必填（DOI 已核 / 库内三层状态 / 填哪一句），不够就换检索式而非降质凑数。收尾写 `.reflist_ready`（JSON：slug / ref_list / L1–L4 / outside / l2_verdict / top3 / finished_at）。

**写入纪律：** 单次写入或追加 ≤40 行 / 4,000 字符，长文件用 `cat >> ... <<'EOF'` 分段追加，每写完一层立刻覆盖写 `refs/_reflist_progress.json`。一次写整篇 ref_list 或单次吐大候选数组会撞输出上限被截断；进程一死 pool 重启又从第 1 步重读，检索进度全丢，表现就是「搜很久没出」——这是 worker 最常见的死法。

**tick 本体（job id `b71f170c`，2026-11-24 定）** 用独立会话 `cli:cron:reflist-pool` + `deliver=false`：只负责补槽、扫 `.reflist_ready` 推飞书（channel=feishu、chat_id `ou_1db5a116c768a094cef3fe7238c34aaf`，media 附两份文件的绝对路径，正文四行以内：期次 / 各层条数与库外数 / L2 组织层自评 Likert 判断 / top3），推完改名 `.reflist_notified`；只有 `ref_list.md` 而无两种标记、`ps` 里无 `cli:reflist-<slug>`、且 mtime 超 20 分钟的按漏推补发；队列全空且无 worker 时用 cron 工具自删 job，并只输出一行「ref_list 全部完成，tick 已自删」。工人自己不推送。`check` 的 `--only` 只用于只查已写段（`check --only 01`），退出码 3 = 结构 PASS、证据缺（EVIDENCE-WARN），不是硬失败。

## 五、分阶段交付流程

0. **库里没有这个题时先走第八节的空库循环**：S0 只出冻结大纲与 P1 需求单，不写正文。
1. `new` 建骨架，跟用户确认四段标题与目标字数、以及贯穿案例用什么。
2. **每轮开工先开单：** `seminar refs --stage 1/2/3` 填该轮 P1，`--text` 导出去取件；拿到文件先走入库存 §9，闸开了再写正文。
   **阶段 1 的 ref_list 交一份 md 文件（2026-11-26 改，取代两份）：** 01 写完当轮出 `ref_list.md`（L1 理论核心 / L2 量表 / L3 近三年实证 / L4 边界与竞争解释，每条 `[P1]/[P2]` + full citation 带 DOI + 填哪一句 + 库内/库外；库外条目已在同表标状态并列刊名），作飞书附件发出、附一行汇报，只发当期。**版式直接抄 `seminars/slack-of-exploration/ref_list.md`**——固定「头三行 → L1 核心奠基 / L2 测量 / L3 近三年实证 / L4 边界与竞争解释 → 检索留痕 → 汇总表 → 最该先拿三条」。**核 DOI 只能用 Crossref**（OpenAlex 返回 429、Semantic Scholar 额度耗尽）：逐条 `works/<doi>` 解析，429 退避 3–5 秒，每条 worker 自己串行（池级并发只看 `--slots`）。阶段 2 / 3 仍按「先开单 → 取件 → 核页码 → 写正文」走。
3. **取件回来先核验，再写读数：** `seminar verify` 过三道（书目落点 / 页码锚 / 待核对账）；书目可疑的 DOI 交 `source-metadata-verifier --doi` 联网复核。**页码锚没到下限就不写系数**，只写情境与机制。
4. 逐段写：写前先 `seminar status` 看剩余，写完 `check` 报该段字数与卡点。
5. 段 3、段 4 依赖检索：段 3 先定 5–9 篇高影响实证，段 4 先定 10 篇近三年新文，DOI 逐条核过再写正文。
6. 四段齐 → humanizer → `check` 全 PASS（含 `refs --strict` 闸）→ `assemble --docx` → 飞书发 md + docx，报四段字数、ref 条数与 check 结果。

## 六、交付口径

- 中文、详实、平实，语气像给同行当面讲，不写场面话。
- 成品文件落项目的 seminars 目录，发飞书时 md 与 docx 一起给。
- **每期完成发一份 ref_list**（`ref_list.md`，库外条目同表标状态）作为附件，正文四行以内，不铺别期进度。
- 单期 ref_list 约 8–15 分钟，时间主要在 Crossref 逐条核 DOI；年份按刊期年记，无 DOI 的（如 HBR）按卷期页标识。
- docx 首行从标题起，不带内部治理头（生成时间 / 时效等级写进 md 的引用块即可）。

## 七、自检

- 四段都写到目标 90% 以上了吗？薄段落补了没有？
- 每个 `##` 节的首段能回答「这节解决什么问题」吗？
- 每个缩写第一次出现都带全称了吗？
- 贯穿案例在哪一节断掉了？
- 每篇实证的 F1 落位是具体部件，还是「中间环节」这种空话？
- 10 篇新文的 DOI 是我核过的，还是抄来的？
- 这一轮的 P1 是不是全部有落点？`seminar refs --strict` 闸开了没有？
- 写读数之前跑过 `seminar verify` 吗？页码锚差几条、是哪几条，说得出吗？
- 这一轮改的是哪一节？先 `seminar outline` 定位了吗，还是又把整篇读了一遍？
- 量表源进图了没有：节点 + 题项，02 段引的是节点 id，不是文献名？
- `seminar check` 是真 PASS（退出码 0），还是自我感觉 PASS？

## 八、空库起步：知识生产循环（2026-11-23 立）

进度口径统一跑 `seminar stage`，不靠人肉回忆。

**触发：** 用户丢一个 topic 过来，库里几乎没有这个题的文献，仍然要出讲义。

**一句话：冻结骨架，只补证据。** 这是这套循环能反复跑而不散架的唯一机制——骨架定死，版本之间的差异只允许三种：① 定义句从「待核」变成「已核＋页码」；② 题项从「只知道有这版」变成「逐题原文＋信效度」；③ 系数从「未报」变成「报了（值＋页码）」。除此之外正文不动。动了骨架就不叫新版，叫改稿，要显式留痕（`snap` 存快照 + 写进 `CHANGELOG.md`，见第四点五节）。所有版本都覆盖同一个文件名，旧版只留在 `history/` 快照里。

### 8.1 四个状态

| 状态 | 手上有什么 | 交付物 | 不许做什么 |
|---|---|---|---|
| S0 空白 | 只有 topic | 冻结大纲 + 每节一句核心判断 + P1 需求单 | 不写正文；不拿「学界普遍认为」占位 |
| S1 核心文献 | P1 那批 PDF 到手 | v1 全文（结构完整，缺口处标「待核」） | 不写任何库里没有 PDF 的系数 |
| S2 最新实证 | 近三年约 10 篇到手 | v2（只补段 3 新增与段 4） | 不动前两段骨架 |
| S3 稳定版 | 缺口 ≤3 处 | 定稿 + 欠单余额清单 | 不为凑数再搜一轮 |

### 8.2 S0 是唯一允许「凭公共知识写」的地方

S0 写死并登记进 `state.json` 的 `outline`：每节一句核心判断（不超过 40 字）+ 这节要哪三类证据（定义锚 / 题项 / 系数）。此后每版比对正文该节首段，判断句被改即报骨架漂移。

S0 允许写的是学界公共知识——概念移动路线、争议的几方立场、测量有哪些版本与各自侧重。每个定义句仍要标出处：能核就核，核不到写「待核」并指定要哪一篇，不许留没有出处的断言。

### 8.3 需求单：复用 literature-request，不另建一本账

一行一篇，四列固定：`缺口位置（哪节哪句）｜文献（作者·年·题名·刊·DOI）｜这篇能填哪一句｜优先级`。

- P1 = 没它就写不了这一节；P2 = 只是更 solid。先只交 P1。
- 每条 DOI 上单前先跑 Crossref 核；核不到的写「无 DOI」并说明替代识别方式，或直接舍弃——不留裸条目让她去核。
- 落 `literature-request` 的 pdf 单，`project` 字段填 slug（如 `opportunity-recognition`），不带 `seminar:` 前缀——`stage` 直接按这个字段算余额。与项目取件共用同一本账，她一次取一批。

### 8.4 三档证据：写到哪一档就停

| 档 | 判据 | 动作 |
|---|---|---|
| 可写 | 有 PDF，能指到页码 | 直接写，带锚 |
| 可写但留空 | 只知道有这篇 / 有这版量表 | 写情境与机制，数字与题项标「待核」 |
| 不能写 | 连该引哪篇都不知道 | 停手出单，不往下写 |

**不许把第三档写成第二档的样子。** 空着比编着好——宁可让她看到「这段要 5 篇，现在 0 篇」，也不要给出一段读着顺、事后一条条核不出来的文字。

### 8.5 每阶段开工先落检索记录

三阶段每一阶段都是「搜索 + 建文」两件事，搜索要留痕——不然下次补检索只能重来。每段开工前先跑 `seminar search --stage <段号>` 建 `search/<段号>-<slug>.md`，四条固定：检索库与检索式原样、命中数、排除词（开工前定）、逐篇进不进的理由。四栏填了 `stage` 才记「齐」，空模板会报 `空模板 n/4`；缺记录的段，正文里的「可指页码」无法复核，按 8.4 第二档对待。

### 8.6 每版只报增量

新版交付报三行：新增已核句 N 处 / 新增系数 M 个 / 仍未核 K 处，再列这版补进来的文献。不重述上一版讲过的东西。旧版不另存，要回看改过什么翻 `CHANGELOG.md`，要整份退回用 `restore`。报字数时带篇章版本号（如「03 → v2」），因为每段各自累版本。

### 8.7 两条会撞车的规则

1. **段 3 与段 4 抢同一篇。** 一篇 2024 年的高影响实证既是段 3 的候选也是段 4 的候选。同一篇只在一处展开（系数放段 3），另一处只写一句交叉引用，不重复描述。
2. **「骨架不动」只有一种例外：** 新文献推翻了 8.2 里那句核心判断。这时算改稿不算增量，要显式声明改了哪一节、因为哪篇，并写进 `CHANGELOG.md`（`log --kind change`）。不声明就改的，一律按漂移处理。

## 九、入库：两个口，都走已有工具（2026-11-23 立）

拿到 PDF 只是「到手」，不是「能引」。两个口，别混：

**口一 · 文献（三轮都走这个）**

```bash
# 1. 接收登记（只进 inbox，不动主库）
python3 /home/ubuntu/.nanobot/workspace/skills/source-intake-governor/scripts/source_intake_governor.py \
  add --path <PDF 绝对路径> --batch <YYYY-MM-DD>

# 2. 升主库（先 --dry-run 看计划，再实跑；DOI / 作者 / 年卷页先 Crossref 核）
python3 /home/ubuntu/.nanobot/workspace/skills/source-registry-manager/scripts/source_registry_manager.py \
  add --path <PDF> --cite-key <key> --citation "<full citation>" --doi <10.xxxx/yyy> \
  --roles measurement-reference --used-in <slug> --anchors "p.7 定义句|p.12 Table 3 系数" --dry-run
```

升库口径（默认，不必逐篇问）：**第一轮理论经典 + 第二轮量表源 → 升主库**；**第三轮最新实证默认只登记 inbox、不升库**，除非它满足三条——会被反复引、提供不可替代的锚、不止用一次。转存到主库的用于写读数，只停在 inbox 的只能写情境与机制。

**口二 · 量表源（第二轮专用）**

量表源升完主库后还要进图，否则 02 段没有可引的版本节点：

```bash
# 1. 先把版本与题项（逐字）建进 scales registry（scale-version-cartographer 的活）
#    registry 落在 $BEE_KNOWLEDGE/sources/scales/registry/
#    （constructs.json / scale-versions.json / items.json）；
#    $BEE_KNOWLEDGE/sources/scales/registry/ 这个路径不存在
# 2. 再从 registry 拉进 bundle-graph，生成版本节点 + 题项
python3 /home/ubuntu/bundle-graph/bg/workbench.py \
  --vault $BEE_KNOWLEDGE/measurement/bundle-graph \
  versions          # 先看哪些版本「可入图」
python3 /home/ubuntu/bundle-graph/bg/workbench.py \
  --vault $BEE_KNOWLEDGE/measurement/bundle-graph \
  add-version --version-id <registry 版本 id> --construct <构念代码> --status alternate
```

02 段每版首次出现就写节点 id（如 `BR-Senyard2014-8`），后面写「这一版」；这样同一构念的几个版本不会在正文里长得一样、后台也能追到是哪一捆题。

**边界：** 量表源进库时建版本节点与题项，需要选版时就在共用库里建边、做逐题判读——库是复数模型共用的一份，不因为某一期讲义没有模型就不许有边。当期用不用这些边，按要不要选版决定，不预先禁建。

## 十、第二轮批量：02 段无人值守（2026-11-26 立）

24 个组织层构念的 `02-measurement.md` 走队列一条一条写，cron `seminar-round2-tick` 每 10 分钟领一条，一轮只做一条：

```bash
python3 ~/.nanobot/workspace/scripts/round2_next.py next          # 领条
seminar new <slug>                                               # 目录已存在则跳过，不覆盖
# 写 02-measurement.md（主表四列 + 每版一段 + 共同的病 ≤3 条 + 结论）
seminar check --only 02                                          # 到 PASS 才算完
python3 ~/.nanobot/workspace/scripts/round2_next.py done --slug <slug> --note "4,120 字 / 5 版"
```

队列 `seminars/_round2_queue.json`：`02-measurement.md` 超 3,000 字节视为已写；running 超 30 分钟算掉线、可重领；写不下去用 `fail --slug --reason`，看全局用 `status`。

**`next` 只吐三样：** `BUSY <slug>`（上一条还没收口，本轮不动作、不推送）／`QUEUE_EMPTY`（用 cron 工具删 job `cc5ec55a`）／一行 JSON（`slug` / `construct_id` / `has_dir` / `has_ref_list`，据此决定跳不跳 `seminar new`）。

**02 段另有三道硬闸（`check --only 02`）：** ① `refs/02-scales.md` 的 `[P1]` 行不够、或 cite-key 在 registry 里查不到，正文写完也只报「未开单」并记 EVIDENCE-WARN；② 每个 `##` 节首段 ≥30 字导语、不能以表格或列表开头；③ h2 号锚 ≥6 处 PDF 页码（`ANCHOR_MIN["02"]=6`，看条数不看卷期），banned 词、em dash、加粗小标题（bold_labels / bold_inline）、not-X-but-Y 须为 0，长句 >70 汉字超过 8 条即判结构 FAIL。

- 收口后推一行到飞书（本人 open_id `ou_1db5a116c768a094cef3fe7238c34aaf`），只推当期、不铺别期。
- 不 commit、不 push、不改 skill 脚本；队列清空自删 cron。
- 数字只取 PDF 或 registry，取不到写「未取到」。
- **已知缺陷（2026-11-26，已就地修补）：** `check` 的「待核 vs 账本」段曾崩——`seminar.py` 的 `ledger_evidence()` 把 `bee-knowledge/candidates/requests.json` 里 `got` 存成取件时间戳字符串的条目当 dict 取，抛 `AttributeError: 'str' object has no attribute 'get'`；实测 278 条里 57 条是字符串格式，不是早前记的两条。现已改成两种格式都能读；今后往账本写 `got` 仍可能混进字符串，改账本时保持 `{path, ...}` 对象。

### 10.1 个人层并行队列（2026-11-26 夜）

组织层与个人层各一条队列、同一套脚本，靠 `--queue` 分开：

```bash
python3 ~/.nanobot/workspace/scripts/round2_next.py next --queue _round2_queue_individual
seminar check --only 02
python3 ~/.nanobot/workspace/scripts/round2_next.py done --queue _round2_queue_individual --slug <slug> --note "4,099 字 / 9 版"
```

- cron `seminar-round2-tick-individual` 每 10 分钟一轮、一次只做一条；`BUSY` 不推送，`QUEUE_EMPTY` 按 `seminars/_round2_queue_individual.json` 里的 `job_id` 自删。
- 成功推一行 `<slug>｜02 段完成｜N 字｜M 版｜余 K 条`，失败写一句原因；不 commit、不 push、不改 skill 脚本。
- **层级判语按题项的评分者写，不按构念名想当然。** 个体层不等于自评：创新行为 Scott & Bruce (1994) 六题由主管评下属，Zhou & George (2001) 创造力 13 题也是主管评。写「员工自评」之前先翻原文看是谁打的勾。
- **个人层队列里禁用组织层话术。** 「单一知情人代答」「Rwg / ICC 聚合到企业层」这类句子只属组织层队列；写进个人层 02 段即判层级错位，判语改用「个体自评 / 主管评下属」这类直接说法。

**01 段的「待核」会堵住 02 段的 PASS。** PDF 已到库、01 段还挂着「待核」的，`check` 记 struct+1（账已取·文未更），02 段全项通过也报不出 PASS；修法是回写 01 段标记，不是改 02。这是通用闸门，不限某期。
