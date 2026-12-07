# 数据格式（v2：库 + 视图）

能力在 `bg/`，数据在 `bundle-graph/`。全部 jsonl 一行一个对象，UTF-8，不缩进。
**库只由代码写**；`bundle-wiki/` 是渲染出来的视图，可整目录删除后重建。

## 库文件清单

| 文件 | 写者 | 说明 |
|---|---|---|
| `spec.json` | 人 | 构念表、版本映射、改注表路径 |
| `model.json` | 人 | 模型箭头（必要边唯一来源）、调节位、note |
| `nodes.jsonl` | `init_lib.py` / `add-version` | 版本节点 |
| `items.jsonl` | `init_lib.py` | 入卷题面快照 |
| `edges.jsonl` | `add-edge` / `judge` / `ensure_skeleton` | 版本对边 |
| `judgments.csv` | `judge` / `seed` / `migrate` | 逐格判读 |
| `evidence.jsonl` | `scan.py` | A 轨检索候选（未入库） |
| `grids/*.csv` | `init_lib.py grid` | 题对全表，仅参考 |

## spec.json

| 键 | 必填 | 说明 |
|---|---|---|
| `constructs[]` | 是 | `code` / `version`（scales 注表的 `scale_version_id`）/ `source` / `items` / `dims` / `scale` / `status="in_use"` / `note` |
| `alternates[]` | 否 | 备选版本，只登记节点，不进边 |
| `drop{}` | 否 | 题 id → 淘汰理由（如 `dropped-by-author`）。原作者自标淘汰按此处理 |
| `dims{}` | 否 | 构念 → {题号: 维度名} |
| `registry` / `sources` | 否 | 注表路径，默认 `$BEE_KNOWLEDGE/sources/` |

## model.json

```json
{
  "arrows": {"A-B": "H1", "B-C": "H2"},
  "moderators": [{"variable": "M", "path": "A-B", "hypothesis": "H10"}],
  "note": "一句话说明哪些效应只估计、不作假设"
}
```

`arrows` 的键是「构念码-构念码」，值为假设号。**必要边只从这里来**；文件缺失时 `arrows` 返回 0 条并标 `source: missing`，不回退任何项目的默认箭头。

## nodes.jsonl

| 字段 | 说明 |
|---|---|
| `id` | 版本节点 id，如 `A-Fake2020-3` |
| `construct` | 中文名 / 英文名，人读 |
| `construct_code` | 构念码，如 `A`；边与箭头的连接键 |
| `scale_version_id` | 对应 `items.json` 的版本 id |
| `n_items` | **实际入卷题数**（已扣淘汰题） |
| `dropped_items[]` | 淘汰的 item_id；原作者自标淘汰也要记在这里 |
| `status` | `in_use` / `alternate` |
| `cite_key` / `source` / `scale` / `dims` / `items` | 出处与形态 |

格数 = `n_items(a) × n_items(b)`，不用 registry 全题数。

## items.jsonl

`item_id`（注表原 id）/ `code`（本工具题码，如 `A7`）/ `construct` / `version` / `dim` /
`text`（verbatim，只读注表）/ `scoring`（scored / 淘汰理由）/ `cite_key` / `page` / `locator` / `reverse`。

### anchor 的六种形态（`locator` 是拼出来的）

| anchor 里有什么 | locator 长什么样 |
|---|---|
| `page` | `p.26` |
| `pdf_page` | `PDF p.11 · 刊页 395` |
| `table` | `Table 1` / `Appendix Table AI` |
| `appendix` | `Appendix A, behavioral-intentions battery, item 12` |
| `section` | `Original Items` / `§4.2.1` |
| 只有 `file` | 直接给 scales 侧车 md 路径 |

## edges.jsonl

```json
{"key":"A-Fake2020-3::C-Fake2022-2","a":"…","b":"…","type":"cross",
 "tier":"1","dir":"+","predicted_null":null,
 "evidence":[{"study":"fake2026-vara-varb","r":0.55,"scope":"version","where":"p.9 Table 3"}],
 "semantic":{"cells":48,"judged":{"link":48},"mean":0.0,"conclusion":"…"},
 "note":""}
```

| 字段 | 取值 |
|---|---|
| `type` | `cross`（跨构念）/ `self`（同构念两版本）/ `loop`（自环） |
| `tier` | `1` 直接实证 / `2` 构念族级 / `3a` 未判 / `3b` 判了未完 / `3c` 判满 |
| `scope` | 证据项字段：`version`（测的正是这一版）/ `construct`（只到构念层） |
| `dir` | `+` / `-` / `⊥`（无方向）/ `?`（未定） |
| `predicted_null` | 预期无关系时置 true |
| `semantic` | 由判读库聚合，judge 写回；render 只读 |

骨架（cross / self / loop）由 `store.ensure_skeleton` 补，只补缺、不覆盖已有边。

## judgments.csv

列：`a,b,i,j,verdict,note,judged_at`。`(a,b,i,j)` 是唯一键，方向无关（A×B 与 B×A 同一条）。
`verdict` ∈ `same` / `link` / `none` / `conflict`。同一格重判即覆写，回滚靠 git。

## grids/A-B.csv（题对全表）

列固定九项：`a_code, a_text, a_loc, b_code, b_text, b_loc, relation, expect, note`。

- 只生成不覆盖：已存在的表跳过，不冲掉已填判读。
- 只用于看铺开量；真正的判读台账在 `judge/*.csv`（视图），唯一存储在 `judgments.csv`（库）。
