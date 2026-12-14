# Agent 层自我升级 Skill — PRD

## 背景

Agent 层原则（SOUL / AGENTS / USER 里的规则）现在的问题是「写了但不一定执行」：禁令多、正向替代少、没有触发条件、没有自检判据。目标是把原则从「知道」变「执行」，并让这件事自动化——不靠人工改，而是建一个 skill 每天自动复盘、自动升级。

## 现有信息（已核）

### 1. Agent 层原则的载体

- **SOUL.md**：Core Principles + Execution Rules。文件头标 `Managed by Dream. Do NOT edit`。
- **AGENTS.md**：workspace guidance + 多条铁律（零自编量表、量表维度、研究理解优先、理论模型创新、编码铁律、事实优先等）。workspace 文件，未见 Dream 管理标记。
- **USER.md**：用户画像 + 大量量表/研究偏好。标 `Managed by Dream. Do NOT edit`。
- **MEMORY.md**：长期记忆。标 `Managed by Dream. Do NOT edit`。

### 2. 回溯数据源（来自 daily-instruction-retrospector，已核）

- `/home/ubuntu/.nanobot/logs/gateway.log` — 逐字对话日志，含用户输入 + 助手回复。
- `memory/user_inputs.log` — 每天 9 点由 cron `user-inputs-archive` 增量归档，只含用户输入。
- `memory/history.jsonl` — Dream 写的摘要，content 带 `[durable]/[ephemeral]/[correction]/[skip]` 标记，非逐字。

### 3. 可复用资产

- **daily-instruction-retrospector**：现成的「回溯昨天 → 提取不满意/重试/纠偏信号」采集器，四类信号 + 数据源使用顺序已定义，直接复用。
- **darwin-skill**：自主优化循环（评估→改进→paired 验证→人审→git 棘轮），方法论借鉴；但对象是 SKILL.md、9 维 rubric 不适用于原则。
- **cron**（内置）：调度。现有 job 见下。

### 4. 现有调度（cron list 已核）

- `heartbeat`：每 30m，系统保护，读 HEARTBEAT.md。
- `dream`：每 2h，系统保护。
- `user-inputs-archive`：每天 09:00 Asia/Shanghai。
- `thesis-bss-oi-morning-reminder`：每天 01:00 UTC。
- `sync-manager-skills-daily`：每天 08:00 UTC。
- `mattpocock-skills-update`：每周日 02:00 UTC。

## 目标：skill 做什么

四步每日循环：

1. **采集** — 读昨天对话，提取「不满意 / 重试 / 纠偏 / 换会话重开」证据。
2. **诊断** — 对照现有原则，找：失效（违反了没拦住）/ 缺口（新错无规则覆盖）/ 纯禁令（缺正向替代）。
3. **升级** — 生成协议化补丁：`当 X 场景 → 做 Y → 用 Z 自检`。
4. **落地** — 落点见「待决点」。

验证方式：**结构校验**（协议化三要素齐全、不重复、不冲突），不做 darwin 式 test-prompt 实测——原则不是功能，无法用测试提示词验效果。

## 硬约束

- SOUL / USER / MEMORY 标 `Managed by Dream. Do NOT edit`，自动改写会跟 Dream 冲突。
- AGENTS.md 无此标记，workspace 可写。
- 原则 ≠ 功能：不能用 test-prompt 验证效果。

## 决策记录（2026-10-03 已拍板）

1. **档位**：B —— AGENTS.md 管理区自动应用 + SOUL/USER/MEMORY 只出建议不直接改。
2. **调度时间**：每天 10:00 Asia/Shanghai（在 9 点 `user-inputs-archive` 归档之后）。
3. **命名**：`agent-self-upgrade`。

### 落地状态

- `SKILL.md` + `schemas/result.schema.json` + 目录结构（outputs/state/daily-reports/snapshots/logs）：已落地。
- `AGENTS.md` 管理区（`<!-- BEGIN/END AGENT-SELF-UPGRADE -->`）：已加，初始为空。
- cron `agent-self-upgrade-daily`（`0 10 * * *` Asia/Shanghai，id `1d940b44`）：已建，首次正式运行 2026-10-04 10:00。
- 2026-10-03 dry-run：流程跑通，采集 5 信号 / 3 类失败模式，`applied_count=0`。

### 待观察

- 失败模式里前两类（未核事实、急于收口）对应 AGENTS.md 已有铁律，属 failure（写了没执行）而非 gap；正式运行后按跨日期重复验证是否协议化（`当 X → 做 Y → 自检 Z`）。
