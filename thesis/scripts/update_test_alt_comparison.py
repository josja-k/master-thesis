import argparse
import json
from pathlib import Path

from update_results_table import ALGORITHMS, METRICS, REPO_ROOT, TEST_RUNS, THESIS_ROOT


DEFAULT_INPUT = TEST_RUNS["math"].parent / "comparison.json"
DEFAULT_OUTPUT = THESIS_ROOT / "contents" / "results" / "assets" / "test_alt_comparison.json"
FIELDS = (
    "original", "test_alt", "difference",
    "original_ci_lower", "original_ci_upper",
    "alt_ci_lower", "alt_ci_upper",
    "difference_ci_lower", "difference_ci_upper",
)


def export(report, source):
    settings = report["settings"]
    if not settings.get("original_thesis_estimates_and_intervals_reproduced"):
        raise ValueError(f"{source}: the original intervals were not reproduced.")
    overall = {(row["method"], row["metric"]): row for row in report["overall"]}
    return {
        "source_report": source.relative_to(REPO_ROOT).as_posix(),
        "images_per_split": settings["source_images_per_split"],
        "resamples": settings["resamples"],
        "confidence": settings["confidence"],
        "algorithms": [
            {
                "id": method,
                "label": label,
                "detail": detail,
                "metrics": {
                    metric: {field: overall[method, f"weighted {metric}"][field] for field in FIELDS}
                    for metric in METRICS
                },
            }
            for method, label, detail in ALGORITHMS
        ],
        "books": {
            "original": report["original_books"],
            "test_alt": report["alternative_books"],
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    try:
        source = args.input.resolve()
        data = export(json.loads(source.read_text(encoding="utf-8")), source)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Cannot update test_alt comparison: {error}\n")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Updated {args.output}")


if __name__ == "__main__":
    main()
