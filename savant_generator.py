#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
汎用 Savant ジェネレーター
==========================
Baseball Savant風のパーセンタイル・ダッシュボードを、任意の評価データから自動生成する。

入力:
  - data CSV : 行 = 評価対象者、列 = id, name, role(任意) + 指標列
  - config JSON : 指標ごとの表示名・方向(大きいほど良い/悪い)・表示フォーマット

出力:
  - <出力先>/percentiles.csv        … 全員 × 全指標のパーセンタイル一覧
  - <出力先>/summary.csv            … 実測値 + 母集団平均/中央値
  - <出力先>/dashboard_<id>.png     … 個人別 Savant 風ダッシュボード

使い方:
  python savant_generator.py --data data.csv --config config.json --out out/ [--ids ID1 ID2 ...]
"""

import argparse
import json
import os

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import FancyBboxPatch, Circle

# ---------------------------------------------------------------- fonts
for f in ["/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"]:
    if os.path.exists(f):
        font_manager.fontManager.addfont(f)
plt.rcParams["font.family"] = ["Noto Sans CJK JP", "DejaVu Sans"]

# カラースケール: 青(低) → グレー(中) → 赤(高)
SAVANT_CMAP = LinearSegmentedColormap.from_list("savant", ["#325aa1", "#7f9bc9", "#b8bcc4", "#d98a8f", "#d82129"])

NAVY  = "#0d2240"
GREEN = "#4caf2e"
LIGHT = "#f4f5f7"


# ---------------------------------------------------------------- core
def compute_percentiles(df: pd.DataFrame, metrics: list) -> pd.DataFrame:
    """母集団内パーセンタイル(0-100)を計算。lower_is_better は反転。"""
    out = df[["id", "name"]].copy()
    n = len(df)
    for m in metrics:
        col = m["column"]
        vals = df[col].astype(float)
        rank = vals.rank(method="average", pct=True) * 100
        if not m.get("higher_is_better", True):
            rank = 100 - rank + (100 / n)  # 反転
        out[col] = rank.round(0).clip(1, 100).astype(int)
    return out


def _fmt(v, fmt):
    try:
        return format(v, fmt) if fmt else (f"{v:g}")
    except (ValueError, TypeError):
        return str(v)


def draw_dashboard(person, pct_row, metrics, pop_stats, title_meta, out_path):
    n = len(metrics)
    fig_h = 2.1 + 0.62 * n + 1.4
    fig, ax = plt.subplots(figsize=(9.6, fig_h), dpi=150)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, fig_h * 10)
    ax.axis("off")
    top = fig_h * 10

    # ---- ヘッダー(ネイビー帯)
    ax.add_patch(FancyBboxPatch((0, top - 16), 100, 16, boxstyle="round,pad=0,rounding_size=0.8", fc=NAVY, ec="none", zorder=1))
    ax.text(3, top - 6,    person["name"], color="white",     fontsize=19, fontweight="bold", va="center", zorder=2)
    sub = " | ".join(str(person[k]) for k in title_meta if k in person and pd.notna(person[k]))
    ax.text(3, top - 12.2, sub,            color="#cfd8e3", fontsize=10.5,                  va="center", zorder=2)

    # 総合スコア(平均パーセンタイル)バブル
    overall = int(round(np.mean([pct_row[m["column"]] for m in metrics])))
    ax.add_patch(Circle((92, top - 8), 5.4, transform=ax.transData, fc=SAVANT_CMAP(overall / 100), ec="white", lw=2, zorder=3))
    ax.text(92, top - 7.4,  str(overall),       color="white",      fontsize=15, fontweight="bold", ha="center", va="center", zorder=4)
    ax.text(92, top - 13.8, "総合パーセンタイル", color="#cfd8e3", fontsize=8,                     ha="center", va="center", zorder=4)

    # ---- 緑タイトルバー(Savant/FanGraphs 風)
    y = top - 21
    ax.add_patch(FancyBboxPatch((0, y - 4.5), 100, 4.5, boxstyle="round,pad=0,rounding_size=0.4", fc=GREEN, ec="none"))
    ax.text(2, y - 2.2,  "Percentiles | 評価指標",       color="white", fontsize=11.5, fontweight="bold", va="center")
    ax.text(98, y - 2.2, f"母集団 n = {pop_stats['n']}", color="white", fontsize=9,                       va="center", ha="right")

    # 目盛ヘッダー
    y -= 8.5
    bar_x0, bar_x1 = 30, 84
    ax.text(bar_x0, y + 1.5,                "POOR",    fontsize=8, color="#325aa1", fontweight="bold")
    ax.text((bar_x0 + bar_x1) / 2, y + 1.5, "AVERAGE", fontsize=8, color="#8a8f98",                    ha="center")
    ax.text(bar_x1, y + 1.5,                "ELITE",   fontsize=8, color="#d82129", fontweight="bold", ha="right")

    # ---- 指標バー
    row_h = 6.2
    for m in metrics:
        y    -= row_h
        col   = m["column"]
        pct   = int(pct_row[col])
        val   = person[col]
        color = SAVANT_CMAP(pct / 100)

        # ラベル
        ax.text(bar_x0 - 2, y, m.get("label", col), fontsize=10, ha="right", va="center", fontweight="bold", color="#222")
        # 背景バー
        ax.add_patch(FancyBboxPatch((bar_x0, y - 1.3), bar_x1 - bar_x0, 2.6, boxstyle="round,pad=0,rounding_size=1.2", fc="#d9dce1", ec="none"))
        # 中央線(50%tile)
        ax.plot([(bar_x0 + bar_x1) / 2] * 2, [y - 1.9, y + 1.9], color="#555", lw=1, zorder=3)
        # 実バー
        w = (bar_x1 - bar_x0) * pct / 100
        if w > 0.5:
            ax.add_patch(FancyBboxPatch((bar_x0, y - 1.3), w, 2.6, boxstyle="round,pad=0,rounding_size=1.2", fc=color, ec="none", zorder=2))
        # パーセンタイル・バブル
        cx = bar_x0 + w
        ax.add_patch(Circle((cx, y), 2.0, fc=color, ec="white", lw=1.6, zorder=4))
        ax.text(cx, y + 0.1, str(pct), fontsize=8.5, color="white", fontweight="bold", ha="center", va="center", zorder=5)
        # 実測値と母集団平均
        ax.text(bar_x1 + 3.0, y + 1.0, _fmt(val, m.get("format")), fontsize=10, fontweight="bold", va="center", color="#111")
        ax.text(bar_x1 + 3.0, y - 1.4, f"平均 {_fmt(pop_stats['mean'][col], m.get('format'))}", fontsize=7.5, va="center", color="#8a8f98")
        if not m.get("higher_is_better", True):
            ax.text(bar_x0 - 2, y - 2.3, "(低いほど良い)", fontsize=6.5, ha="right", va="center", color="#8a8f98")

    # フッター
    ax.text(1, 2.5, "汎用 Savant ジェネレーター | パーセンタイルは母集団内順位に基づく", fontsize=7.5, color="#8a8f98")
    fig.savefig(out_path, bbox_inches="tight", facecolor="white")
    plt.close(fig)

# ---------------------------------------------------------------- main
def generate(data_csv, config_json, out_dir, ids=None):
    os.makedirs(out_dir, exist_ok=True)
    df         = pd.read_csv(data_csv)
    with open(config_json, encoding="utf-8") as f:
        cfg    = json.load(f)
    metrics    = cfg["metrics"]
    title_meta = cfg.get("title_fields", [c for c in ("role", "group") if c in df.columns])
    pct        = compute_percentiles(df, metrics)
    pct.to_csv(os.path.join(out_dir, "percentiles.csv"), index=False, encoding="utf-8-sig")

    cols = [m["column"] for m in metrics]
    summary               = df[["id", "name"] + cols].copy()
    summary.loc["mean"]   = ["-", "母集団平均"]   + list(df[cols].mean().round(2))
    summary.loc["median"] = ["-", "母集団中央値"] + list(df[cols].median().round(2))
    # summary.to_csv(os.path.join(out_dir, "summary.csv"), index=False, encoding="utf-8-sig")

    pop_stats = {"n": len(df), "mean": df[cols].mean().round(2)}

    targets   = df if ids is None else df[df["id"].astype(str).isin([str(i) for i in ids])]
    paths     = []
    for _, person in targets.iterrows():
        row = pct[pct["id"] == person["id"]].iloc[0]
        p   = os.path.join(out_dir, f"dashboard_{person['id']}.png")
        draw_dashboard(person, row, metrics, pop_stats, title_meta, p)
        paths.append(p)
    return paths


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--config", required=True)
    ap.add_argument("--out", default="out")
    ap.add_argument("--ids", nargs="*", default=None, help="ダッシュボードを生成する対象ID(省略時は全員)")
    a = ap.parse_args()
    for p in generate(a.data, a.config, a.out, a.ids):
        print("generated:", p)
