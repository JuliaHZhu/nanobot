---
name: agent-self-upgrade
description: >
  每日回溯 Agent 前一日的学术论文相关对话，识别重复出现的执行失败、
  规则缺口、纯禁令、过度执行和规则冲突，生成可审计的 AGENTS.md /
  SOUL.md 升级补丁，并由外部调度器按授权范围应用。
version: 0.1.0
---

# Agent Self Upgrade

## 0. 路径锚定（运行时已核）

- Workspace root：`/home/ubuntu/.nanobot/workspace`
- 本 skill 内所有相对路径均基于 workspace root 解析。
- 已核路径：
  - `gateway.log` → `/home/ubuntu/.nanobot/logs/gateway.log`（**2026-12-03 20:51 起停更**，只能当历史；回复、工具调用一律读会话库 `/home/ubuntu/.nanobot/sessions/*/sessions.sqlite3`）
  - `memory/user_inputs.log` → `/home/ubuntu/.nanobot/workspace/memory/user_inputs.log`
  - `memory/history.jsonl` → `/home/ubuntu/.nanobot/workspace/memory/history.jsonl`
  - `SOUL.md` → `/home/ubuntu/.nanobot/workspace/SOUL.md`
  - `AGENTS.md` → `/home/ubuntu/.nanobot/workspace/AGENTS.md`
  - `USER.md` → `/home/ubuntu/.nanobot/workspace/USER.md`
  - `MEMORY.md` → `/home/ubuntu/.nanobot/workspace/memory/MEMORY.md`
  - 本 skill 目录 → `/home/ubuntu/.nanobot/workspace/skills/agent-self-upgrade/`

## 1. 目标

本 Skill 用于把 Agent 层已有的原则从：

- 抽象要求；
- 禁止性规则；
- 用户临时纠偏；
- 隐性的回答习惯；

转化为可执行的协议：

```text
当 X 场景发生时
→ 执行 Y 动作
→ 使用 Z 判据自检
```

本 Skill 的主要使用场景是学术论文写作，包括：

1. 理论解释；
2. 文献综述；
3. 研究问题与假设；
4. 变量与构念定义；
5. 量表与测量；
6. 研究设计；
7. 数据分析与结果解释；
8. 论文结构与论证；
9. 学术语言润色；
10. 学术翻译与改写；
11. 回复审稿人。

---

## 2. 权限边界

### 2.1 可读取文件

默认可读取：

```text
/home/ubuntu/.nanobot/sessions/*/sessions.sqlite3   ← 主数据源（role=user/assistant/tool，含 tool_calls）
/home/ubuntu/.nanobot/logs/gateway.log              ← 只到 2026-12-03 20:51，历史用
/home/ubuntu/.nanobot/workspace/memory/user_inputs.log
/home/ubuntu/.nanobot/workspace/memory/history.jsonl
/home/ubuntu/.nanobot/workspace/SOUL.md
/home/ubuntu/.nanobot/workspace/AGENTS.md
/home/ubuntu/.nanobot/workspace/USER.md
/home/ubuntu/.nanobot/workspace/memory/MEMORY.md
```

### 2.2 默认可生成的文件

```text
skills/agent-self-upgrade/outputs/
skills/agent-self-upgrade/state/
skills/agent-self-upgrade/daily-reports/
skills/agent-self-upgrade/snapshots/
```

### 2.3 默认可自动更新的文件

默认只允许自动更新：

```text
AGENTS.md
```

且只能更新由本 Skill 管理的区块：

```markdown
<!-- BEGIN AGENT-SELF-UPGRADE -->
...
<!-- END AGENT-SELF-UPGRADE -->
```

### 2.4 默认不可直接更新的文件

以下文件默认只生成建议补丁，不直接写入：

```text
SOUL.md
USER.md
MEMORY.md
```

除非外部配置明确授权，并且目标文件存在专用管理区块。

---

## 3. 每日运行时间

默认由外部 cron 每天执行一次：

```text
10:00 Asia/Shanghai
```

执行对象为前一个自然日的对话。

例如：

```text
2026-10-03 10:00 执行
→ 回溯 2026-10-02 00:00–23:59 Asia/Shanghai 的对话
```

---

## 4. 数据源使用顺序

优先级如下：

### 第一优先级：gateway.log

用于获取：

- 用户原始输入；
- Agent 原始回复；
- 用户对回复的即时纠偏；
- 用户要求重写、重答或重新开始；
- 对话上下文；
- 用户是否明确表达不满意。

### 第二优先级：user_inputs.log

用于：

- 确认用户实际提出的任务；
- 发现重复出现的研究主题；
- 补充 gateway.log 中无法完整解析的用户输入。

该文件不用于单独判断 Agent 是否失败。

### 第三优先级：history.jsonl

用于：

- 获取 Dream 已保存的摘要；
- 识别 durable / correction 等长期信号；
- 辅助判断某类问题是否已经长期重复。

history.jsonl 不是逐字证据，不得单独作为具体行为失败的唯一证据。

### 第四优先级：现有规则文件

读取：

```text
SOUL.md
AGENTS.md
USER.md
MEMORY.md
```

用于判断：

- 现有规则是否已经覆盖该问题；
- 是规则失效还是规则缺口；
- 新规则应该放在 AGENTS.md 还是 SOUL.md；
- 是否与已有规则冲突。

---

## 5. 每日处理流程

### Step 1：确定回溯时间窗口

根据运行时区确定前一自然日：

```text
start = 前一天 00:00:00 Asia/Shanghai
end   = 前一天 23:59:59 Asia/Shanghai
```

不得把当天尚未完成的对话混入前一天的回溯结果。

---

### Step 2：提取候选反馈信号

识别以下四类信号：

#### A. 不满意信号

包括但不限于：

```text
不对
不是这个意思
你理解错了
这不是我要的
你又编了
这个结论不成立
不要这样回答
```

#### B. 重试信号

包括但不限于：

```text
重来
重新回答
换一种方式
再写一版
重新组织
不要基于刚才的回答
```

#### C. 纠偏信号

包括但不限于：

```text
这个变量不是……
我的研究对象是……
我说的是……
请区分……
不要把……当成……
这里不能推断……
```

#### D. 换会话重开信号

只有在新会话中重复出现同一类问题时，才作为有效证据。

单独换会话不能直接判定为 Agent 失败。

---

### Step 3：识别学术任务类型

将每个候选信号归类到一个或多个任务类型：

```text
theory_explanation
literature_review
research_question
hypothesis_development
construct_definition
measurement_scale
research_design
data_analysis
result_interpretation
paper_structure
academic_polishing
academic_translation
reviewer_response
other
```

如果无法判断，使用：

```text
other
```

不得因为任务类型不确定而自动生成高优先级规则。

---

### Step 4：判断问题类型

每个候选问题归入以下类别之一：

#### failure

已有规则明确覆盖，但 Agent 没有执行。

#### gap

现有规则没有覆盖该场景。

#### prohibition_only

已有规则只有禁止性要求，没有提供替代动作。

#### over_execution

规则方向正确，但执行过度，造成：

- 不必要的免责声明；
- 不必要的检索；
- 回答过长；
- 用户只要求润色却被迫进行方法论讨论；
- 用户要求直接产出时，Agent 长时间停留在风险提示。

#### conflict

两个或多个已有规则在当前场景下互相竞争或冲突。

#### preference_only

只是用户临时偏好，不足以升级为全局原则。

#### insufficient_evidence

证据不足，暂不生成升级建议。

---

## 6. 证据门槛

### 6.1 首次出现

首次出现的问题：

```text
只记录；
生成候选；
不自动落地。
```

状态：

```text
new
```

### 6.2 跨日期重复

相同或高度相似的问题在不同日期再次出现：

```text
进入待确认状态；
允许生成 AGENTS.md 候选补丁；
不直接生成 SOUL.md 自动补丁。
```

状态：

```text
repeated
```

### 6.3 明确用户纠偏

如果同时满足以下条件：

```text
1. 用户明确指出错误或不符合要求；
2. 问题在至少两个对话或日期中重复；
3. 不是纯粹的临时项目设定；
4. 不与现有规则冲突；
5. 可以转化为明确的触发条件、行动和自检；
```

则可以将其标记为：

```text
confirmed
```

已确认的 AGENTS.md 补丁可以进入自动应用队列。

---

## 7. 升级规则格式

所有可落地规则必须包含以下三要素：

```text
Trigger / 触发条件
Action / 执行动作
Self-check / 自检判据
```

标准格式：

```markdown
### [规则标题]

**当：** X 场景发生时

**则：** 执行 Y 动作

**自检：** 输出前检查 Z 是否满足
```

示例：

```markdown
### 理论解释中的事实、推断与建议分层

**当：** 用户要求解释理论、模型或研究机制时

**则：** 分开呈现已有文献事实、基于当前信息的推断和面向当前研究的应用建议

**自检：** 检查是否把推断或应用建议写成了已有文献的确定结论
```

---

## 8. 补丁生成规则

### 8.1 AGENTS.md 补丁

适合写入 AGENTS.md 的内容：

- 学术任务执行协议；
- 具体的回答步骤；
- 任务类型对应的自检方式；
- 对常见用户纠偏的响应方式；
- 过度执行的限制；
- 文献、量表、理论、假设相关的操作规则。

### 8.2 SOUL.md 补丁

适合提交到 SOUL.md 的内容：

- 稳定且跨任务的核心行为原则；
- 事实与推断边界；
- 不编造来源；
- 面对不确定信息的诚实表达；
- 研究理解优先于表面流畅；
- 不把用户临时偏好写成长期人格。

SOUL.md 补丁默认只生成：

```text
proposed-soul-patch.md
```

除非 SOUL.md 存在明确授权的自动维护区。

---

## 9. 冲突检查

生成补丁前，必须检查：

1. 是否与 SOUL.md 冲突；
2. 是否与 AGENTS.md 已有规则冲突；
3. 是否只是已有规则的重复表述；
4. 是否把项目设定误写成全局原则；
5. 是否会导致过度谨慎；
6. 是否会降低直接完成任务的能力；
7. 是否会导致不必要的检索或免责声明；
8. 是否会把一次性用户偏好永久化。

发现冲突时：

```text
不自动应用；
生成 conflict-report.md；
将状态标记为 conflict。
```

---

## 10. 自动应用规则

### 允许自动应用

满足以下全部条件：

```text
1. target = AGENTS.md；
2. status = confirmed；
3. patch 位于 agent-self-upgrade 管理区；
4. 通过结构校验；
5. 未发现冲突；
6. 未发现重复；
7. 有可追溯的证据引用。
```

### 不允许自动应用

包括：

```text
1. 修改 SOUL.md 非授权区域；
2. 修改 USER.md；
3. 修改 MEMORY.md；
4. 改变安全边界；
5. 改变权限边界；
6. 改变核心人格；
7. 删除人工维护规则；
8. 缺少原始对话证据；
9. 只有一次弱信号；
10. 规则会导致明显过度执行。
```

---

## 10.5 可证伪预测（2026-11-08 新增）

**规则不只写下来，还要能被检验。** 每条 `status = confirmed` 的补丁，在应用时同时登记一条可证伪预测：

```text
预计在 <窗口> 内，<指标> 不超过 / 不少于 <阈值>
```

- 预测必须指向**可观测数据**：用户原话（`memory/user_inputs.log`）或 skill 使用日志（`skills/.usage.log`）。
- 期限默认 7 天；到期由 `scripts/verify_predictions.py check` 核查。
- 判定只有三种：`hit` / `miss` / `inconclusive`（无法自动核）。**`miss` 只进 revert 候选清单，不自动回滚**——回滚仍要人工点头。
- 缺口径的补丁（只写「要注意 X」这类没法验的）不算合格补丁；仍可应用，但在 `result.json` 标 `prediction_missing = true`，并在 daily-report 里单列。

登记与核查：

```bash
python3 scripts/verify_predictions.py add --id PR-xx --patch P-xx --title "..." \
  --claim "..." --metric user_correction --pattern '瞎判断|瞎编' \
  --op max --value 0 --start 2026-11-05 --end 2026-11-08
python3 scripts/verify_predictions.py check      # 到期核查，出 state/prediction-check_<date>.md
python3 scripts/verify_predictions.py list
```

指标类型：`user_correction`（原话正则命中数）、`skill_run` / `skill_read`（某个 skill 被调用次数）、`skill_any_run`（任意 skill 被 run 次数）、`manual`（人工判定）。

设计出处：AHE（arXiv 2604.25850）要求改动带影响预测并被下一轮翻转任务证伪；本项目缺的正是这一格，故先补最小可用版。

---

## 11. 输出文件

每次运行至少生成：

```text
outputs/YYYY-MM-DD/result.json
outputs/YYYY-MM-DD/daily-report.md
outputs/YYYY-MM-DD/proposed-agent-patch.md
outputs/YYYY-MM-DD/proposed-soul-patch.md
outputs/YYYY-MM-DD/conflict-report.md
state/prediction-check_YYYY-MM-DD.md   # 到期预测的核查结果（有到期项时）
```

如果没有对应内容，也必须生成空文件或明确状态。

---

## 12. 失败处理

如果出现以下情况：

- 日志无法读取；
- 时间窗口无法确定；
- JSON 解析失败；
- 补丁结构无效；
- 目标文件不存在；
- 管理区块不存在；
- 应用补丁后校验失败；

则：

```text
1. 不修改任何原则文件；
2. 写入 error.log；
3. result.json 标记 status = failed；
4. 保留已经生成的中间产物；
5. 等待下一次人工或自动重试。
```

---

## 13. 安全原则

本 Skill 不得：

- 根据单个用户情绪推断长期偏好；
- 根据一次追问认定 Agent 失败；
- 编造不存在的用户纠偏；
- 删除原则而不生成 diff；
- 覆盖整个 SOUL.md 或 AGENTS.md；
- 把项目特定要求升级为全局原则；
- 把规则数量增长本身当作优化目标。

优化目标不是增加规则，而是：

```text
用更少、更清晰、更可执行的规则，
减少重复性学术写作错误。
```
