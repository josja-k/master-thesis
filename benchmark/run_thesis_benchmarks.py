"""Configure and run the thesis benchmarks, ablations, and confidence intervals."""

import argparse
from contextlib import contextmanager
from dataclasses import asdict, replace
from pathlib import Path
import subprocess
import sys

from benchmarks import run_dataset_benchmarks as datasets
from benchmarks import run_full_dataset_benchmark as full
from hashes.math_hash_ablations import ABLATION_HASH_FUNCTIONS


ENTRYPOINT = Path(__file__).resolve()
PROJECT = ENTRYPOINT.parent
REFERENCE = ABLATION_HASH_FUNCTIONS["math_hash_no_extraction_blur"]
ABLATIONS = {
    name: replace(variant, foreground_alignment=False, extraction_blur=False)
    for name, variant in ABLATION_HASH_FUNCTIONS.items()
    if name not in {"math_hash_no_alignment", "math_hash_no_extraction_blur"}
}
ABLATIONS["math_hash_no_blur_aligned"] = REFERENCE
MAIN_METHODS = (
    "math_hash", "math_hash_blur", "math_hash_256", "math_hash_aligned", "ahash",
    "dhash", "phash", "pdq", "PDQ_aligned", "PDQ_vishash_aligned", "vishash",
)
STAGES = {
    "ablation-validation": ("validation",),
    "benchmark-test": ("test",),
    "benchmark-test-alt": ("test_alt",),
    "ablation-test": ("test",),
    "ablation-test-alt": ("test_alt",),
    "benchmark-validation-train": ("validation", "train"),
}


def configurations(methods):
    return {
        name: {"reference_algorithm": "math_hash", **asdict(variant)}
        for name, variant in ABLATIONS.items() if name in methods
    }


@contextmanager
def no_blur_registry():
    benchmark = full.benchmark
    functions, definitions = full.HASH_FUNCTIONS, benchmark.HASH_DEFINITIONS
    source_files, ablation_configurations = full.source_files, full.ablation_configurations
    try:
        full.HASH_FUNCTIONS = {
            **functions, **ABLATIONS,
            "math_hash": replace(REFERENCE, foreground_alignment=False),
            "math_hash_blur": functions["math_hash"],
        }
        benchmark.HASH_DEFINITIONS = {
            **definitions,
            "math_hash": {**definitions["math_hash"], "extraction_blur": False},
            "math_hash_blur": {**definitions["math_hash"], "extraction_blur": True},
            "math_hash_256": {**definitions["math_hash_256"], "extraction_blur": False},
            "math_hash_aligned": {**definitions["math_hash_aligned"], "extraction_blur": True},
            **{
                name: {
                    "hash_bits": len(variant.branches) * variant.branch_bits,
                    "normalization": "foreground_crop_and_center" if variant.foreground_alignment else "unaligned",
                    "foreground_whitening": True,
                    "extraction_blur": False,
                }
                for name, variant in ABLATIONS.items()
            },
        }
        full.ablation_configurations = configurations
        extra_sources = {ENTRYPOINT, Path(datasets.__file__).resolve()}
        full.source_files = lambda: sorted(set(source_files()) | extra_sources)
        yield
    finally:
        full.HASH_FUNCTIONS, benchmark.HASH_DEFINITIONS = functions, definitions
        full.source_files, full.ablation_configurations = source_files, ablation_configurations


def report(run_output):
    subprocess.run(
        [sys.executable, "-u", str(PROJECT / "benchmarks" / "mrr_confidence_intervals.py"),
         str(run_output), "--resamples", "10000", "--confidence", "0.95", "--seed", "42",
         "--exclude-transformations", "full_colour_inversion",
         "--output-prefix", str(run_output / "mrr_ci_no_colour_inversion")],
        check=True,
    )


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    with no_blur_registry():
        # The resumable dataset runner starts this entrypoint for each child.
        if argv and argv[0] == "--directory":
            full.main(argv)
            return

        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("stage", choices=STAGES)
        parser.add_argument("--workers", type=int, default=4)
        parser.add_argument("--data-root", type=Path, default=PROJECT.parent / "datasets")
        parser.add_argument("--output", type=Path)
        parser.add_argument("--limit", type=int, help="Pilot image limit per dataset/split")
        args = parser.parse_args(argv)
        output = args.output or PROJECT.parent / "results" / f"noblur-{args.stage}"
        ablation = args.stage.startswith("ablation-")
        methods = ("math_hash", "math_hash_blur", *ABLATIONS) if ablation else MAIN_METHODS
        selected_datasets = ("math",) if args.stage.endswith("-test-alt") else ("flickr", "math", "patents")
        arguments = [
            "--resumable", "--datasets", *selected_datasets,
            "--splits", *STAGES[args.stage], "--transform-suite", "all",
            "--algorithms", *methods, "--hash-backend", "auto", "--workers", str(args.workers),
            "--data-root", str(args.data_root), "--output", str(output),
        ]
        if not ablation:
            arguments.append("--shared-preprocessing")
        if args.limit is not None:
            arguments.extend(["--limit", str(args.limit)])
        datasets.main(arguments, resumable_entrypoint=ENTRYPOINT, after_run=report)


if __name__ == "__main__":
    main()
