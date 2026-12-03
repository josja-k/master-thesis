"""Export absolute test scores, validation and test ablations, and maths PDQ category scores."""

import argparse
import csv
import json
from pathlib import Path
from statistics import mean

from update_pdq_table import VARIANTS as PDQ_VARIANTS
from update_results_table import (
    ALGORITHMS, DATASET_NAMES, METRICS, REPO_ROOT, TEST_RUNS, TEST_SPLITS, THESIS_ROOT,
    paired_interval, read_bootstrap_report,
)


DEFAULT_OUTPUT = THESIS_ROOT / "contents" / "results" / "assets" / "overview_metrics.json"
RESULTS = REPO_ROOT / "results"
VALIDATION_ABLATION_RUNS = {
    "math": RESULTS / "noblur-ablation-validation" / "02_math_validation",
    "flickr": RESULTS / "noblur-ablation-validation" / "01_flickr_validation",
    "patents": RESULTS / "noblur-ablation-validation" / "03_patents_validation",
}
# Test-set ablations: maths uses the alternative test split, like the main benchmark.
TEST_ABLATION_RUNS = {
    "math": (RESULTS / "noblur-ablation-test-alt" / "01_math_test_alt", "test_alt"),
    "flickr": (RESULTS / "noblur-ablation-test" / "01_flickr_test", "test"),
    "patents": (RESULTS / "noblur-ablation-test" / "03_patents_test", "test"),
}
REFERENCE = "math_hash"
ABLATIONS = (
    (REFERENCE, "Unaligned reference, 432 bit"),
    ("math_hash_no_blur_aligned", "Add foreground alignment"),
    ("math_hash_blur", "Add extraction blur"),
    ("math_hash_balanced_216", "Both branches, 216 bit"),
    ("math_hash_structure_only", "Structure only, 216 bit"),
    ("math_hash_details_only", "Detail only, 216 bit"),
    ("math_hash_no_power", "Set AROP power to 1"),
    ("math_hash_no_tensor_smoothing", "Remove tensor smoothing"),
    ("math_hash_no_component_filter", "Remove component filtering"),
    ("math_hash_fixed_foreground", "Use fixed foreground threshold"),
    ("math_hash_dct", "Use DCT encoding"),
)


def score_index(report):
    return {(row["method"], row["metric"]): row for row in report["results"]}


def score_interval(row):
    return {key: row[key] for key in ("estimate", "ci_lower", "ci_upper")}


def export_test(run):
    path = run / "mrr_ci_no_colour_inversion.json"
    report, source = read_bootstrap_report(path)
    weighted = score_index(report)
    with (run / "aggregate_mrr.csv").open(encoding="utf-8", newline="") as stream:
        unweighted = {row["algorithm"]: row for row in csv.DictReader(stream)}
    return {
        "dataset": source["dataset"],
        "split": source["split"],
        "label": DATASET_NAMES[source["dataset"]],
        "source_report": path.relative_to(REPO_ROOT).as_posix(),
        "algorithms": [
            {
                "id": method,
                "label": label,
                "detail": detail,
                "metrics": {
                    metric: {
                        "weighted": score_interval(weighted[method, f"weighted {metric}"]),
                        "unweighted": float(unweighted[method][metric]),
                    }
                    for metric in METRICS
                },
            }
            for method, label, detail in ALGORITHMS
        ],
    }


def export_ablation(run, split):
    path = run / "mrr_ci_no_colour_inversion.json"
    report, source = read_bootstrap_report(path, split=split)
    scores = score_index(report)
    pairs = {(row["method_a"], row["method_b"], row["metric"]): row for row in report["paired_differences"]}
    return {
        "dataset": source["dataset"],
        "split": source["split"],
        "label": DATASET_NAMES[source["dataset"]].capitalize(),
        "source_report": path.relative_to(REPO_ROOT).as_posix(),
        "variants": [
            {
                "id": method,
                "label": label,
                "metrics": {
                    metric: {
                        "score": scores[method, f"weighted {metric}"]["estimate"],
                        "difference": None if method == REFERENCE else paired_interval(
                            pairs, REFERENCE, method, f"weighted {metric}",
                        ),
                    }
                    for metric in METRICS
                },
            }
            for method, label in ABLATIONS
        ],
    }


def export_pdq_categories(run):
    path = run / "metrics.json"
    report = json.loads(path.read_text(encoding="utf-8"))
    manifest = json.loads((run / "run_manifest.json").read_text(encoding="utf-8"))
    if report["dataset"] != "math" or report["split"] not in TEST_SPLITS or manifest["status"] != "complete":
        raise ValueError(f"{path}: expected a complete maths test run.")
    metrics = report["metrics_by_transform"]
    groups = manifest["transform_categories"]
    return {
        "split": report["split"],
        "source_report": path.relative_to(REPO_ROOT).as_posix(),
        "variants": [
            {
                "label": label,
                "categories": {
                    category: {
                        metric: mean(
                            metrics[method][transform][metric]
                            for transform in groups[category] if transform != "full_colour_inversion"
                        )
                        for metric in METRICS
                    }
                    for category in ("Geometric", "Photometric")
                },
            }
            for method, label in PDQ_VARIANTS
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    try:
        test = [export_test(run) for run in TEST_RUNS.values()]
        ablations = [export_ablation(VALIDATION_ABLATION_RUNS[dataset], "validation") for dataset in TEST_RUNS]
        test_ablations = [export_ablation(*TEST_ABLATION_RUNS[dataset]) for dataset in TEST_RUNS]
        datasets = [r["dataset"] for r in test]
        if set(datasets) != set(DATASET_NAMES) or any(
            [r["dataset"] for r in runs] != datasets for runs in (ablations, test_ablations)
        ):
            raise ValueError("Expected matching test and ablation reports for all three datasets.")
        data = {
            "test": test,
            "ablations": ablations,
            "test_ablations": test_ablations,
            "pdq_categories": export_pdq_categories(TEST_RUNS["math"]),
        }
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Cannot update overview tables: {error}\n")
    print(f"Updated {args.output}")


if __name__ == "__main__":
    main()
