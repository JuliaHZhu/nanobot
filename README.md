# nanobot · 科研驾驶舱

[English](README.en.md) | 中文

从 [HKUDS/nanobot](https://github.com/HKUDS/nanobot)（MIT，起点 `93f878f`）改出来的个人分支。它只做一件事：把组织行为学的构念、量表、文献和证据放在一套能查、能追、能盖章的流程里。通用助手、演示项目、多场景工具箱都不是它的目标。

## 它解决什么

通用 agent 框架有三处默认设计，搬进科研都变成麻烦。

记忆交给模型总结以后原地改写，摘要会盖掉原文，改错的结论也没法追溯。这里换成只追加的账本：原文逐条留着，结论每次重算。

置信只有“记住”和“没记住”两档。科研的常态是证据在攒、尚未定论。这里分四档，`speculative → suggestive → provisional → verified`。

找原文、判重、排序本来是确定性的活，丢给模型只是浪费判断力。这里能本地算的本地算，模型只拿到过滤后的几行。

三条规矩撑着整套东西：真相只追加，视图可重算，`verified` 只有人能盖。

## 装上跑起来

Ubuntu：

```bash
git clone https://github.com/JuliaHZhu/nanobot.git
cd nanobot
uv venv && uv pip install -e ".[dev]"

nanobot onboard                 # 最小配置：DeepSeek + 飞书，不跑向导
nanobot config set providers.deepseek.apiKey sk-...
nanobot config set channels.feishu.appId cli_...
nanobot config set channels.feishu.appSecret ...
nanobot agent                   # 终端里对话
nanobot gateway                 # 后台常驻：飞书 + cron
```

改配置不用手翻 JSON：

```bash
nanobot config show             # 看当前文件（--effective 看合并后的完整配置）
nanobot config get agents.defaults.model
nanobot config set agents.defaults.model deepseek/deepseek-v4-pro
nanobot config unset channels.feishu.appSecret
nanobot config edit             # 用 $EDITOR 打开，保存后自动校验
```

写错键名或类型会当场报错，不会等到启动才失效。

### 把玩环境和主实例分开

这个 checkout 只用来试东西，跑起来用自带的 home，不碰 `~/.nanobot` 里的正式实例：

```bash
scripts/dev-home.sh onboard
scripts/dev-home.sh config set providers.deepseek.apiKey sk-...
scripts/dev-home.sh agent
```

配置、workspace、会话、cron 全在 `.dev-home/`（已 gitignore）；删掉这个目录就回到干净状态，主实例的 `~/.nanobot` 一个字节都不动。

不需要 bun、node 或 Rust 工具链。浏览器前端、桌面外壳和原生 TUI 都已移除，WebSocket 渠道本身还在，只是没有网页界面。

## 里面有什么

| 部件 | 做什么 | 存在哪 |
|---|---|---|
| 证据账本 | 原文引用 + 四档置信 + 待盖章、待复核队列 | `<workspace>/evidence/evidence.sqlite3` |
| 本地检索 | 倒排 + BM25，中文按二元组切，支持字段过滤 | 同上，内存索引 |
| 规则包 | 每日一包，最多挂 10 席，按存活情况晋升 | `<workspace>/rules/packs/YYYY-MM-DD.md` |
| 分支复盘 | 在某条事件上分叉，两个未来并排比读数，永不合并 | `<workspace>/branches/<name>/` |
| 策略战绩 | 追加式胜负记录，按 Wilson 下界排序 | `<workspace>/strategies/strategies.sqlite3` |
| 引文图 | PageRank、HITS、共被引、结构状态 | `<workspace>/citations/citations.sqlite3` |
| 技能检索 | 按任务、名字或章节找 skill，厚的 skill 可以按章读 | `<workspace>/skills/` |
| 技能回显 | 每轮结束显示用了哪个 skill，没用就写 `none` | 终端 |

## 命令

```bash
# 对话
nanobot agent                       # 终端
nanobot gateway                     # 常驻渠道

# 证据
nanobot evidence list                # 所有目标、档位、计数
nanobot evidence show <target>       # 自证报告：档位加逐条原文
nanobot evidence review --stale 90   # 待盖章、待复核
nanobot evidence stamp <target>      # 你盖章之后才是 verified

# 分支、策略、引文
nanobot branch fork <name> --at N
nanobot branch compare <target>
nanobot strategy record <名字> -o win --context "一句话"
nanobot strategy list               # 按证据排序，不看胜率
nanobot strategy avoid              # 沉淀下来的禁区
nanobot citation ingest export.jsonl
nanobot citation rank               # 奠基作与综述
nanobot citation fronts             # 共被引：常被一起读的文献
nanobot citation structure          # 有学派、正在形成，还是混沌
nanobot citation refresh            # 一个月跑一次就够
```

## 硬限制

这些是写死的，不是建议。

- 每轮挂载的证据不超过 8 行，规则不超过 10 席（单行 200 字符内），技能索引每个 120 字符内
- 账本只追加：SQLite 触发器让 `UPDATE` 和 `DELETE` 直接报错
- 证据必须带原文和定位，没有引文就不能标
- `verified` 非人不可写，AI 攒出的读数 90 天后自动进复核队列
- 分支不合并，策略保留原始胜负记录，不覆盖

## 验证

```bash
pytest tests/evidence tests/branch tests/strategy tests/citation -q
pytest tests/rules tests/agent/test_skill_search.py tests/cli/test_lab_commands.py -q
ruff check nanobot tests
```

Windows 上本来就有一批跟沙箱、路径权限相关的环境失败，别拿它当判据。换到 Linux 之后先跑一次 `pytest -q -n auto` 重建基线。

## 怎么更新

源码安装只有两种走法，二选一：

```bash
git pull && uv pip install -e ".[dev]"   # 拉最新，再装回本地
nanobot update --dev                      # 同一个动作，走 CLI 自带的编辑式安装
```

自己打过 wheel 的，改装新 wheel（`uv pip install nanobot_ai-*.whl`），不要让它去 PyPI 找同名包。

这三条路径都不能用裸的 `nanobot update`——那条查 PyPI 的 `nanobot-ai`，会把这份 fork 换成上游版本。

## 和上游的关系

不同步上游 `main`。这份删掉了上游还在演进的大量文件，`merge` 会撞出几千个冲突；需要上游某个修复就 `git cherry-pick <sha>`。

不要运行裸的 `nanobot update`。它查的是 PyPI 上的 `nanobot-ai`，装完你就成了上游版本。版本号带本地段（`0.4.2+cockpit.2`）就是为了让这件事显形，不会静默发生；源码路径的兜底克隆也已指回本 fork。更新命令见上一节。

同版本之间随意；跨版本的 gateway 与渠道兼容性沿用上游约定，不做额外保证。

## 授权

个人改造分支，不是 HKUDS 的官方版本，也不对行为做兼容承诺。原项目的文档、渠道与 provider 支持看 [docs/](docs/)。

MIT License，见 [LICENSE](LICENSE)。
