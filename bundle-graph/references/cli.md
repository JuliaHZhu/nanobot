# 四个 CLI 入口（同一个内核）

```bash
~/bundle-graph/bin/bgq  --project <P> <cmd>    # 查：现状 / 必要边 / 选版 / 简报 / 交付
~/bundle-graph/bin/bgb  --project <P> <cmd>    # B 轨：逐题语义判读
~/bundle-graph/bin/bga  --project <P> <cmd>    # A 轨：实证对照
~/bundle-graph/bin/bgk  --project <P> <cmd>    # 内核维护：建库 / 加版本 / 迁移 / 重建视图
```

四个入口共用 `bg/workbench.py` 一份实现，差别只有 `COMMAND_GROUPS` 这张白名单（在 `bg/workbench.py` 顶部）。白名单外的命令会被拒，并提示该去哪个入口。

| 入口 | 命令 |
|---|---|
| `bgq` | count / gate / plan / overview / arrows / versions / select / brief / pack |
| `bgb` | plan / sample / walk / judge / seed / b-report / export / matrix |
| `bga` | a-sheet / add-edge / ingest-study / pack |
| `bgk` | add-version / migrate / build |

独立脚本（不挂在四个入口里，各自跑）：

| 脚本 | 用途 |
|---|---|
| `bg/a_run.py` | A 轨滚动执行：start / tick / next / done / status / finish / reset |
| `bg/init_lib.py` | 一次性建库：从 spec + registry 建 nodes / items / edges |
| `bg/scan.py` | 库外检索（Crossref / OpenAlex），产出候选；邮箱走环境变量 `BG_MAILTO`，不设就不带 |
| `bg/report.py` / `bg/b_report.py` | 构念层简报 / B 轨分析报告 |
| `bg/export.py` / `bg/matrix_tables.py` / `bg/pack.py` | Excel 导出 / 题×题矩阵 / 交付包 |

分层不变：源 → 库 → 视图。写库唯一通道是 `bg/lib/store.py`；视图（`bundle-wiki/`、`judge/*.csv`、`evidence/a_sheets/*`）是渲染物，删了 `build` 就回来。
