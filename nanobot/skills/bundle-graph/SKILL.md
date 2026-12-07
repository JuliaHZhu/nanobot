---
name: bundle-graph
description: 量表配对判读台账。把一个理论模型里的构念两两摊开，逐题判「这两套题是不是在问同一件事」，判断落成可重建的库与视图。装完自带空白示例可试跑。当用户说「这些量表会不会重复」「逐题核对」「这两捆题咬合吗」「库里现在有什么」「加一个版本」「重建视图」时激活。
---

# bundle-graph · 量表配对判读

一个构念 = 一捆题。构念级只能说「相关」，题级才能说「是不是同一件事」。这个 skill 把这件事做成台账：库（jsonl/csv）是唯一事实，视图（markdown）随时可删可重建。

包里自带一份**全假数据**的空白示例（变量 A 3 题 × 变量 B 4 题，DOI 写 `10.0000/...`），装完直接跑，不用先有自己的库。

## 零、先试三分钟

```bash
BG=""; for d in "${BG_ROOT:-}" "$(python3 -c 'import nanobot,pathlib;print(pathlib.Path(nanobot.__file__).resolve().parent.parent/"bundle-graph")' 2>/dev/null)" "$HOME/bundle-graph" "$HOME/nanobot/bundle-graph"; do [ -f "$d/bg/workbench.py" ] && BG="$d" && break; done
echo "$BG"                                  # 找到内核，没找到就把 BG_ROOT 指过去
bash "$BG/examples/build_demo.sh"           # 造一份假库到 bundle-graph/examples/demo-lib/
```

想保留自己的尝试就换个目录：`OUT=/tmp/my-demo bash "$BG/examples/build_demo.sh"`。

跑完可以翻两处：判读台账 `demo-lib/measurement/bundle-graph/judgments.csv`、视图首页 `demo-lib/projects/demo/measurement/bundle-wiki/home.md`。

> 源码装在别处（wheel 安装）时上面那行探不到内核，直接 `export BG_ROOT=/path/to/bundle-graph`。

## 一、东西在哪

| 是什么 | 位置 |
|---|---|
| 内核 | `$BG/`：`bg/` 代码、`references/` 口径、`bin/` 四个入口 |
| 库（全项目共用，只增不减） | `$BEE_KNOWLEDGE/measurement/bundle-graph/`：`nodes.jsonl` / `items.jsonl` / `edges.jsonl` / `judgments.csv` |
| 项目身份（手写的四个） | `projects/<P>/measurement/bundle-graph/`：`model.json` / `spec.json` / `scope.json` / `LIBROOT` |
| 视图（可删可重生） | 同目录 `bundle-wiki/` |

依赖方向单向：源 → 库 → 视图。视图不回流。

## 二、四个入口

| 入口 | 管什么 | 常用命令 |
|---|---|---|
| `bin/bgq` | 查，不改库 | `overview` / `arrows` / `count` / `gate` / `plan` / `versions` / `select --construct A` / `brief` / `pack` |
| `bin/bgb` | B 轨，题×题语义判读 | `plan` / `walk --pair A::B` / `judge --pair A::B` / `b-report` / `export` / `matrix` |
| `bin/bga` | A 轨，边上的实证对照 | `a-sheet` / `add-edge --a <vid> --b <vid> --tier 1 --study <key> --r 0.42` / `ingest-study` |
| `bin/bgk` | 建与修 | `add-version --version-id <id> --construct <code>` / `build` / `migrate --from <库目录>` |

`--project <P>` 缺省 `demo`；口径细节在 `$BG/references/`（判读规则、关系词表、A 轨十五列、数据格式）。

## 三、硬规矩

1. **写库只经 `bg/lib/store.py`**。脚本、手改都不许直接写 `nodes.jsonl` / `edges.jsonl` / `judgments.csv`。
2. **库只增不减**：停用改 `status`（`in_use` / `alternate` / `retired`），没有删边入口。
3. **一条边 = 一个版本对**，方向不敏感；键一律 `::`，只有 CSV 文件名用 `__`。
4. **B 轨一条一条来**：每轮只取队列第一条，逐格判完再 `done`；不抽样、不批量套同一个 verdict。
5. **报数先跑命令**：边数 / 格数 / 行数一律跑出来，不手算、不凭记忆。
6. **能手写的只有四个身份文件**：`model.json` / `spec.json` / `scope.json` / `LIBROOT`。

## 四、边界

- 这个包里**没有任何真实研究数据**：示例的构念、题面、DOI、系数全是编的。
- 真数据自己放：量表题项进 `$BEE_KNOWLEDGE/sources/scales/registry/`，实证条目进 `$BEE_KNOWLEDGE/sources/registry/`，构念码与必要箭头进 `$BG/bg/lib/profile.json`（该文件在 `.gitignore` 里，模板见 `profile.example.json`）。
- 不是文献库、不抓 PDF。它只吃你已经放进去的量表与题面。
