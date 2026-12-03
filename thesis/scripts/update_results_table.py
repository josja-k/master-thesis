"""Export per-transformation thesis tables from completed benchmark runs."""

import argparse
import json
import math
from pathlib import Path


THESIS_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = THESIS_ROOT.parent
RESULTS_ROOT = (
    REPO_ROOT / "results" / "noblur-benchmark-test"
)
TEST_RUNS = {
    "math": REPO_ROOT / "results" / "noblur-benchmark-test-alt" / "01_math_test_alt",
    "flickr": RESULTS_ROOT / "01_flickr_test",
    "patents": RESULTS_ROOT / "03_patents_test",
}
DEFAULT_RUNS = tuple(TEST_RUNS.values())
ORIGINAL_MATH_TEST_RUN = RESULTS_ROOT / "02_math_test"
TEST_SPLITS = ("test", "test_alt")
DEFAULT_OUTPUT = THESIS_ROOT / "contents" / "results" / "assets" / "transformation_metrics.json"
METRICS = ("MRR", "Recall@5")
RANK_METRICS = ("mean first-TP rank", "median first-TP rank")
HAMMING_METRIC = "mean normalized Hamming distance"
TRANSFORMATION_METRICS = (
    "MRR", "Recall@1", "Recall@5", *RANK_METRICS,
    "TPR@FPR=0.01", "TPR@FPR=0.001", HAMMING_METRIC,
)
ALGORITHMS = (
    ("math_hash", "MathHash", "432 bit, no extraction blur"),
    ("math_hash_blur", "MathHash", "432 bit, with extraction blur"),
    ("math_hash_256", "MathHash", "256 bit, no extraction blur"),
    ("math_hash_aligned", "MathHash", "432 bit, aligned, with extraction blur"),
    ("ahash", "aHash", ""),
    ("dhash", "dHash", ""),
    ("phash", "pHash", ""),
    ("pdq", "PDQ", ""),
    ("PDQ_aligned", "PDQ", "MathHash, alignment"),
    ("PDQ_vishash_aligned", "PDQ", "VisHash, crop"),
    ("vishash", "VisHash", ""),
)
DATASET_NAMES = {"math": "maths", "flickr": "photographs", "patents": "design patents"}


def read_bootstrap_report(path: Path, *, split: str | tuple[str, ...] = TEST_SPLITS) -> tuple[dict, dict]:
    report = json.loads(path.read_text(encoding="utf-8"))
    settings = report["settings"]
    source, = report["inputs"]
    splits = (split,) if isinstance(split, str) else split
    if (
        source["split"] not in splits
        or settings["weighting"] != "category"
        or settings["confidence"] != 0.95
        or settings["include_original"] is not False
        or settings["exclude_transformations"] != ["full_colour_inversion"]
    ):
        raise ValueError(f"{path}: expected category-weighted 95% {'/'.join(splits)} intervals excluding inversion and originals.")
    return report, source


def paired_interval(pairs, method_a, method_b, metric):
    """Return the saved paired interval in the requested A-minus-B direction."""
    direct = pairs.get((method_a, method_b, metric))
    if direct is not None:
        return {"estimate": direct["difference"], "ci_lower": direct["ci_lower"], "ci_upper": direct["ci_upper"]}
    reverse = pairs[method_b, method_a, metric]
    return {"estimate": -reverse["difference"], "ci_lower": -reverse["ci_upper"], "ci_upper": -reverse["ci_lower"]}


def export_table(run_directory: Path) -> dict:
    metrics = json.loads((run_directory / "metrics.json").read_text(encoding="utf-8"))
    manifest = json.loads((run_directory / "run_manifest.json").read_text(encoding="utf-8"))
    if manifest["status"] != "complete":
        raise ValueError("The benchmark run is not complete.")
    definitions = manifest.get("algorithm_definitions", {})
    for algorithm, bits, normalization, blur in (
        ("math_hash", 432, "unaligned", False),
        ("math_hash_blur", 432, "unaligned", True),
        ("math_hash_256", 256, "unaligned", False),
        ("math_hash_aligned", 432, "foreground_crop_and_center", True),
    ):
        definition = definitions.get(algorithm, {})
        if (
            definition.get("hash_bits") != bits
            or {"full_frame": "unaligned"}.get(definition.get("normalization"), definition.get("normalization")) != normalization
            or definition.get("extraction_blur") is not blur
        ):
            raise ValueError(f"{algorithm} is missing or mislabeled in the no-blur benchmark manifest.")
    dataset, split = metrics["dataset"], metrics["split"]
    if (dataset, split) != (manifest["dataset"], manifest["split"]):
        raise ValueError("Dataset or split differs between metrics and manifest.")
    image_count = len(manifest["images"])
    if image_count == 0:
        raise ValueError("The benchmark run contains no images.")

    # Follow the category order used by the methodology, with the baseline last.
    transforms = [
        transform
        for category in manifest["transform_categories"].values()
        for transform in category
    ]
    expected = manifest["config"]["transformations"]
    if len(transforms) != len(set(transforms)) or set(transforms) != set(expected):
        raise ValueError("Transformation categories do not match the run configuration.")
    categories = {
        transform: category
        for category, names in manifest["transform_categories"].items()
        for transform in names
    }
    by_algorithm = metrics["metrics_by_transform"]
    for algorithm, _, _ in ALGORITHMS:
        if algorithm not in by_algorithm:
            raise ValueError(f"Required thesis algorithm is missing: {algorithm}")
        if set(by_algorithm[algorithm]) != set(transforms):
            raise ValueError(f"Transformations are incomplete for {algorithm}.")

    rows = []
    for transform in transforms:
        reported = {}
        for metric in TRANSFORMATION_METRICS:
            minimum, maximum = (1, image_count) if metric in RANK_METRICS else (0, 1)
            values = []
            for algorithm, _, _ in ALGORITHMS:
                if metric == HAMMING_METRIC and metrics["distance"][algorithm] != "hamming":
                    values.append(None)
                    continue
                value = by_algorithm[algorithm][transform][metric]
                if (
                    isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(value) or not minimum <= value <= maximum
                ):
                    raise ValueError(f"Invalid {metric} for {algorithm} on {transform}.")
                values.append(value)
            reported[metric] = values
        # Retain full precision; formatting and winner selection happen in Typst.
        rows.append({"transformation": transform, "category": categories[transform], "metrics": reported})

    try:
        source = run_directory.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        source = run_directory.as_posix()
    return {
        "source_run": source,
        "dataset": dataset,
        "dataset_name": DATASET_NAMES.get(dataset, dataset),
        "split": split,
        "image_count": image_count,
        "transformation_count": sum(name != "original" for name in transforms),
        "includes_original": "original" in transforms,
        "metrics": list(TRANSFORMATION_METRICS),
        "algorithms": [
            {"id": algorithm, "label": label, "detail": detail}
            for algorithm, label, detail in ALGORITHMS
        ],
        "rows": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "run_directories", nargs="*", type=Path,
        help="Benchmark runs to include (default: all three test sets). The first is used in Results.",
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Output JSON path.")
    args = parser.parse_args()
    try:
        runs = {}
        for directory in args.run_directories or DEFAULT_RUNS:
            data = export_table(directory.resolve())
            key = f"{data['dataset']}_{data['split']}"
            if key in runs:
                raise ValueError(f"Duplicate dataset and split: {key}")
            runs[key] = data
        catalog = {"primary": next(iter(runs)), "runs": runs}
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Cannot update results table: {error}\n")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(catalog, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Updated {args.output}; primary table: {catalog['primary']}")
    for key, data in runs.items():
        print(f"  {key}: {data['image_count']} images, {len(data['rows'])} rows, {len(data['metrics'])} metrics")


if __name__ == "__main__":
    main()
