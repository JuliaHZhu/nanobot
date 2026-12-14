---
name: skill-manual
description: Skill 架构说明书。解释 skill 是什么、怎么被加载、目录与 frontmatter 规则、正文该怎么写、什么该写 AGENTS.md 而不是 skill。当我们提到 skill、SKILL.md、写一个新 skill、改现有 skill、安装/移植别处的 skill、或者问「这个规则为什么没生效」时，先读这份再看具体情况。
---

# Skill 架构说明书

## 0. 一句话

**Skill = 一个目录 + 一份 `SKILL.md`，写给两种读者：LLM 用来执行，人用来审阅和修改。**

## 1. 加载机制（决定一切写法）

| 事实 | 含义 |
|---|---|
| 系统提示里只列出每个 skill 的 **name + description + 路径** | description 是唯一的「会不会被想起」的匹配面 |
| `SKILL.md` 正文 **不会**自动进上下文 | 要显式 `read_file` 才加载 |
| frontmatter 写 `always: true` 的 skill 例外 | 少数基础层用（如 filestates），不要滥用 |
| `scripts/`、`references/`、`templates/`、`assets/` 都不自动加载 | 正文里写清「需要时读哪个文件」 |

推论：
1. **description 写不好 = 这个 skill 等于不存在。**
2. 正文写得再细，没被触发也没用。
3. 真正每次都要生效的规则，**不能只写在 skill 里**（见 §6）。

## 2. 目录结构

```
skills/<skill-name>/
├── SKILL.md          # 必需
├── scripts/          # 可选：可执行脚本（确定性动作）
├── references/       # 可选：长文档、细则、数据表
├── templates/        # 可选：输出模板
└── assets/           # 可选：图片、示例文件
```

规则：
- 一个 skill 一件事。名字用 `小写-连字符`。
- 超过 60 行的细节 → 放 `references/`，正文只留入口和判断规则。
- 需要确定性计算/批量处理的 → 写成 `scripts/` 下的脚本，正文写调用方式，不要让人（和 LLM）手算。

## 3. frontmatter 规则

```yaml
---
name: skill-manual
description: 做什么 + 什么时候用（含触发词）+ 不适用于什么
---
```

| 字段 | 规则 |
|---|---|
| `name` | 与目录名一致，小写连字符 |
| `description` | 唯一被默认看见的部分。**写清三件事：这是什么、什么话/场景该用它、什么情况不该用** |
| YAML 引号 | description 里含冒号（如「不适用于：X」以外的英文冒号、URL、`name: value`）必须整体加引号，裸写会被解析器截断 |
| `license` / `always` / 其他 | 可选；`always: true` 慎用 |

description 的反模式：
- ❌ 「一个有用的工具」（没有触发词，永远不会被想到）
- ❌ 只有功能没有场景（「管理文献」→ 应该写「当用户说入库/收 PDF/这批文件时」）
- ✅ 「X 是什么。当用户说 A / B / C，或提到 D 时激活。不适用于 E。」

## 4. 正文写法

顺序固定：**触发场景 → 正向动作 → 判据/自检**。

写法要求：
1. 每条规则能被执行，不写「要注意质量」这类空话。
2. 命令、路径、字段名写全，能直接复制。
3. 表格优先于长段落；列表优先于散文。
4. 只写这个 skill 需要的东西，不抄通用常识。
5. 有反模式就给对照（❌ / ✅），比只给正例有用。
6. 不写「AI 应该保持专业」这类无法验证的句子。

长度：正文超过 ~150 行就要考虑拆到 `references/`。

## 5. 双读者的取舍

| 读者 | 关心什么 | 写法含义 |
|---|---|---|
| LLM | 什么时候触发、按什么顺序做、做完怎么算对 | 指令化、判据明确、少比喻 |
| 人 | 这规则为什么存在、怎么改、改哪里 | 有背景一句话、有边界、有反模式 |

两者冲突时：**先保证 LLM 能执行**，再用一句话补「为什么」，别写成长篇论述。

## 6. 常驻规则 vs skill

| 需求 | 放哪 |
|---|---|
| 每次对话都必须遵守（格式、铁律、禁令） | `AGENTS.md` |
| 用户偏好、背景、身份 | `USER.md` |
| 特定任务才需要的流程 | `skills/<name>/SKILL.md` |
| 需要跨会话累积的事实 | `memory/MEMORY.md`（由 Dream 管理，不手改） |

判据：**「如果这次没触发，会不会出错？」会 → 写 AGENTS.md。** 只在 AGENTS.md 写「什么时候读哪个 skill」，不搬 skill 正文进去。

## 7. 现存两种写法（实际观察）

| 风格 | 样子 | 例子 |
|---|---|---|
| frontmatter | `--- name/description ---` 开头 | `karpathy-guidelines`、`filestates` |
| 标题式 | `# name` + `## Description` | `bee-hunt` 等早期 skill |

新写一律用 **frontmatter**：只有它能被系统提示解析出 name/description，标题式等于放弃被自动发现。

## 8. 验收清单

新建或改完一个 skill，逐条过：

1. [ ] 目录名 = frontmatter `name`
2. [ ] description 含触发词，且写了不适用场景
3. [ ] 正文有「什么时候用」的开头段
4. [ ] 每条规则可执行，有判据或自检
5. [ ] 路径/命令/字段名与实际文件一致（跑一遍）
6. [ ] 引用的 `references/`、`scripts/` 文件真实存在
7. [ ] 需要每次生效的规则，已同步进 `AGENTS.md`
8. [ ] 没有和现有 skill 重复（先 `grep` 现有 skills）
9. [ ] 正文 ≤ ~150 行，细则已下沉
10. [ ] 人能读懂：不看对话也知道这 skill 干什么
11. [ ] 判据型 skill 跑 `python3 skills/text-to-skill-forge/scripts/forge.py check <dir>`，P0=0

## 9. 反模式

1. **规则只写进 skill，指望每次生效。** → 不触发就等于不存在。
2. **description 不写触发词。** → 永远不会被想起来。
3. **一个 skill 装五件事。** → 触发变模糊，正文变成手册。
4. **正文抄通用知识。** → 占上下文，不增加执行精度。
5. **用 skill 存放状态数据。** → 数据放 `lexicon.md` 这类专门文件，skill 只写规则。
6. **跨框架 skill 直接照搬。** → Claude Code / Codex / OpenClaw 的结构与依赖不同，先读结构、适配后再装；差异不明就问用户。

## 10. 自检

- 我刚说的这条规则，是「每次必须生效」还是「特定任务才需要」？
- 这个 skill 的 description，别人（或未来的我）能凭它判断该不该读吗？
- 正文里的路径，我实际验证过存在吗？
