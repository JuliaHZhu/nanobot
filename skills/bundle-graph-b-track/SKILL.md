---
name: bundle-graph-b-track
description: bundle-graph 的 B 轨：逐题读题面，判「两捆题是不是在问同一件事」（same / link / none / conflict）+「假设成立时这格该不该强相关」（pred）。当用户说「items by items 咬合」「逐题核对」「这两套题会不会重复」「判读排到哪了」「出 B 轨报告」时激活。
---

# bundle-graph-b-track · 题级语义判读

**不论 A 轨有没有实证，B 轨一律先跑、逐格全判。** A 轨回答「有没有人测过」，B 轨回答「这两捆题到底在问什么」——后者每一步都要，不因为有文献就跳过。漏判一格就是给后面留一个不知道。

## 口径（唯一依据）

`~/bundle-graph/references/judging-rules.md` 与 `relation-vocabulary.md`。动手前先读，不凭印象判。

三问，逐题只问一次：

1. 主语与谓语是不是同一件事？ → `same`
2. 有没有机制上的先后或配套？ → `link`
3. 答题人会不会读出方向相反的期待？ → `conflict`
4. 都不是 → `none`

| 字段 | 回答什么 | 取值 |
|---|---|---|
| `verdict` | 测量会不会撞车 | `same` / `link` / `none` / `conflict` |
| `pred` | 机制有没有落点（选填） | `+2` / `+1` / `0` / `-1` / `-2` |

两值互不推导：`none` + `+2` 最常见——不同一件事，但机制落在这两题上。

## 命令

```bash
~/bundle-graph/bin/bgb --project <P> plan               # 今天该动哪条边
~/bundle-graph/bin/bgb --project <P> sample --pair <A>::<B>   # 抽格
~/bundle-graph/bin/bgb --project <P> walk --pair <A>::<B>     # 开台账（判读前必须先开）
~/bundle-graph/bin/bgb --project <P> judge --pair <A>::<B>    # 台账填完 → 入库 + 重建视图
~/bundle-graph/bin/bgb --project <P> judge --file <绝对路径>.csv   # 外部填的表读入
~/bundle-graph/bin/bgb --project <P> seed               # 视图里填过的回收进库
~/bundle-graph/bin/bgb --project <P> b-report           # B 轨报告：撞车边 / 主语混层 / 必盯格
~/bundle-graph/bin/bgb --project <P> export             # 逐格判读导成一本 Excel
~/bundle-graph/bin/bgb --project <P> matrix             # 题×题矩阵，每对一页
```

开判前先过闸：`~/bundle-graph/bin/bgq --project <P> gate`，P0 不为 0 不判。

## 硬规矩

1. **一条边 = 一个版本对**，方向不敏感（A×B 与 B×A 同一条边）；键一律 `::`，只有 CSV 文件名用 `__`。
2. **一条一条来**：每轮只取队列里第一条 `status=pending`，逐格判完再改 `done` 并记 `cells_done` 与时间。**不抽样、不批量套同一个 verdict**——同一 verdict 抄满一条边等于没判。
3. **`link` 必须共享同一个动作**（同一动词、同一对象、同一时间窗）。能编出一句因果话不构成 `link`，那只是措辞；「都跟企业有关」「都算能力」一律 `none`。
4. **主语不是同一主体时一律 `none`**：题写「我」（个人层）对「我们公司」（组织层），中间没有可传导的动作；层级混题在报告里点名，处理方式是问卷导语统一指代，不是改判读。
5. **只填语义，不填数字**；只读题面，不看文献、不看 A 轨证据档。`judge --file` 用绝对路径，相对路径必报 FileNotFoundError。
6. **写库只经 `bg/lib/store.py`**，脚本不各写各的；判读库只增不减，错了 `git checkout -- judgments.csv`。

## 常见坑

| 表现 | 处理 |
|---|---|
| `judge --file` 报 FileNotFoundError | 先 `walk --pair … --checked none` 开台账，再写绝对路径 |
| 报「该边不存在」拒写 | `judgments.csv` 键分隔符混用（旧行 `__`），先归一化成 `::` |
| `walk` 空转、题面缺失 | 版本在 registry 有题项却没入图 → `bgq versions --missing --apply` |
| `seed` 回填出正反两行 | 旧 bug，已修：工作表方向跟随库，判读只认 `judgments.csv` |

## 判完怎么用

判完一批就出 `b-report`：逐题是原料，报告才是能拿去讨论的东西（哪两条边撞车、哪几道题主语混层、预调研要盯哪几格）。B 轨唯一的验证方式是预调研 N≈100 的题级相关矩阵：`pred ≥ +2` 的格实测相关应系统性高于 `pred = 0` 的格；不显著或反号，改判读，不改数据。
