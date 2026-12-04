# 示例：全是假数据

这里每一样东西都是编的：论文不存在，DOI 是 `10.0000/...`，题面是「变量A 第 1 句假题面」，系数是 0.55 这种随手写的数。目的是让第一次看到 `bundle-graph` 的人能在两分钟内跑通全流程，不用先有自己的库。

## 跑

```bash
bash examples/build_demo.sh
```

它做四件事：

1. 造两篇假论文的登记（`examples/fake-papers/*.json`：`fake2026` 3 题、`fake2027` 4 题）
2. 建库：`init` → 2 个节点、7 个题项、3 条骨架边
3. 判读：开台账 → 出 12 格工作表 → 假填三种 verdict → 入库
4. 挂一条 tier1 假证据 → 重建视图 → 出 brief

跑完留在 `examples/demo-lib/`，可以自己翻：

```
examples/demo-lib/
├── sources/                     假登记的源
├── measurement/bundle-graph/    共用库：nodes items edges judgments
└── projects/demo/
    ├── measurement/bundle-graph/    项目库：model spec scope
    └── measurement/bundle-wiki/     视图：home.md cards edges brief.md matrices/
```

## 想改成自己的

1. `cp bg/lib/profile.example.json bg/lib/profile.json`，把 A/B/C 换成你的构念码、量表版本 id、必要箭头。
2. 把你的量表题面按 `references/data-format.md` 写进 `sources/scales/registry/`。
3. `bin/bgk --project <你的项目> ...` 建库。

## 看什么最能理解这套东西

| 想看 | 打开 |
|---|---|
| 判读台账长什么样 | `demo-lib/measurement/bundle-graph/judgments.csv` |
| 一格判断怎么变成卡片 | `demo-lib/projects/demo/measurement/bundle-wiki/edges/*.md` |
| 口径 | `references/judging-rules.md` |
| 为什么某条边不算数 | `references/a-track-rules.md` |
