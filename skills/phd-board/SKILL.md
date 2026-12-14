---
name: phd-board
description: 博士论文任务看板。管四件事：这一周做哪几张卡、今天到期什么、哪张被前置卡住、四周总工作量够不够。命令行读写数据，同时生成一个可拖拽的 HTML 看板（时间／重要性／项目三视图）。当用户说「看板」「这周做什么」「今天做什么」「排一下任务」「哪张卡卡住了」「生成看板」「加一张卡」「这张做完了」时激活。不适用于：日复盘与指令回溯（走 daily-instruction-retrospector）、OKR 与季度目标（memory/okr.md）。
---

# phd-board：博士论文任务看板

两套数据、一个看板：

| 文件 | 放什么 | 默认张数 |
|---|---|---|
| `~/.nanobot/workspace/board/tasks.json` | 在看板上的卡，`col` 为 `w1`–`w4`（周）或 `park`（停车场）、`done`（已完成） | 25 |
| `~/.nanobot/workspace/board/backlog.json` | 还没上板的里程碑任务：PD-01…PD-11、S-1.1…S-7.4 | 42 |
| `~/.nanobot/workspace/board/done.log` | 完成／撤销／挪动／上板日志，一行一条，制表符分隔 | 追加 |
| `~/.nanobot/workspace/board/任务看板.html` | `html` 命令生成，浏览器双击打开 | 生成物 |

两张表的来历：`tasks.json` 的 25 张卡来自 2026-12-08 包里的「四周任务卡」（`06_计划/四周任务卡.docx` 与 `07_任务看板/任务看板.html` 的 SEED）；`backlog.json` 的 42 项来自 `01_任务拆分/PD与SP23_任务拆分.docx`。改这两份 docx 不会自动同步，要重新导入。

计划锚点：`start = 2026-12-08`，每 7 天一周，`w1` = 12-08~12-14（周二起算，跟包内一致）。

## 1. 什么时候用

用：

- 他说「这周做什么」「今天做什么」「从哪张开始」→ `plan` / `week` / `today` / `next`。
- 他说「加一张卡」「这张做完了」「挪到下周」「降到 P2」「删掉」→ `add` / `done` / `mv` / `prio` / `rm`。
- 他说「看板打开给我」「生成看板」→ `html`，然后把 HTML 路径发给他。
- 他在浏览器里拖完、导出 JSON 丢过来 → `import`。

不用：

- 日复盘、昨天说了什么 → `daily-instruction-retrospector`。
- 季度目标、OKR → `memory/okr.md`。
- 研究判断（哪条链站不站得住）→ 不在这个 skill 里。

## 2. 谁来做

我在对话里调 `board.py`。不派子代理，不问他「要不要跑」，只在他要改内容时确认改哪张。

浏览器拖拽是他自己的动作，我不代做；他导出 JSON 之后我才 `import`。

## 3. 命令

脚本 `~/.nanobot/workspace/skills/phd-board/scripts/board.py`，所有命令都是 `python3 <该路径> <子命令>`。数据目录可用 `BOARD_HOME` 覆盖（测试时用，别指向真目录之外的地方）。

### 3.1 查

| 命令 | 作用 | 真实样例 |
|---|---|---|
| `plan` | 四周张数／完成数／P0 数／剩余工时 | `w1  2026-12-08~2026-12-14  8  0  8  4h25` |
| `week w1` | 某周全部卡＋合计工时 | 末尾 `10 张（完成 0），未完成 8 h 25 min` |
| `today` | 今天到期、已过期、接下来三张 | 今天 2026-12-08 列出 1-1、1-2 两张到期 |
| `next 3` | 现在就能动手的卡（前置全完成） | `1. 1-1  [w1] P0 15min  产出：封面` |
| `list [--week w1] [--tag PD] [--prio P0] [--done]` | 过滤列卡片 | 表头 `id 周 优先 分钟 截止 标签 任务 阻塞` |
| `show 1-1` | 一张卡的全部字段 | 逐行 `字段 值` |
| `stats` | 按列／标签／优先级计数 | `按列 w1:8 w2:5 w3:4 w4:4 park:4` |
| `blocked [--all]` | 被前置卡着的卡；`--all` 连 backlog 一起 | `PD-04  backlog  PD slides（10 页）  等 PD-02,PD-03` |
| `backlog [--wp WP1]` | 还没上板的 42 项 | 表头 `id WP 分钟 产出 依赖 任务` |
| `log -n 20` | 最近的操作日志 | `2026-12-08T18:34 done 2-6 测试卡改名` |
| `check` | 体检：id 重复、列非法、日期解不出、依赖指向不存在 | `✓ 25 张卡全部合法（id、列、优先级、日期、依赖、分钟）` |

### 3.2 改

```bash
python3 ~/.nanobot/workspace/skills/phd-board/scripts/board.py add --title "写 6 个构念的题项" --output "问卷 v0.5" --min 90 --tag SP23 --week w2 --prio P0 --due 12-14
python3 ~/.nanobot/workspace/skills/phd-board/scripts/board.py update 2-1 --min 120 --title "写 6 个构念的题项（含反向题）"
python3 ~/.nanobot/workspace/skills/phd-board/scripts/board.py done 1-1 1-2
python3 ~/.nanobot/workspace/skills/phd-board/scripts/board.py undo 1-1
python3 ~/.nanobot/workspace/skills/phd-board/scripts/board.py mv w3 2-4 2-5
python3 ~/.nanobot/workspace/skills/phd-board/scripts/board.py prio P2 P-1
python3 ~/.nanobot/workspace/skills/phd-board/scripts/board.py rm P-4
python3 ~/.nanobot/workspace/skills/phd-board/scripts/board.py pull S-1.1 S-1.2 --week w1 --prio P0
```

- `add` 不给 `--id` 时按周自动编号：w1→`1-n`、w2→`2-n`、w3→`3-n`、w4→`4-n`、park→`p-n`。
- `mv` 的位置参数顺序是**先目标列、后 id**：`mv w3 2-4`。
- `done` 会把卡挪进 `done` 列并记住原来在哪一列，`undo` 按记忆退回。
- `pull` 把 backlog 里的项搬上板并从 `backlog.json` 删除；搬完它就有了周和优先级。

### 3.3 看板 HTML

```bash
python3 ~/.nanobot/workspace/skills/phd-board/scripts/board.py html
# → 写好 /home/ubuntu/.nanobot/workspace/board/任务看板.html（25 张卡，20912 字节）
```

- 三个视图：时间（w1–w4／停车场／已完成）、重要性（P0–P3／未定／已完成）、项目（按 PC／SP23 等标签）。
- 拖拽换列、双击标题改字、双击优先级循环 P0→P1→P2→P3→未定、勾选完成、`×` 删除。
- 浏览器改动只存在 localStorage（key `phd-board-v2`），换电脑或清缓存就没了。点「导出 JSON」拿到文件，再跑 `import`：

```bash
python3 ~/.nanobot/workspace/skills/phd-board/scripts/board.py import ~/Downloads/tasks-export-2026-12-08T19-00.json
# → 导入完成：新增 0，更新 25，删除 1
```

- 文件里的 `version` 与他浏览器里存的 `base` 不一致时，页面顶部出现横幅，两个按钮：「按文件覆盖」或「先导出再覆盖」。别让他直接覆盖丢了拖拽结果。

## 4. 每周怎么跑（照这个顺序）

1. **周一（或他问「这周做什么」）**：`plan` 看四周工时，`week w1` 看第一周清单。
2. **每天开口**：`today`。有过期卡先报过期，再报今天到期。
3. **他问「现在做哪张」**：`next 3`，只报三张，附分钟数。
4. **做完一张**：`done <id>`，然后 `next 1` 报下一张。
5. **周末**：`stats` 与 `log -n 20`，报「这周完成几张、哪些挪了周、哪些还在停车场」。
6. **他改了浏览器里的卡**：拿到导出 JSON → `import` → 重新 `html` 生成一份新的发给他。

## 5. 判据

| 情况 | 算对 | 算错 |
|---|---|---|
| 报「今天做什么」 | 先报过期与今天到期，再给 `next` 三张，每张带分钟 | 把 25 张全列一遍 |
| 上板 | 一次只拉 1–3 项，问到周和优先级再拉 | 把 42 项全 pull 上板，看板当场爆掉 |
| 完成 | `done` 之后再 `next 1`，给下一张 | 只说「收到」 |
| 数据冲突 | 浏览器导出与文件不一致时先问「按导出覆盖，还是我这边更新的保留」 | 直接覆盖不问 |
| 工时 | 分钟换算成 `xh yy`，保留分钟 | 四舍五入成「大概 4 小时」 |
| 找不到卡 | `board.py show <id>` 确认后再说「没有这张」 | 凭记忆答 |
| 依赖 | 前置没完成的卡不进 `next`；报的时候说「等 X」 | 把被卡住的卡排到第一位 |
| HTML 交付 | 生成后把绝对路径发给他，并说明「浏览器改动只存本地」 | 说「看板更新了」不给路径 |

## 6. 怎么验

```bash
cd ~/.nanobot/workspace/skills/phd-board/scripts
python3 board.py check            # 必须输出 ✓ …全部合法，退出码 0
python3 board.py plan             # 必须打出 w1–w4 + park 五行
python3 board.py html             # 必须写出 HTML，字节数 > 15000
ls -l ~/.nanobot/workspace/board/任务看板.html
```

再验一次 HTML 里的数据是活的（`PATH` 里要有 node，位于 `~/.local/node/bin`）：

```bash
export PATH=$HOME/.local/node/bin:$PATH
node -e 'const t=require("fs").readFileSync(process.env.HOME+"/.nanobot/workspace/board/任务看板.html","utf8");const d=JSON.parse(t.match(/const DATA = (\{[\s\S]*?\});\n/)[1]);console.log(d.cards.length,d.weeks.length,d.version)'
```

输出应是 `25 4 r<n>`：25 张卡、4 个周列、版本号跟 `tasks.json` 一致。占位符 `__DATA__`／`__TITLE__` 若还在文件里，说明 `html` 没跑成。

## 7. 已知边界

- 周锚点写死在 `tasks.json` 的 `plan.start`；要改起始日期，改这个字段后重跑 `html`，`w1` 的日期区间会跟着变。
- `backlog.json` 里 `min = 0` 的项表示原表写的是「1 周」「8–10 周」这类跨度，原文留在 `est` 字段；换算成分钟没有意义，别拿它算工时。
- 依赖里的 backlog id（例如 `PD-01`）不会因为板上没有这张卡而自动消失，`blocked --all` 会一直显示它们；这是对的，PD 没做就是没做。
- 看板删除只删本地卡片，`done.log` 里留着记录，要恢复就用 `add` 重建或从 git 历史取 `tasks.json`。
