"""Export the PDQ comparison from the saved no-blur test bootstrap reports."""

import argparse
import json
from pathlib import Path

from update_results_table import (
    DATASET_NAMES, DEFAULT_RUNS, METRICS, REPO_ROOT, THESIS_ROOT, paired_interval, read_bootstrap_report,
)


DEFAULT_OUTPUT = THESIS_ROOT / "contents" / "results" / "assets" / "pdq_metrics.json"
BASELINE = "pdq"
VARIANTS = (
    (BASELINE, "Plain PDQ"),
    ("PDQ_aligned", "MathHash alignment"),
    ("PDQ_vishash_aligned", "VisHash crop"),
)


def export_run(run: Path) -> dict:
    path = run / "mrr_ci_no_colour_inversion.json"
    report, source = read_bootstrap_report(path)
    scores = {(row["method"], row["metric"]): row for row in report["results"]}
    pairs = {(row["method_a"], row["method_b"], row["metric"]): row for row in report["paired_differences"]}
    variants = []
    for method, label in VARIANTS:
        metrics = {}
        for metric in METRICS:
            key = f"weighted {metric}"
            score = scores[method, key]
            difference = None if method == BASELINE else paired_interval(pairs, method, BASELINE, key)
            metrics[metric] = {
                "score": {field: score[field] for field in ("estimate", "ci_lower", "ci_upper")},
                "difference": difference,
            }
        variants.append({"id": method, "label": label, "metrics": metrics})

    return {
        "dataset": source["dataset"],
        "split": source["split"],
        "label": DATASET_NAMES[source["dataset"]].capitalize(),
        "source_report": path.relative_to(REPO_ROOT).as_posix(),
        "variants": variants,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    try:
        runs = [export_run(run) for run in DEFAULT_RUNS]
        if {run["dataset"] for run in runs} != set(DATASET_NAMES):
            raise ValueError("Expected one report for each test dataset.")
        data = json.dumps({"runs": runs}, indent=2, allow_nan=False) + "\n"
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(data, encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Cannot update PDQ table: {error}\n")
    print(f"Updated {args.output}")


if __name__ == "__main__":
    main()
