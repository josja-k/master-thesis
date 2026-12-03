#!/usr/bin/env python3
"""Visualize Markdown retrieval-confidence reports containing score and paired tables.

Usage:
    pip install numpy pandas matplotlib
    python plot_retrieval_report.py report.md -o figures

Recognizes these Markdown table columns (also with escaped `\\|` separators):
    Dataset | Split | Method | Metric | Images | Estimate | CI lower | CI upper
    Dataset | Split | A | B | Metric | Difference | CI lower | CI upper

Each Dataset/Split group gets up to four figures, saved as PNG and SVG.
By default, figures go beside the report in <report-stem>_figures/.
CI bounds are read from the report, never recalculated.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # Works without a GUI, including on remote servers.
import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

SCORE_COLUMNS = ["Dataset", "Split", "Method", "Metric", "Images", "Estimate", "CI lower", "CI upper"]
PAIR_COLUMNS = ["Dataset", "Split", "A", "B", "Metric", "Difference", "CI lower", "CI upper"]
DISPLAY_NAMES = {
    "math_hash": "MathHash", "math_hash_256": "MathHash-256",
    "PDQ_aligned": "PDQ aligned", "vishash": "VisHash",
    "pdq": "PDQ", "phash": "pHash", "dhash": "dHash", "ahash": "aHash",
}
BLUE = "#2876A5"
GREEN = "#148476"
RED = "#BA4C57"
ORANGE = "#B67A29"
TEXT = "#273C4B"
SUBTLE = "#5D7180"
GRID = "#E0E7EC"


def display_name(s: str) -> str:
    return DISPLAY_NAMES.get(s, s)


def slug(s: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", s).strip("_") or "results"


def metric_label(s: str) -> str:
    return s.replace("weighted ", "Weighted ", 1)


def read_markdown_tables(path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Extract table rows based on header names, independent of section headings."""
    score_rows, pair_rows = [], []
    active = None
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip().replace(r"\|", "|")
        # Match both ordinary Markdown and escaped-pipe Markdown copied from chat.
        if not (line.startswith("|") and line.endswith("|")):
            active = None
            continue
        cells = [x.strip().strip("` ") for x in line.strip("|").split("|")]
        normalized = [x.lower() for x in cells]
        if normalized == [x.lower() for x in SCORE_COLUMNS]:
            active = "score"
            continue
        if normalized == [x.lower() for x in PAIR_COLUMNS]:
            active = "pair"
            continue
        if all(re.fullmatch(r":?-{3,}:?", x) for x in cells):
            continue
        columns = SCORE_COLUMNS if active == "score" else PAIR_COLUMNS
        if active is None or len(cells) != len(columns):
            continue
        row = dict(zip(columns, cells))
        if active == "score":
            score_rows.append(row)
        else:
            pair_rows.append(row)

    scores = pd.DataFrame(score_rows, columns=SCORE_COLUMNS)
    pairs = pd.DataFrame(pair_rows, columns=PAIR_COLUMNS)
    if scores.empty and pairs.empty:
        raise ValueError("No recognized tables. Check the table headers in the input file.")
    for df, columns in ((scores, ["Images", "Estimate", "CI lower", "CI upper"]),
                        (pairs, ["Difference", "CI lower", "CI upper"])):
        if not df.empty:
            for col in columns:
                df[col] = pd.to_numeric(df[col], errors="raise")
            if (df["CI lower"] > df["CI upper"]).any():
                raise ValueError("Some confidence intervals have lower > upper.")
    return scores, pairs


def ordered_metrics(scores: pd.DataFrame, pairs: pd.DataFrame) -> list[str]:
    metrics = list(dict.fromkeys([*scores.get("Metric", []), *pairs.get("Metric", [])]))
    return sorted(metrics, key=lambda x: ("MRR" not in x.upper(), x.lower()))


def ordered_methods(scores: pd.DataFrame, pairs: pd.DataFrame, metrics: list[str]) -> list[str]:
    """Use first metric's score estimates; fall back to pairwise aggregate differences."""
    methods = set(scores.get("Method", [])) | set(pairs.get("A", [])) | set(pairs.get("B", []))
    priority = metrics[0]
    ranked = {}
    ss = scores[scores["Metric"] == priority]
    ranked.update(dict(zip(ss["Method"], ss["Estimate"])))
    pp = pairs[pairs["Metric"] == priority]
    strengths = {method: 0.0 for method in methods}
    for r in pp.itertuples(index=False):
        strengths[r.A] += r.Difference
        strengths[r.B] -= r.Difference
    # Scores, if available, determine order; pairwise strengths handle missing scores.
    return sorted(methods, key=lambda m: (m not in ranked, -ranked.get(m, 0), -strengths[m], m))


def save_fig(fig, target: Path, formats: list[str], dpi: int) -> None:
    for ext in formats:
        out = target.with_suffix("." + ext)
        fig.savefig(out, dpi=dpi, bbox_inches="tight", facecolor="white")
        print(f"Saved {out}")
    plt.close(fig)


def page_title(dataset: str, split: str) -> str:
    return f"{dataset.capitalize()} · {split} split"


def setup_ax(ax):
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(axis="y", length=0)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)


def plot_score_intervals(
    scores: pd.DataFrame, metrics: list[str], order: list[str],
    dataset: str, split: str, target: Path, formats: list[str], dpi: int, axis_mode: str,
):
    fig, axes = plt.subplots(1, len(metrics), figsize=(max(7.8, 5.3 * len(metrics)), max(5, len(order) * 0.55 + 2.7)),
                             sharey=True, squeeze=False)
    y = np.arange(len(order))
    for k, metric in enumerate(metrics):
        ax = axes[0, k]
        ss = scores[scores["Metric"] == metric].set_index("Method")
        color = BLUE if k % 2 == 0 else GREEN
        lo_all, hi_all = [], []
        for i, method in enumerate(order):
            if method not in ss.index:
                continue
            r = ss.loc[method]
            # 0..1 score to 0..100 percent on axis.
            x, lo, hi = 100 * r["Estimate"], 100 * r["CI lower"], 100 * r["CI upper"]
            ax.plot([lo, hi], [i, i], color=color, lw=2.5, solid_capstyle="round")
            ax.plot([lo, lo], [i - .12, i + .12], color=color, lw=1.1)
            ax.plot([hi, hi], [i - .12, i + .12], color=color, lw=1.1)
            ax.scatter([x], [i], color=color, s=38, edgecolors="white", linewidths=.7, zorder=5)
            lo_all.append(lo)
            hi_all.append(hi)
        if not lo_all:
            continue
        if axis_mode == "full":
            ax.set_xlim(0, 100)
        else:
            width = max(2.5, max(hi_all) - min(lo_all))
            pad = width * .11
            ax.set_xlim(max(0, min(lo_all) - pad), min(100, max(hi_all) + pad))
        ax.set_title(metric_label(metric), fontsize=13, fontweight="bold", pad=15)
        ax.set_xlabel("Score (%)")
        ax.set_yticks(y, [display_name(m) for m in order])
        ax.tick_params(axis="y", labelleft=True, labelsize=10)
        setup_ax(ax)
    axes[0, 0].set_ylim(len(order) - .5, -.5)
    fig.suptitle(f"{page_title(dataset, split)} · score estimates", x=.035, y=.995,
                 ha="left", fontsize=17, fontweight="bold")
    note = "Dots: estimate; bars: supplied confidence intervals."
    if axis_mode == "auto":
        note += " Horizontal axes are zoomed."
    fig.text(.035, .005, note, color=SUBTLE, fontsize=9)
    fig.tight_layout(rect=(.02, .035, 1, .94))
    save_fig(fig, target, formats, dpi)


def plot_score_heatmap(
    scores: pd.DataFrame, metrics: list[str], order: list[str],
    dataset: str, split: str, target: Path, formats: list[str], dpi: int,
):
    mat = np.full((len(order), len(metrics)), np.nan)
    for i, method in enumerate(order):
        for j, metric in enumerate(metrics):
            ss = scores[(scores["Method"] == method) & (scores["Metric"] == metric)]
            if not ss.empty:
                mat[i, j] = float(ss.iloc[0]["Estimate"])
    if np.all(np.isnan(mat)):
        return
    fig, ax = plt.subplots(figsize=(max(6.5, 3.8 * len(metrics)), max(5.0, .6 * len(order) + 2.0)))
    mn, mx = np.nanmin(mat), np.nanmax(mat)
    delta = max(.005, (mx - mn) * .06)
    vmin = max(0, mn - delta)
    vmax = min(1, mx + delta)
    if vmin == vmax:
        vmin, vmax = max(0, vmin - .005), min(1, vmax + .005)
    cm = plt.get_cmap("YlGnBu").copy()
    cm.set_bad("#F1F4F7")
    im = ax.imshow(np.ma.masked_invalid(mat), cmap=cm, vmin=vmin, vmax=vmax, aspect="auto")
    ax.set_xticks(np.arange(len(metrics)), [metric_label(m) for m in metrics])
    ax.set_yticks(np.arange(len(order)), [display_name(m) for m in order])
    ax.set_xticks(np.arange(-.5, len(metrics), 1), minor=True)
    ax.set_yticks(np.arange(-.5, len(order), 1), minor=True)
    ax.grid(which="minor", color="white", linewidth=2)
    ax.tick_params(which="both", length=0)
    for i in range(len(order)):
        for j in range(len(metrics)):
            if np.isnan(mat[i, j]):
                continue
            rgba = cm((mat[i, j] - vmin) / (vmax - vmin))
            luminance = .2126 * rgba[0] + .7152 * rgba[1] + .0722 * rgba[2]
            ax.text(j, i, f"{mat[i, j]:.4f}", ha="center", va="center",
                    fontsize=11, color="white" if luminance < .50 else TEXT, fontweight="bold")
    cb = fig.colorbar(im, ax=ax, fraction=.045, pad=.05)
    cb.set_label("Score (0–1); colour scale zoomed to observed range")
    fig.suptitle(f"{page_title(dataset, split)} · score heatmap", fontsize=16, fontweight="bold", y=.995)
    fig.tight_layout(rect=(0, 0, 1, .95))
    save_fig(fig, target, formats, dpi)


def pair_matrices(pairs: pd.DataFrame, metrics: list[str], order: list[str]):
    n = len(order)
    index = {m: i for i, m in enumerate(order)}
    matrices = {}
    for metric in metrics:
        v, lo, hi = (np.full((n, n), np.nan) for _ in range(3))
        pp = pairs[pairs["Metric"] == metric]
        for r in pp.itertuples(index=False):
            i, j = index[r.A], index[r.B]
            # itertuples uses safe positional indexing even for columns containing spaces.
            v[i, j], lo[i, j], hi[i, j] = r[5], r[6], r[7]
            v[j, i], lo[j, i], hi[j, i] = -r[5], -r[7], -r[6]
        matrices[metric] = (v, lo, hi)
    return matrices


def plot_pair_heatmap(
    matrices, metrics: list[str], order: list[str], dataset: str, split: str,
    target: Path, formats: list[str], dpi: int,
):
    n = len(order)
    maxval = max((np.nanmax(np.abs(v)) for v, _, _ in matrices.values() if np.isfinite(v).any()), default=.01)
    bound = max(.01, np.ceil(100 * maxval) / 100)
    palette = mcolors.LinearSegmentedColormap.from_list(
        "difference", ["#B44154", "#F7DDE1", "#FFFFFF", "#D0E8F4", "#286E9B"])
    palette.set_bad("#F1F3F6")
    norm = mcolors.TwoSlopeNorm(vmin=-bound * 100, vcenter=0, vmax=bound * 100)
    fig, axs = plt.subplots(1, len(metrics), figsize=(max(8, 8.4 * len(metrics)), max(6.8, .85 * n + 2.6)),
                            squeeze=False)
    for k, metric in enumerate(metrics):
        ax = axs[0, k]
        vals, lows, highs = matrices[metric]
        tri = np.full((n, n), np.nan)
        tri[np.triu_indices(n, 1)] = 100 * vals[np.triu_indices(n, 1)]
        im = ax.imshow(np.ma.masked_invalid(tri), cmap=palette, norm=norm)
        ax.set_xticks(np.arange(n), [display_name(m) for m in order], rotation=40,
                      ha="right", rotation_mode="anchor", fontsize=10)
        ax.set_yticks(np.arange(n), [display_name(m) for m in order], fontsize=10)
        ax.set_title(metric_label(metric), fontsize=14, fontweight="bold", pad=14)
        ax.set_xlabel("Column method")
        if k == 0:
            ax.set_ylabel("Row method")
        ax.set_xticks(np.arange(-.5, n, 1), minor=True)
        ax.set_yticks(np.arange(-.5, n, 1), minor=True)
        ax.grid(which="minor", color="#DCE5EC", lw=.8)
        ax.tick_params(which="both", length=0)
        for s in ax.spines.values():
            s.set_visible(False)
        for i in range(n):
            for j in range(i + 1, n):
                x = tri[i, j]
                if not np.isfinite(x):
                    continue
                includes_zero = lows[i, j] <= 0 <= highs[i, j]
                suffix = "†" if includes_zero else ""
                rgba = palette(norm(x))
                luminance = .2126 * rgba[0] + .7152 * rgba[1] + .0722 * rgba[2]
                ax.text(j, i, f"{x:+.2f}{suffix}", ha="center", va="center",
                        fontsize=9.0 if n <= 10 else 7.5,
                        color="white" if luminance < .44 else TEXT,
                        fontweight="bold" if includes_zero else "normal")
    fig.suptitle(f"{page_title(dataset, split)} · pairwise differences", fontsize=18,
                 fontweight="bold", x=.035, y=.995, ha="left")
    fig.text(.035, .935, "Cell = row − column (percentage points); blue favours row, red favours column.",
             fontsize=10.5, color=SUBTLE)
    cbar = fig.colorbar(im, ax=axs.ravel().tolist(), orientation="horizontal", fraction=.04, pad=.13, aspect=38)
    cbar.set_label("Difference (percentage points)")
    fig.text(.035, .018, "† Supplied confidence interval includes zero; see pairwise interval chart.",
             fontsize=10, color=SUBTLE)
    fig.subplots_adjust(left=.07, right=.98, top=.83, bottom=.22, wspace=.25)
    save_fig(fig, target, formats, dpi)


def plot_pair_intervals(
    matrices, metrics: list[str], order: list[str], dataset: str, split: str,
    target: Path, formats: list[str], dpi: int,
):
    # Only include pairs present for at least one metric.
    candidates = [(i, j) for i in range(len(order)) for j in range(i + 1, len(order))
                  if any(np.isfinite(matrices[m][0][i, j]) for m in metrics)]
    if not candidates:
        return
    nrows = len(candidates)
    fig, axes = plt.subplots(1, len(metrics), figsize=(max(9, len(metrics) * 6.5 + 3.5), max(5.5, .37 * nrows + 2.4)),
                             sharey=True, squeeze=False)
    ys = np.arange(nrows)
    all_ranges = []
    for metric in metrics:
        vals, lows, highs = matrices[metric]
        all_ranges.extend((lows[i, j] * 100, highs[i, j] * 100) for i, j in candidates if np.isfinite(vals[i, j]))
    lower_bound = min(0, min(l for l, h in all_ranges))
    upper_bound = max(0, max(h for l, h in all_ranges))
    padding = max(.6, (upper_bound - lower_bound) * .06)
    for k, metric in enumerate(metrics):
        ax = axes[0, k]
        vals, lows, highs = matrices[metric]
        for pos, (i, j) in enumerate(candidates):
            if not np.isfinite(vals[i, j]):
                continue
            x, low, high = vals[i, j] * 100, lows[i, j] * 100, highs[i, j] * 100
            color = ORANGE if low <= 0 <= high else (BLUE if x > 0 else RED)
            ax.plot([low, high], [pos, pos], color=color, linewidth=2.3, solid_capstyle="round")
            ax.plot([low, low], [pos - .13, pos + .13], color=color, linewidth=1.0)
            ax.plot([high, high], [pos - .13, pos + .13], color=color, linewidth=1.0)
            ax.scatter([x], [pos], color=color, s=27, zorder=4,
                       edgecolors="white", linewidths=.6)
        ax.axvline(0, color=TEXT, lw=1.2)
        ax.set_xlim(lower_bound - padding, upper_bound + padding)
        ax.set_title(metric_label(metric), fontsize=13, fontweight="bold", pad=14)
        ax.set_xlabel("A − B (percentage points)")
        ax.set_yticks(ys, [f"{display_name(order[i])} − {display_name(order[j])}" for i, j in candidates])
        ax.tick_params(axis="y", labelleft=True, labelsize=9)
        setup_ax(ax)
        # Separate method A groups.
        for p in range(1, nrows):
            if candidates[p][0] != candidates[p-1][0]:
                ax.axhline(p - .5, color=GRID, lw=.9)
    axes[0, 0].set_ylim(nrows - .5, -.5)
    fig.suptitle(f"{page_title(dataset, split)} · paired differences with confidence intervals",
                 fontsize=16, fontweight="bold", x=.035, y=.997, ha="left")
    fig.text(.035, .008, "Blue: positive; red: negative; orange: interval includes zero."
             " All intervals are taken directly from the report.", color=SUBTLE, fontsize=9)
    fig.tight_layout(rect=(.015, .03, 1, .955))
    save_fig(fig, target, formats, dpi)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("report", type=Path, help="Markdown or text report containing the tables")
    parser.add_argument("-o", "--output-dir", type=Path,
                        help="Output folder; defaults to REPORT_PARENT/REPORT_STEM_figures")
    parser.add_argument("--formats", nargs="+", choices=("png", "svg", "pdf"), default=["png", "svg"])
    parser.add_argument("--dpi", type=int, default=200)
    parser.add_argument("--score-axis", choices=("auto", "full"), default="auto",
                        help="Zoomed score axis (default) or 0–100%%")
    args = parser.parse_args(argv)
    args.report = args.report.resolve()
    if args.output_dir is None:
        args.output_dir = args.report.parent / f"{args.report.stem}_figures"
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                         "svg.fonttype": "none", "axes.labelcolor": TEXT, "text.color": TEXT,
                         "xtick.color": TEXT, "ytick.color": TEXT})
    scores, pairs = read_markdown_tables(args.report)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    groups = set(zip(scores.get("Dataset", []), scores.get("Split", []))) | set(zip(pairs.get("Dataset", []), pairs.get("Split", [])))
    for dataset, split in sorted(groups):
        ss = scores[(scores["Dataset"] == dataset) & (scores["Split"] == split)]
        pp = pairs[(pairs["Dataset"] == dataset) & (pairs["Split"] == split)]
        metrics = ordered_metrics(ss, pp)
        order = ordered_methods(ss, pp, metrics)
        if not order:
            continue
        prefix = args.output_dir / f"{slug(dataset)}_{slug(split)}"
        print(f"\n{dataset} / {split}: {len(order)} methods, {len(metrics)} metrics, "
              f"{len(ss)} scores, {len(pp)} paired differences")
        if not ss.empty:
            plot_score_intervals(ss, metrics, order, dataset, split,
                                 Path(str(prefix) + "_score_intervals"), args.formats, args.dpi, args.score_axis)
            plot_score_heatmap(ss, metrics, order, dataset, split,
                               Path(str(prefix) + "_score_heatmap"), args.formats, args.dpi)
        if not pp.empty:
            matrices = pair_matrices(pp, metrics, order)
            plot_pair_heatmap(matrices, metrics, order, dataset, split,
                              Path(str(prefix) + "_pairwise_heatmap"), args.formats, args.dpi)
            plot_pair_intervals(matrices, metrics, order, dataset, split,
                                Path(str(prefix) + "_pairwise_intervals"), args.formats, args.dpi)


if __name__ == "__main__":
    main()
