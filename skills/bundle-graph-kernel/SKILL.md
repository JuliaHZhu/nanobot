---
name: bundle-graph-kernel
description: bundle-graph 的内核维护入口：接入新项目时建库、往库里加版本节点、从别的库迁移判读、从库重建全部视图。当用户说「接入新项目」「加一个版本」「把这一版补进库」「重建视图」「迁移判读」时激活。
---

# bundle-graph-kernel · 建与修

前三个 skill 只动**内容**（查表、补实证、写判读）；这一个动**结构**：库怎么建、版本怎么进、视图怎么重生。结构一错，前三个都会跟着错，所以这里宁可慢。

## 东西在哪

| 是什么 | 位置 |
|---|---|
| 内核代码 | `~/bundle-graph/bg/`（唯一写库通道 `lib/store.py`） |
| 库（唯一，全项目共用） | `$BEE_KNOWLEDGE/measurement/bundle-graph/`：`nodes.jsonl` / `items.jsonl` / `edges.jsonl` / `judgments.csv` |
| 项目身份（手写的四个） | `projects/<P>/measurement/bundle-graph/`：`model.json` / `spec.json` / `scope.json` / `LIBROOT` |
| 视图（可删可重生） | 同目录 `bundle-wiki/` |

## 命令

```bash
# 接入新项目（一次性）：先手写 model.json / spec.json / scope.json / LIBROOT，再建库
python3 ~/bundle-graph/bg/init_lib.py init \
    --dir $BEE_KNOWLEDGE/measurement/bundle-graph \
    --spec $BEE_KNOWLEDGE/projects/<P>/measurement/bundle-graph/spec.json

~/bundle-graph/bin/bgk --project <P> add-version --version-id <registry 的 scale_version_id> \
    --construct <构念码> [--status alternate|retired]     # 从注册表拉题项、建节点、补骨架边
~/bundle-graph/bin/bgk --project <P> build                # 从库重建全部视图（唯一视图写入口）
~/bundle-graph/bin/bgk --project <P> build --check        # 只核对视图与库是否漂移
~/bundle-graph/bin/bgk --project <P> migrate --from <另一个库目录>   # 版本 id + 题 id 一致才搬判读
```

`init` 是**破坏性**的：库已存在时必须显式 `--force`，没有 `--force` 就拒绝。

## 硬规矩

1. **写库只有一条通道**：`bg/lib/store.py`。任何脚本、任何手改都不许直接写 `nodes.jsonl` / `edges.jsonl` / `judgments.csv`。
2. **能手写的只有四个身份文件**：`model.json`、`spec.json`、`scope.json`、`LIBROOT`。库文件一律由代码写。
3. **库只增不减，没有删边入口**：停用改 `status`（in_use / alternate / retired）；直删全局行会把别的项目在用的边一起删掉。
4. **视图不回流**：`bundle-wiki/`、`judge/*.csv`、`evidence/a_sheets/*` 都是渲染物，改了下次 `build` 就没了。要改内容就改库再重建。
5. **加版本先确认题项在册**：`--version-id` 必须能在 `$BEE_KNOWLEDGE/sources/scales/registry/` 里查到题面，否则建出空节点；题量不一致的实证不要往节点上记。

## 常见坑

| 表现 | 真因 / 处理 |
|---|---|
| `build` 后数字还是旧的 | 只重建了视图没重算库；先看 `bgq arrows` 的版本对给不给得出来 |
| 节点建了但 `plan` 里没有它 | 没写进 `scope.json`；scope 只圈工作集，库本身是全项目的 |
| `walk` 空转、题面缺失 | 版本在注册表有题项却没入图 → `bgq versions --missing` 看缺哪些 |
| 视图回写了库 | 改了 `bundle-wiki` 里的 md 当成数据；改库再 `build` |

## 自检

- 这次所有写操作都过 `store` 了吗？
- 新版本进 `scope.json` 了吗？
- `build` 之后 `bgq overview` 的数字与预期对得上吗？
- `bgq gate` 的 P0 是否为 0（为 0 才让 B 轨开判）？
