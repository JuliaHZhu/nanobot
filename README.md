# nanobot · 组织行为学科研特化版

把通用 agent 框架裁成一台**科研驾驶舱**：只服务组织行为学的构念、量表、文献与证据，不为演示、不为通用助手。

基于 [HKUDS/nanobot](https://github.com/HKUDS/nanobot)（MIT），起点 `93f878f`。

## 为什么改

通用的 agent 框架默认三件事，而这三件事在科研里都是负债：

| 默认做法 | 问题 | 本版的做法 |
|---|---|---|
| 记忆靠模型总结后**原地改写** | 摘要会盖掉原文；改错的结论无法追溯 | 只追加的证据账本，结论是**现算的读数** |
| 置信是「记住 / 没记住」 | 科研的常态是「证据在攒，尚未定论」 | 四档堆叠置信：`speculative → suggestive → provisional → verified` |
| 什么都要模型判断 | 找原文、判重、排序都是确定性问题 | **能本地算的本地算**，模型只拿到过滤后的几条 |

三条公理：**真相只追加，视图可重算，`verified` 只能由人盖。**

## 与上游的差异

**删掉的（约 29 万行）**

- 原生 TUI（Bun 全屏终端）与桌面外壳
- WebUI（React/Vite 前端 17.8 万行 + 服务端 2.3 万行）
- 发布机器（PyPI 签名、原生 wheel、CI 范围判定、5 个 workflow）

**新增的（约 5 千行）**

| 部件 | 作用 | 存在哪里 |
|---|---|---|
| 证据账本 | 原文引用 + 四档置信 + 待盖章/待复核队列 | `<workspace>/evidence/evidence.sqlite3` |
| 本地检索 | 倒排 + BM25，中文按二元组，字段过滤 | 同上，内存索引 |
| 规则包 | 每日一包，挂载**硬上限 10 席**，存活晋升 | `<workspace>/rules/packs/YYYY-MM-DD.md` |
| 技能检索 | 按任务/名字/章节找 skill，可按章读厚 skill | 读 `<workspace>/skills/` |
| 分支复盘 | 在某个事件处 fork，两个未来并排比读数，**永不合并** | `<workspace>/branches/<name>/` |
| 策略战绩 | 追加式胜负记录，用 Wilson 下界排序 | `<workspace>/strategies/strategies.sqlite3` |
| 引文图 | PageRank / HITS / 共被引 / 结构状态（混沌是状态） | `<workspace>/citations/citations.sqlite3` |
| 技能调用回显 | 每轮结束显示用了哪个 skill，或 `none` | 终端 |

## 快速开始（Ubuntu）

```bash
git clone https://github.com/JuliaHZhu/nanobot.git
cd nanobot
uv venv && uv pip install -e ".[dev]"

nanobot onboard --wizard      # 或手改 ~/.nanobot/config.json
nanobot agent                 # 终端对话
nanobot gateway               # 后台常驻（飞书等渠道 + cron）
```

不需要 bun、node、Rust 工具链——前端和 TUI 已经删掉。

## 命令地图

```bash
# 对话
nanobot agent                       # 终端
nanobot gateway                     # 常驻渠道

# 证据
nanobot evidence list                # 所有目标 + 档位 + 计数
nanobot evidence show <target>       # 自证报告：档位 + 逐条原文
nanobot evidence review [--stale 90] # 待盖章 / 待复核
nanobot evidence stamp <target>      # 你盖章 → verified（唯一入口）
# 分支 / 策略 / 引文
nanobot branch fork <name> [--at N]
nanobot branch compare <target>
nanobot strategy record <名> -o win|loss -c "一句话"
nanobot strategy list               # 按证据排序，不是胜率
nanobot strategy avoid              # 沉淀下来的禁区
nanobot citation ingest export.jsonl
nanobot citation rank               # 谁是奠基作、谁是综述
nanobot citation fronts             # 共被引：一起被读的文献
nanobot citation structure          # 有学派 / 在形成 / 还是混沌
nanobot citation refresh            # 按月跑一次，别更勤
```

## 设计约束（不是建议，是硬限制）

- 每轮挂载：证据 **≤ 8 行**、规则 **≤ 10 席**（单行 ≤ 200 字符）、技能索引每个 **≤ 120 字符**
- 账本**只追加**：SQLite 触发器让 `UPDATE`/`DELETE` 直接报错
- 证据必须是**原文 + 定位**；没有引文就不能标
- `verified` 非人不可写；AI 攒出的读数 **90 天进复核队列**
- 分支不合并；策略保留原始胜负记录，不覆盖

## 验证

```bash
pytest tests/evidence tests/branch tests/strategy tests/citation -q
pytest tests/rules tests/agent/test_skill_search.py tests/cli/test_lab_commands.py -q
ruff check nanobot tests
```

全量基线在 Windows 上天然有约 400 个环境相关失败（沙箱、路径、权限），**不要拿它当判据**；到 Linux 后先跑一次 `pytest -q -n auto` 重建基线。

## 与上游的关系

不同步上游 `main`：本版删除了上游仍在演进的大量文件，`merge` 会产生几千个冲突。需要上游某个修复时用 `git cherry-pick <sha>`。

**不要运行 `nanobot update`。** 它查的是 PyPI 上的 `nanobot-ai`，那会把你这份装成上游版本。本版版本号带本地段（`0.4.2+cockpit.2`），就是为了让这件事显形而不会静默发生。源码路径的兜底克隆已指回本 fork（`_SOURCE_URL`），即使回落到源码安装也不会拉上游。要升级，`git pull` 后在源码目录重装：

```bash
git pull && uv pip install -e ".[dev]"
```

同版本内可用；跨版本的 gateway/渠道兼容性不做保证（沿用上游约定）。

## 免责

这是一个个人改造分支，不是 HKUDS 的官方版本，也不接受对其行为的兼容性承诺。原项目的文档、渠道与 provider 支持见 [docs/](docs/)。

MIT License，见 [LICENSE](LICENSE)。
