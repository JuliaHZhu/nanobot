---
name: scholar-card
description: 给学者建与维护人物档案卡（导师、第二导师候选、共同作者、期刊编委、会议召集人、答辩与招聘委员会成员）。当用户说「给 X 建张卡」「查一下这个人」「这人会怎么读我的稿」「找谁当第二导师」「这几位召集人分别是谁」「复核一下卡片」「清一下卡片」，或要为发邮件、开题、投稿做准备时激活。产出 Obsidian 兼容的 Markdown 卡，事实与推断分节，每条事实带来源与日期。不适用于：文献综述与找文献（走 reading-log / org-ai-scan）、写推荐信与人物报道、评价一个人的性格。
---

# scholar-card：学者档案卡

一张卡是一份「我下一步该做什么」的备忘，不是传记。凡是不能改变行动的字段都应砍掉。

## 1 什么时候用

用：

- 用户点名一个人，而目的是「我接下来该怎么做」。
- 用户给投稿对象建档（会议召集人、special issue 编辑、可能审稿的编委）。
- 用户说「复核一下」「清一下卡片」「这个人还在不在我射程里」。

不用：

- 文献综述、找文献、判断一篇值不值得读 → `reading-log` / `org-ai-scan`。
- 写推荐信、简历、人物报道 → 写作任务，不是调研任务。
- 用户只问「这人性格怎么样」→ 不答，转成「首次接触该怎么做」。

## 2 谁来做

我在对话里做，调 `scripts/` 下六个脚本。用户也能直接手跑，命令在下面全部给全。

取公开信息时调 `~/.local/bin/cfx`（反检测浏览器包装，camoufox-cli 0.8.0）。用绝对路径，因为它依赖一个不在 PATH 里的 node，且需要补 GTK 库。取数顺序和命令在 `references/search-playbook.md`。

## 3 东西放在哪

| 路径 | 是什么 | 能不能手改 |
|---|---|---|
| `~/.nanobot/workspace/people/<姓>-<名>.md` | 一张卡，一篇一个文件 | 能。改完跑 `validate.py` |
| `~/.nanobot/workspace/people/_人物索引.md` | 索引页，`index.py` 生成 | 不能，下次生成覆盖 |
| `~/.nanobot/workspace/skills/scholar-card/references/` | 口径：字段、来源、红线、搜索策略、浏览器速查 | 能 |
| `~/.nanobot/workspace/skills/scholar-card/assets/card-template.md` | 建卡模板 | 能，改完在临时目录跑一遍 `new_card.py` 确认没坏 |

环境变量 `PEOPLE_HOME` 可换卡片根目录（跑测试用）。

## 4 档位：先定厚度再动手

| 档 | 对象 | 填哪几组 | 默认复核间隔 | 单人耗时 |
|---|---|---|---|---|
| A | 导师、第二导师候选、投稿召集人 | 六组全填 + 事实/推断/待核 | 6 个月 | 40 分钟 |
| B | 可能审稿、可能给方法支持的人 | 第 1、3、5 组 | 12 个月 | 15 分钟 |
| C | 圈子外沿、被引者、竞争者 | 只留 `name`/`org`/`why`/`tier` | 24 个月 | 3 分钟 |

A 档合计上限 6 人。超了就是自己在收集信息，不是在用信息。

## 5 具体动作（按顺序，缺一步不算做完）

1. **定档**。先回答一句：这个人会出现在我哪一次具体行动里？答不出 → C 档，或者不做。
2. **按 `references/search-playbook.md` 的顺序取数**。铁律是先 API 后浏览器：Crossref → ORCID → 官网 → 编委/会议 → 致谢 → 基金。取不到就留空，空着就是盲区清单。单个 A 档卡上限 40 分钟，官网不超 3 页。
3. **建卡**：

```bash
cd ~/.nanobot/workspace/skills/scholar-card
python3 scripts/new_card.py --name "Cudennec Christophe" --tier A --org "Université de Tours" --why "ST59 召集人，稿子会落到他手里" --out ~/.nanobot/workspace/people
```

`--name` 按「姓 名」写（中文名写「姓 名」全名），文件名自动变 `cudennec-christophe.md`。已存在时不覆盖，直接报错退出。

4. **填卡**。字段口径看 `references/fields.md`，硬规矩看 `references/redlines.md`。事实一行一条，来源写在行末，格式唯一：

```
- 正文一句话〔类型：出处／YYYY-MM-DD〕
```

对：`- 2025 年 JPIM 那篇用 186 家波兰 SME 问卷，bricolage 影响战略学习能力〔论文：10.1111/jpim.12801／2026-12-10〕`

错：`- 他做 bricolage`（无来源无日期）、`- 他做 bricolage〔Crossref〕`（缺类型、出处、日期）、`- 〔听说〕他和 X 不合`（传言，红线）。

类型枚举：论文 / 学位论文 / 基金 / 官网 / 会议 / 数据库 / 邮件 / 当面。拿不准格式时：

```bash
python3 scripts/snippet.py 基金 --ref "NSFC 72xxxxxx"
```

5. **校验**：

```bash
python3 scripts/validate.py ~/.nanobot/workspace/people
```

ERROR 必须改完，warn 逐条判断，容忍的写进「待核」。单张卡填完认为可以用了，对它跑 `--strict`；不要全库常开，会把 warn 当失败的频率太高。

6. **看缺口**：

```bash
python3 scripts/report.py ~/.nanobot/workspace/people -o ~/.nanobot/workspace/people/_缺口报表.md
```

报表里「来源类型覆盖」为 0 的那一行，是本周的实际任务。「无行动项 = 是」的卡直接降档或删。

7. **更新索引**：

```bash
python3 scripts/index.py ~/.nanobot/workspace/people -o ~/.nanobot/workspace/people/_人物索引.md
```

8. **落行动项**。第 6 组「我的行动项」空着的卡不算做完。三个问题里至少有一个是「我可能错在哪」。

## 6 做到哪算完

- 卡片文件已落盘，`validate.py` 退出码 0。
- 索引页已重新生成，新卡在表里。
- A 档卡有至少一条「行动项」，且能回答「我下次见他问哪三句」。

## 7 判据

| 情况 | 算对 | 算错 |
|---|---|---|
| 来源 | 每条事实带〔来源｜日期〕 | 只有结论没有出处 |
| 分层 | 事实与推断分两节，推断带依据 | 混写，「我记得他做过 X」 |
| 越界 | 只写公开信息 | 写谁和谁不合、谁要走 |
| 评价 | 转成可操作表述 | 「这老师很难打交道」 |
| 厚度 | A 档 ≤6 人，其余降档 | 每人全字段 |
| 出口 | 有行动项与期限 | 填完就停 |

## 8 怎么验

```bash
cd ~/.nanobot/workspace/skills/scholar-card \
&& python3 scripts/validate.py ~/.nanobot/workspace/people \
&& python3 scripts/report.py ~/.nanobot/workspace/people \
&& python3 scripts/index.py ~/.nanobot/workspace/people -o ~/.nanobot/workspace/people/_人物索引.md \
&& head -12 ~/.nanobot/workspace/people/_人物索引.md
```

退出码 0 且表里有新卡，算通过。格式与红线三类边界错都能被抓：半角斜杠 → 「来源须为〔类型：出处／YYYY-MM-DD〕」；类型写成「项目」→ 「不在枚举内」；出处留空 → 「出处为空」；写「听说他和 X 不合」→ 「红线」。

## 9 复核与退役

每学期固定一天，只更新「合作面」和「余量」两组，其余不动：

```bash
python3 scripts/validate.py ~/.nanobot/workspace/people   # 看哪些 next_review 过期
```

- 过期卡改完事实后，把 frontmatter 的 `last_verified` 改成当天，`next_review` 按档位重算。
- 连续两个学期没动过、也不在任何行动项里的卡 → 降档或删（`rm` 卡片文件即可，索引会自己消失）。
- 只进不出是卡片库失控的唯一方式。
