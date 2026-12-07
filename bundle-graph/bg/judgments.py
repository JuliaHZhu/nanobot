#!/usr/bin/env python3
"""判读库：唯一判读存储。

分层（2026-11-17 定）：
  库    <lib>/judgments.csv         逐格判读，只增；同一 (a,b,i,j) 覆写即修正，靠 git 回滚
  视图  judge/*.csv、边卡 semantic、manifest、home  全部由库重算，删了能重建

任何写判读的地方都走 put()，任何读进度的地方都走 summary()，不要直接读边卡。
lib = projects/<P>/measurement/bundle-graph；传 vault 会解析到同级 lib。
"""
from __future__ import annotations

import csv
import datetime
import pathlib

VERDICTS = {"same": 1.0, "link": 0.5, "none": 0.0, "conflict": -1.0}
# pred = 假设成立时这一格该不该出现相关：+2 强正 / +1 中正 / 0 无 / -1 中负 / -2 强负
PREDS = {"2", "1", "0", "-1", "-2"}
HEADER = ["a", "b", "i", "j", "verdict", "pred", "note", "judged_at"]
SHEET_HEADER = ["a", "b", "cell", "i", "j", "item_a", "text_a", "src_a",
                "item_b", "text_b", "src_b", "verdict", "pred", "note"]


def _follow(d: pathlib.Path) -> pathlib.Path:
    """d/LIBROOT 指向全项目共用的库目录时跟过去。"""
    ptr = d / "LIBROOT"
    if ptr.exists():
        t = ptr.read_text(encoding="utf-8").strip()
        if t:
            return (d / t).resolve()
    return d


def path(root) -> pathlib.Path:
    """判读库位置。传 lib（含 judgments.csv）或 vault 都能解析到库文件。

    库是新建的话 judgments.csv 还不存在，这时也要认 LIBROOT 指的共用库——
    否则第一次判读会把 csv 写进视图目录，下一次又从视图里读回来。
    """
    root = pathlib.Path(root)
    followed = None
    for d in (root, root.parent / "bundle-graph"):
        real = _follow(d) if (d / "LIBROOT").exists() else d
        if real != d and followed is None:
            followed = real / "judgments.csv"
        if (real / "judgments.csv").exists():
            return real / "judgments.csv"
    return followed or root / "judgments.csv"


def load(vault) -> dict[tuple, dict]:
    p = path(vault)
    if not p.exists():
        return {}
    out: dict[tuple, dict] = {}
    with p.open(encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            try:
                k = (r["a"], r["b"], int(r["i"]), int(r["j"]))
            except (KeyError, ValueError):
                continue
            out[k] = {h: (r.get(h) or "") for h in HEADER}
    return out


def save(vault, rows: dict[tuple, dict]) -> pathlib.Path:
    p = path(vault)
    with p.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=HEADER)
        w.writeheader()
        for k in sorted(rows):
            w.writerow({h: rows[k].get(h, "") for h in HEADER})
    return p


def put(rows: dict, a: str, b: str, i, j, verdict: str, note: str = "", pred: str = "") -> None:
    pv = str(pred).strip().lstrip("+")
    if pv and pv not in PREDS:
        raise ValueError(f"pred 只收 +2/+1/0/−1/−2（收到 {pred!r}）；机制句写 note")
    rows[(a, b, int(i), int(j))] = {
        "a": a, "b": b, "i": str(int(i)), "j": str(int(j)),
        "verdict": verdict.strip().lower(),
        "pred": pv,
        "note": note or "",
        "judged_at": datetime.date.today().isoformat(),
    }


def for_edge(rows: dict, a: str, b: str) -> dict[tuple, dict]:
    """方向无关：A×B 与 B×A 都算这一对，统一回到 (a,b) 并把题号对换。

    库是全项目共用的，同一对可能在两个项目里以相反方向存着；只认 (x,y) in ((a,b),(b,a))
    会把同一格子当成两格。
    """
    out = {}
    for k, v in rows.items():
        x, y, i, j = k
        if (x, y) == (a, b):
            out[(a, b, i, j)] = v
        elif (x, y) == (b, a):
            out[(a, b, j, i)] = v
    return out


def summary(rows: dict, a: str, b: str, cells: int | None = None) -> dict | None:
    """该边的判读汇总；一格都没有就返回 None。cells = 该边应有的总格数。"""
    mine = for_edge(rows, a, b)
    done = [v for v in mine.values() if (v.get("verdict") or "") in VERDICTS]
    if not done:
        return None
    counts: dict[str, int] = {}
    for v in done:
        counts[v["verdict"]] = counts.get(v["verdict"], 0) + 1
    mean = round(sum(VERDICTS[v["verdict"]] for v in done) / len(done), 4)
    preds: dict[str, int] = {}
    for v in done:
        pv = (v.get("pred") or "").strip()
        if pv:
            preds[pv] = preds.get(pv, 0) + 1
    pred_mean = None
    if preds:
        n = sum(preds.values())
        pred_mean = round(sum(int(k) * c for k, c in preds.items()) / n, 3)
    total = cells if cells is not None else len(mine)
    return {
        "cells": total,
        "judged": counts,
        "mean": mean,
        "preds": preds,
        "pred_mean": pred_mean,
        "conclusion": f"逐题 {len(done)}/{total} 对已判：" + " / ".join(f"{k} {v}" for k, v in sorted(counts.items())),
        "n_judged": len(done),
        "complete": bool(total and len(done) >= total),
    }


def src_label(it: dict) -> str:
    """工作表里的源标注：cite-key｜节 p页码；没有就写版本 #第几题。"""
    s = it.get("source") or {}
    anc = s.get("anchor") or {}
    lab = "｜".join(x for x in (s.get("cite_key") or "", anc.get("section") or "") if x)
    if anc.get("page"):
        lab += f" p{anc['page']}"
    if not lab:
        lab = f"{it.get('scale_version_id', '')} #{it.get('order', '')}"
    return lab


def write_sheet(path: pathlib.Path, a: str, b: str, items_a: list[dict],
                items_b: list[dict], mine: dict | None = None,
                pairs: list[tuple] | None = None) -> int:
    """工作表 = 题面（权威库）+ verdict（判读库）。视图，随时可重算。

    pairs 给了就只写那几格（抽样表），不给就写全组合。
    """
    import csv as _csv

    mine = mine or {}
    if pairs is None:
        pairs = [(i, j, x, y) for i, x in enumerate(items_a, 1) for j, y in enumerate(items_b, 1)]
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = _csv.writer(fh)
        w.writerow(SHEET_HEADER)
        for i, j, x, y in pairs:
            prev = (mine.get((a, b, int(i), int(j)))
                    or mine.get((b, a, int(j), int(i))) or {})
            w.writerow([
                a, b, f"{i}×{j}", i, j,
                x["item_id"], x["text"], src_label(x),
                y["item_id"], y["text"], src_label(y),
                prev.get("verdict", ""), prev.get("pred", ""), prev.get("note", ""),
            ])
    return len(pairs)
