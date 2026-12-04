# bundle-graph

把一个理论模型里的「构念 × 构念」组合逐格摊开，一格一格判「这两组题面是不是在问同一件事」，并把判断落成可重建的库 + 视图。

用于量表配对：一个模型里有十几个构念、每对都要回答「这两套题重复吗」，人工判不完也记不住，这个工具把这件事变成台账。

## 它是什么 / 不是什么

- 是：**判读台账 + 视图生成器**。库（jsonl/csv）是唯一事实，视图（markdown）随时可删可重建。
- 不是：文献库、PDF 管理、检索工具。它不抓论文，只吃你已经放进来的量表与题面。

## 三层结构

```
bundle-graph/          内核：一份实现，四个入口
├── bg/                实现（workbench.py 是唯一调度，lib/store.py 是唯一写库通道）
├── bin/bgq            查：count gate plan overview arrows versions select brief pack
├── bin/bgb            B 轨：逐题判读 plan sample walk judge seed b-report export matrix
├── bin/bga            A 轨：边级证据 a-sheet add-edge ingest-study pack
├── bin/bgk            建库：add-version migrate build
├── references/        口径文档（数据格式 / 判读规则 / 关系词表 / A 轨规则 / CLI）
└── examples/          纯假数据的可跑示例
```

四个入口共用一份 `bg/workbench.py`，差别只有顶部的命令白名单：`bgq` 里没有 `judge`，`bgb` 里没有 `add-edge`，越权直接拒。

## 快速开始（全假数据，不碰任何真实库）

```bash
bash examples/build_demo.sh          # 造一套假库存到 examples/demo-lib/
export BEE_KNOWLEDGE=$PWD/examples/demo-lib
bin/bgq --project demo count         # 3 题 × 4 题 = 12 格
bin/bgq --project demo gate          # P0 缺项必须为 0
bin/bgb --project demo plan --write  # 开台账
bin/bgb --project demo walk --a A-fake-3 --b B-fake-4   # 出逐格工作表
#   填好工作表里的 verdict 列
bin/bgb --project demo judge --file <工作表路径>
bin/bgk --project demo build         # 重建视图
```

跑完去 `examples/demo-lib/projects/demo/measurement/bundle-wiki/` 看卡片、边表、brief。

## 库与视图

| | 路径 | 能不能手改 | 丢了怎么办 |
|---|---|---|---|
| 库 | `<KB>/projects/<P>/measurement/bundle-graph/` | 只有 `lib/store.py` 写 | 没了就没了，别丢 |
| 视图 | `…/bundle-wiki/` | 可改，重跑会被覆盖 | `bgk --project <P> build` 重建 |

`KB` 由环境变量 `BEE_KNOWLEDGE` 指定，默认 `~/bg-library`。

## 领域配置：换词不改代码

构念码表、必要箭头、已知系数这些都放在 JSON 里，代码只认 key：

```
bg/lib/profile.example.json   示例（假构念 A/B/C，入库）
bg/lib/profile.json           你自己的（.gitignore，不入库）
$BG_PROFILE                   指向任意一份
```

查找顺序：`$BG_PROFILE` → `bg/lib/profile.json` → `profile.example.json`。

## 判读的三档

| tier | 含义 | 可否直接引用 |
|---|---|---|
| 1 | 该对版本上的实测（有人在这一对上做过题项级检验） | 可 |
| 2 | 间接（换了样本/换了层/换了版本） | 要降级表述 |
| 3a/3b/3c | 空壳 / 待逐格 / 已逐格判完但无外部实测 | 只能当自己的判断 |

## 测试

```bash
bash tests/demo_ab.sh      # 假数据全链路，跑完即删
bash tests/run.sh          # 真库回归（需要 BEE_KNOWLEDGE 指向一套真库，PROJECTS= 指定项目）
```

## 许可

未声明。作者保留权利；如需使用请联系作者。
