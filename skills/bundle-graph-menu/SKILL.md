---
name: bundle-graph-menu
description: bundle-graph 的查询入口（不判读、不填表）。查库现状、必要边与格数、构念对有没有被同模型测过、一个构念该选哪一版、出简报与交付包。当用户说「库里现在有什么」「必要边多少」「这几个构念会撞车吗」「该选哪一版」「出个简报」「打个交付包」时激活。
---

# bundle-graph-menu · 查

一个构念 = 一捆题。构念级只能说「相关」，题级才能说「是不是同一件事」。本 skill 只做**读**：报现状、报数、选版、出简报与包。判读走 `bundle-graph-b-track`，证据走 `bundle-graph-a-track`。

## 东西在哪

| 是什么 | 位置 |
|---|---|
| 内核（代码 + 数据格式 + 判读口径） | `~/bundle-graph/`（`bg/` 代码、`references/` 口径、`bin/` 四个入口） |
| 库（唯一，全项目共用，只增不减） | `$BEE_KNOWLEDGE/measurement/bundle-graph/`：`nodes.jsonl` / `items.jsonl` / `edges.jsonl` / `judgments.csv` |
| 项目身份 | `projects/<P>/measurement/bundle-graph/`：`model.json` / `spec.json` / `scope.json` / `LIBROOT`，手写 |
| 视图（可删可重生） | 同目录 `bundle-wiki/` |

依赖方向单向：源 → 库 → 视图。视图不回流；改了视图下一次 `build` 就覆盖。

## 本入口的命令

```bash
~/bundle-graph/bin/bgq --project <P> overview      # 所有项目一屏：必要边 / A 轨 / B 轨
~/bundle-graph/bin/bgq --project <P> arrows        # 箭头级对账：每条箭头的版本对 / 格数 / A 轨
~/bundle-graph/bin/bgq --project <P> count         # 算组合数（必要边 = 跨构念版本对）
~/bundle-graph/bin/bgq --project <P> gate          # 三道闸：构念 / 假设 / 展开边（P0 拦判读）
~/bundle-graph/bin/bgq --project <P> plan          # 两轨进度 + 下一步该动哪条边
~/bundle-graph/bin/bgq versions                    # registry 里有、图里没有的版本
~/bundle-graph/bin/bgq --project <P> select --construct BSS   # 选版：撞车格 / 证据 / 挡位
~/bundle-graph/bin/bgq --project <P> brief         # 构念层简报
~/bundle-graph/bin/bgq --project <P> pack          # 交付包 zip（两轨合订）
```

`--project` 缺省 thesis；可给项目名、measurement 目录或 `--vault` 路径。

## 硬规矩

1. **报数先跑命令**：边数 / 格数 / 行数一律跑 `overview` / `arrows` / `count`，不手算、不凭记忆。
2. **库只增不减、永不定稿**：「用哪一版」是一次查询结论，不是库的状态。
3. **不提供删边入口**：停用改 `status`（in_use / alternate / candidate / retired），不直删全局行——别的项目在用。
4. **必要边 = `model.json` 箭头展开的版本对**：同构念多版本不互配、自环不计、方向不敏感、前因只管直接下游、其余算到链路尽头。算法细节在 `~/bundle-graph/references/data-format.md` 与 `bg/workbench.py`。
5. **缺 model.json 就报 missing**，回落库级全组合视图，不拿任何项目当默认。

## 常见坑

| 表现 | 真因 |
|---|---|
| 视图里的数字与库里不一致 | 改了视图没 `build`；视图是渲染物 |
| 必要边 0 条 | `model.json` 缺；`plan` 已是全组合视图 |
| 格数突然变大 | 加了版本，边自动增；跑 `arrows` 看增量 |

## 自检

- 这次的边数 / 格数，是跑出来的还是记得的？
- `retired` 版本有没有被算进去（`count` / `gate` / `plan` 都用 `store.is_active` 过滤）？
- 「没有人测过」是不是写成了「本轮扫描未见」并给了检索式？
