"""Export the pooled per-image oracle comparison from the saved no-blur test ranks."""

import argparse
import json
from pathlib import Path
import sys

import numpy as np

from update_results_table import ALGORITHMS, DEFAULT_RUNS, METRICS, REPO_ROOT, TEST_SPLITS, THESIS_ROOT

sys.path.insert(0, str(REPO_ROOT / "benchmark" / "benchmarks"))
from mrr_confidence_intervals import bootstrap_samples, image_metrics, load_rank_grid, percentile_bounds


DEFAULT_OUTPUT = THESIS_ROOT / "contents" / "results" / "assets" / "oracle_metrics.json"
EXCLUDED = ("full_colour_inversion",)
CONFIDENCE = 0.95
RESAMPLES = 10_000
SEED = 20261106
TOLERANCE = 1e-12


def scores_by_run(run):
    manifest = json.loads((run / "run_manifest.json").read_text(encoding="utf-8"))
    methods = manifest["config"]["algorithms"]
    transforms = manifest["config"]["transformations"]
    categories = manifest["transform_categories"]
    if (
        manifest["status"] != "complete" or manifest["split"] not in TEST_SPLITS
        or manifest["config"]["limit"] is not None
        or set(methods) != {algorithm for algorithm, _, _ in ALGORITHMS}
        or manifest["algorithm_definitions"]["math_hash"]["extraction_blur"] is not False
    ):
        raise ValueError(f"{run}: expected a complete no-blur test run.")
    image_ids = [row["image_id"] for row in manifest["images"]]
    ranks, _ = load_rank_grid(
        run / "hash_results.csv", methods, transforms, len(image_ids),
        image_ids=image_ids, dataset=manifest["dataset"], split=manifest["split"], categories=categories,
    )
    scores, _, _ = image_metrics(ranks, transforms, categories, exclude_transformations=EXCLUDED)
    return methods, scores


def oracle_rows(methods, groups):
    pooled = np.concatenate(groups)
    rows = []
    for objective_index, objective in enumerate(METRICS):
        best_fixed = pooled.mean(axis=0)[:, objective_index].argmax()
        # Prefer the fixed hash on a tie, then the highest score on the other metric.
        secondary_index = 1 - objective_index
        fixed, oracle, draws = [], [], []
        for group_index, scores in enumerate(groups):
            primary = scores[:, :, objective_index]
            tied = primary >= primary.max(axis=1, keepdims=True) - TOLERANCE
            secondary = np.where(tied, scores[:, :, secondary_index], -np.inf)
            winners = (secondary >= secondary.max(axis=1, keepdims=True) - TOLERANCE).argmax(axis=1)
            winners[tied[:, best_fixed]] = best_fixed
            fixed.append(scores[:, best_fixed])
            oracle.append(scores[np.arange(len(scores)), winners])
            draws.append(
                bootstrap_samples(oracle[-1] - fixed[-1], resamples=RESAMPLES, seed=SEED + group_index)
                * len(scores) / len(pooled)
            )
        fixed_scores = np.concatenate(fixed).mean(axis=0)
        oracle_scores = np.concatenate(oracle).mean(axis=0)
        lower, upper = percentile_bounds(sum(draws), CONFIDENCE)
        for metric, fixed_score, oracle_score, low, high in zip(METRICS, fixed_scores, oracle_scores, lower, upper):
            rows.append({
                "objective": objective,
                "metric": metric,
                "fixed_method": methods[best_fixed],
                "fixed": float(fixed_score),
                "oracle": float(oracle_score),
                "gain": float(oracle_score - fixed_score),
                "ci_lower": float(low),
                "ci_upper": float(high),
            })
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    groups = []
    for run in DEFAULT_RUNS:
        methods, scores = scores_by_run(run)
        # Keep the thesis method order across runs, including as a final tie-break.
        ordered_methods = [algorithm for algorithm, _, _ in ALGORITHMS]
        groups.append(scores[:, [methods.index(method) for method in ordered_methods]])
    data = {
        "source_runs": [run.relative_to(REPO_ROOT).as_posix() for run in DEFAULT_RUNS],
        "images": sum(map(len, groups)),
        "weighting": "category",
        "excluded_transformations": ["original", *EXCLUDED],
        "bootstrap": {"confidence": CONFIDENCE, "resamples": RESAMPLES, "seed": SEED},
        "rows": oracle_rows(ordered_methods, groups),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Updated {args.output}")


if __name__ == "__main__":
    main()
