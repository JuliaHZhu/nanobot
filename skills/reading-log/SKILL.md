---
name: reading-log
description: 私人阅读台账。管三件事：待读是清单、在读是当前那一篇、已读带笔记，并与本地 nanobot citation 图同步。当用户说「记一下我要读这篇」「加进待读」「这篇读完了」「写篇笔记」「我现在读什么」「读过哪些」「补进 citation」时激活。不适用于：文献检索与筛选（走 org-ai-scan）、构念定义与量表核验（走 library 那边）。
---

# reading-log

## 1. 什么时候用

用：

- 用户给一个 arXiv 编号或 DOI（只给标题时，先用标题在 citation 图里查到 DOI，或让他补编号），说「加进来」「待读」「记一下」。
- 用户说「读完了」「写篇笔记」「标成已读」。
- 用户问「待读有哪些」「读过哪些」「那篇读到哪了」。
- 用户说「同步 citation」「图里有没有这篇」。

不用：

- 找文献、扫 arXiv、判断一篇值不值得读（那是 `org-ai-scan`）。
- 构念定义句、量表题项核验（那是库，逐字回 PDF 原页，台账只记「读过了」和「结论是什么」）。
- 管理 PDF 文件本身。默认只记路径，不搬、不改名、不删；例外只有两个：`fetch` 会写新 PDF 到 `reading-log/papers/`，`drop --purge` 会删条目指向的那个 PDF。

## 2. 谁来做

我在对话里做，调 `scripts/reading.py`。用户也可以直接跑，命令全在下面，不需要我在场。

## 3. 东西放在哪

| 路径 | 是什么 | 能不能手改 |
|---|---|---|
| `~/.nanobot/workspace/reading-log/reading-log.json` | 唯一真值，所有条目 | 能，但改完要跑 `render` |
| `~/.nanobot/workspace/reading-log/TODO.md` | 待读清单（一条一行，兼 build 借鉴的条目行尾标出来）+ 在读，脚本生成 | 不能，下次保存会覆盖 |
| `~/.nanobot/workspace/reading-log/READ.md` | 已读表，脚本生成 | 不能，同上 |
| `~/.nanobot/workspace/reading-log/INDEX.md` | **索引卡**：简称 ↔ key 对照，脚本生成 | 不能，同上 |
| `~/.nanobot/workspace/reading-log/notes/<key>.md` | 一篇一个笔记 | 能，这是给人写的 |
| `~/.nanobot/workspace/citations/citations.sqlite3` | citation 图，`sync` 写这里 | 不能 |

环境变量 `READING_LOG_ROOT` 可换台账根目录（跑测试时用）。

## 4. 一条记录长什么样

```json
{
 "key": "ghosh2026-frontier-autolab",
 "arxiv_id": "2609.36739",
 "doi": "10.48550/arXiv.2609.36739",
 "title": "Frontier Autolab: Organizational Memory, Adversarial Dissent and Temporal Leakage ...",
 "authors": ["Bravish Ghosh"],
 "year": "2026",
 "venue": "arXiv",
 "status": "todo",
 "added": "2026-12-06",
 "started": null,
 "finished": null,
 "why": "看见不改 → G1/G2/G3 三个数",
 "tags": ["sandbox"],
 "file": "/home/ubuntu/.nanobot/workspace/sandbox/refs/papers/2609.36739.pdf",
 "rating": null,
 "synced": null
}
```

`status` 只有三个值：`todo` / `reading` / `read`。写别的值 `check` 会报错。

`tags` 只收白名单里的六个：`sandbox`（沙盒）、`thesis`（大论文）、`sp`（小论文）、`review`（综述写作）、`method`（测量、回测、验证）、`concept`（概念与理论）。加新标签先改脚本里的 `TAGS`，不许临时造词。

## 5. 命令

全部命令先 `cd ~/.nanobot/workspace`，然后 `python3 skills/reading-log/scripts/reading.py <子命令>`。`cd` 只是为了下面这些相对路径能直接复制；台账根目录在脚本里已是绝对路径 `~/.nanobot/workspace/reading-log`，不依赖当前目录。

跑之前确认两件：① `python3` 能用（系统 3.14 即可）；② `~/nanobot/.venv/bin/python` 存在（只有 `ingest` 调它，抽 PDF 参考文献的包装在里面）。

### 5.1 加一条到待读

```bash
python3 skills/reading-log/scripts/reading.py add 2612.03791 \
  --why "回测比结构，要有两条基准线" --tag method \
  --file /home/ubuntu/.nanobot/workspace/sandbox/refs/papers/2612.03791.pdf
```

- 第一个参数只认三种：arXiv 编号（`2612.03791`）、arXiv 的 DOI（`10.48550/arXiv.2612.03791`）、出版商 DOI（`10.1177/00018392261484887`）。
- 给 arXiv 编号时自动抓标题、作者、年份（一次网络请求，失败共试 3 次，间隔递增）。抓不到就用 `--title` / `--author` / `--year` 手填。
- 给 DOI 时先看图里有没有这个 DOI，有就直接取 key、标题、年份，一个字段都不用填；没有就必须带 `--title` 和 `--author`。
- key 的生成规则：第一作者姓小写 + 年份 + 标题前三个非虚词，例 `ghosh2026-frontier-autolab`。**如果图里已有同一篇**（同姓氏同年份，标题只保留字母数字后的前 60 字符完全相同），自动沿用图里那个 key，打印「沿用图里已有的 key」。这条是防止同一篇在图上挂两个节点。
- 已在台账里的条目会拒绝添加，并报出它现在的状态。
- 从图里取元数据时只拿到 key、标题、年份，`authors` 与 `venue` 会是空。要它们就用 `--author` / `--venue` 补。

### 5.2 看

```bash
python3 skills/reading-log/scripts/reading.py list                  # 全部
python3 skills/reading-log/scripts/reading.py list --status todo    # 只看待读
python3 skills/reading-log/scripts/reading.py show ghosh2026        # 一条的全部字段 + 笔记前 40 行
```

`show` 的 key 可以只写一段，唯一命中就行；命中多条会要求给完整 key。

### 5.3 改状态

```bash
python3 skills/reading-log/scripts/reading.py start <key>                        # todo → reading，记开工日
python3 skills/reading-log/scripts/reading.py done  <key> --rating 4             # → read，记读完日，建笔记模板
python3 skills/reading-log/scripts/reading.py done  <key> --date 2026-12-01      # 补记以前的读完日
```

`done` 只在笔记不存在时建模板，已存在的不覆盖。

### 5.4 笔记

```bash
python3 skills/reading-log/scripts/reading.py note <key>     # 打印笔记路径，不存在就建空模板
```

模板四节：一句结论、原句（verbatim 带页码）、能用在哪、存疑。原句必须从 PDF 抄，不许转述，这条跟量表那个口径一致。

### 5.5 删

```bash
python3 skills/reading-log/scripts/reading.py drop <key>                    # 只从台账拿掉，PDF 与笔记留着
python3 skills/reading-log/scripts/reading.py drop <key> --purge             # 连 PDF、笔记、图上的节点和边一起清
python3 skills/reading-log/scripts/reading.py drop <key> --purge --force     # 已读条目也能这样删
```

`--purge` 会依次清：台账条目 → `file` 指向的 PDF → `notes/<key>.md` → citation 图的 `edges`（src 或 dst 是这个 key）→ `sources` 那一行。清完打一行「一并清掉：…」，列出具体路径和图上删了几个节点、几条边。

已读条目不加 `--force` 拒绝删；加了 `--force` 能删，但它的笔记文件仍留在磁盘上，只从台账和图里拿掉。这条是防手滑：读过的记录比 PDF 贵。

### 5.6 同步进 citation 图

```bash
python3 skills/reading-log/scripts/reading.py sync --dry-run   # 先看会发生什么
python3 skills/reading-log/scripts/reading.py sync
```

三条硬规矩：

1. **只插缺失、只补空字段。** 已在图里的条目，只在它的 doi / title / year 为空时才写。
2. **绝不调用 `nanobot citation ingest`。** ingest 对每条记录跑 `replace_edges`，台账记录没有参考文献列表，一跑就把这篇已有的边清空。
3. **不碰 edges 表。** 台账管节点，引用边由 `org-ai-scan` 那边的 `ingest_refs.py` 管。

没有 DOI 也没有 arXiv 编号的条目会被跳过并报出来，因为它在图上没有可对外的身份；这种条目存在时 `sync` 退出码是 1（不算错误，但要你看见）。

输出格式：`台账 N 条｜新增 a｜补空字段 b｜已存在不动 c｜无 DOI 跳过 d`；`--dry-run` 时行首多一个 `[dry-run] `。下面逐条列 `+ key`（新增）、`~ key（补 doi）`、`! key`（跳过）。

### 5.7 取原文

```bash
python3 skills/reading-log/scripts/reading.py fetch --all                 # 所有还没有 PDF 的条目
python3 skills/reading-log/scripts/reading.py fetch --all --status todo    # 只下待读
python3 skills/reading-log/scripts/reading.py fetch <key> <key>            # 指定几条
```

- 存到 `reading-log/papers/<key>.pdf`，文件名用 key，不用 arXiv 编号，跟台账一一对应。
- 条目已经有 `file` 且文件存在时跳过，不重复下。要重下先手动删那个文件。
- 文件头不是 `%PDF` 就当下载失败，重试两次（共 3 次尝试），仍失败报 `FAIL`，不写 `file`。
- 没有 arXiv 编号的条目不下载，报 `skip`。
- 末行固定打 `下载 a｜跳过 b｜失败 c`；有失败时退出码 1。

### 5.8 把引用的边接进图

```bash
python3 skills/reading-log/scripts/reading.py ingest --dry-run
python3 skills/reading-log/scripts/reading.py ingest
```

做的事：把台账里所有指向现存 PDF 的条目建软链到 `reading-log/.work/`，调 `org-ai-scan` 的 `ingest_refs.py` 抽参考文献，匹配已有节点，然后**只插不删**地写进 `edges` 表。重复跑不会重复插边。

**已知限制（2026-12-06 实测）**：只抽 DOI 这条路，46 篇里只有 14 篇的参考文献区能抽出 DOI（共 260 个），匹配到 registry 的只有 1 个。剩下 32 篇一个 DOI 都抽不到，因为 ACL / NeurIPS 惯例是只写作者、年份、标题，不写 DOI。**这不是「没引用」，是这条路抽不出来。** 补召回走 `skills/org-ai-scan/scripts/refs_crossref.py`（全程 Crossref，不碰 OpenAlex）：先用本地标题匹配，再把剩下的参考文献条目逐条问 Crossref 要 DOI。

**要跑两轮才收敛**：第一轮把新节点建进库后，库里的标题变多，第二轮本地匹配又能多找到一批边。2026-12-06 实测：第一轮 194 条（本地 24 + Crossref 176）、新建 170 个节点；第二轮再补 56 条；第三轮 0 条，图稳定在 `sources` 1709、`edges` 2462（开工前 1539 / 2212，合计新增 170 节点、250 条边）。末尾的「0 条」就是收敛信号。

```bash
cd ~/.nanobot/workspace
~/nanobot/.venv/bin/python skills/org-ai-scan/scripts/refs_crossref.py \
  --ledger reading-log/reading-log.json \
  --db citations/citations.sqlite3 \
  --out reading-log/.work/crossref_refs.jsonl \
  --add-nodes --dry-run
```

末行形如 `[dry-run] [done] 46 papers, 24 local edges, 1399 crossref lookups, 176 crossref edges, 170 new nodes, 0 edges`。去掉 `--dry-run` 再跑一次才写库（走缓存，几秒）。不带 `--add-nodes` 时只连已有节点，库里没有的一律丢弃。

抽 DOI 那条老路仍可用，命令如下，但对 ACL / NeurIPS 风格的论文只能拿到很少：

```bash
cd ~/.nanobot/workspace
~/nanobot/.venv/bin/python skills/org-ai-scan/scripts/ingest_refs.py \
  --pdfs reading-log/.work --meta reading-log/.work/meta.json \
  --keymap reading-log/.work/keymap.json --db citations/citations.sqlite3 \
  --out /tmp/refs_check.jsonl 2>&1 | tail -1
```

末行应打 `[done] 46 papers, 260 DOIs in reference regions, 1 matched to registry`。

### 5.9 体检

```bash
python3 skills/reading-log/scripts/reading.py check
```

查十件事，分三档：

**报错（`[error]`，退出码 1）**：key 重复、DOI 重复、`status` 不是三个合法值之一、已读缺 `finished` 日期。

**警告（`[warn]`，退出码仍为 0）**：在读缺 `started` 日期、已读缺笔记文件、有笔记但状态不是已读、`file` 指向的路径不存在、citation 图文件本身不存在。

**不算错但要点名**：条目不在 citation 图里。已读的不在图里算 `[warn]`（提示跑 `sync`），未读的不在图里不报，只在末行统计成「未入图 N」。

末行固定打印：`台账 N 条｜已读 N｜在读 N｜待读 N｜未入图 N｜警告 N｜错误 N`。

### 5.10 重写视图

```bash
python3 skills/reading-log/scripts/reading.py render
```

把 `reading-log.json` 重写成 `TODO.md`、`READ.md` 与 `INDEX.md` 三份。手改过 json 之后必须跑一次，否则三份 md 还是旧的。其他命令（add / start / done / drop）会自动重建，不用手动跑。

`TODO.md` 只一段，不分两个清单：84 条都是研究文献，一条一条排。区别只标在行尾：`tags` 里有 `sandbox` 的，行尾加「兼 build 借鉴」，意思是这条除了拿来做研究，还要从里面抽能照着搭沙盒的实现。现在 22 条带这个标记。

第三行固定写一行总账：「待读 N 条，其中 M 条兼作 build 借鉴」。改标记规则就改 `render()` 里的 `is_build()`，不要手改 md。

### 5.11 索引卡（叫法 ↔ key）

```bash
python3 skills/reading-log/scripts/reading.py index
```

写 `reading-log/INDEX.md`，只干一件事：让人用「嘴上叫的名字」找到台账里的 key。生成规则：

1. **简称** = 第一作者姓首字母大写 + 年，例如 `gama2023-artificial-intelligence-innovation` → `Gama2023`。
2. 同姓同年撞车时，按 key 字典序加小写字母：`chen2026-benchmarking-llms-community` → `Chen2026`，`chen2026-human-simulation-interaction` → `Chen2026b`。
3. **别名**列从笔记头部的 `- 别名:` 行读，把老大平时的叫法（例如 `Gama2023_研究地图`）写进去。新建笔记时模板自带这一行。
4. 表按简称字母序排（等于按姓氏排），像图书馆卡片。

什么时候用：

- 老大说一个名字你不敢确定是哪篇 —— 先 `grep -i "<名字>" reading-log/INDEX.md`，命中看 key 列。
- 要改 key 或改名之前，先看这张卡，确认没有别人的别名挂在它上面。
- 不要手改 `INDEX.md`；要加叫法就改笔记头的别名行，再跑 `index`。

判据：表里行数 = 台账条目数；`check` 不会报「INDEX.md 少 N 条」。


## 6. 做到哪算完

1. `reading-log.json` 落盘，条目字段完整（`check` 零错误）。
2. `TODO.md` 与 `READ.md` 已重写，跟台账一致。
3. 该同步的已同步：有 DOI（或 arXiv 编号）的条目都在 citation 图里；`check` 末行的「未入图 N」只允许是「既无 DOI 也无 arXiv 编号」的那些。
4. 读完的条目有笔记文件，四节都在。

## 7. 判据

| 情况 | 算对 | 算错 |
|---|---|---|
| key | 沿用图里已有的 key | 同一篇在台账和图里各有一套 key |
| 加入 | 抓不到标题就报错，不落空壳 | 先落一条只有编号的条目，回头再补 |
| 笔记 | 原句从 PDF 抄，带页码 | 把摘要改写成自己的话当「原句」 |
| 同步 | 只插缺失、补空字段 | 图里已有的节点被台账覆盖 |
| 删除 | 待读 `--purge` 连副本、笔记、图上的节点和边一起删；已读要 `--force`，且笔记保留 | 用 SQL 的 `like '前缀%'` 批量删（2026-12-06 就是这样误删过一个真节点的，见 `citations/NOTES.md`） |

边界情况：

- **抓不到 arXiv 元数据**（网络断、编号写错）：报错退出，不写条目。编号写错时 arXiv 返回 0 条 entry，跟网络失败在处理上一样，都是「抓不到」。
- **同一篇先加 arXiv 编号、后来又想用 DOI 加一遍**：第二次会被「已经在台账里」挡住。
- **`file` 指向的 PDF 后来挪走了**：`check` 报 warn，不自动修，因为台账不知道它挪到哪。

## 8. 怎么验

```bash
cd ~/.nanobot/workspace
python3 skills/reading-log/scripts/reading.py check; echo "exit=$?"
python3 - <<'EOF'
import json, sqlite3
d = json.load(open('/home/ubuntu/.nanobot/workspace/reading-log/reading-log.json'))
con = sqlite3.connect('/home/ubuntu/.nanobot/workspace/citations/citations.sqlite3')
graph = {r[0] for r in con.execute('select key from sources')}
print('台账', len(d['items']), '已读', sum(r['status']=='read' for r in d['items']))
print('不在图里', [r['key'] for r in d['items'] if r['key'] not in graph])
EOF
```

第一条 `exit=0` 且没有 `[error]`；第二条最后一行是空列表 `[]`。

## 9. 和另外两个东西的分工

| 谁 | 管什么 | 不管什么 |
|---|---|---|
| `reading-log`（本 skill） | 我要不要读、读到哪、读完得出了什么 | 文献从哪来、值不值得读 |
| `org-ai-scan` | 扫 arXiv、挑候选、建 citation 的边 | 我读没读、笔记写了什么 |
| `sandbox/refs` | 沙盒专用的那几篇 PDF 和改法 | 阅读状态 |

三边共用的只有 cite_key 一套命名，所以 `reading-log` 的 `add` 会先去图里找现成的 key。
