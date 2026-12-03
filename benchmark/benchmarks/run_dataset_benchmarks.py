"""Run selected dataset splits, with optional resumable full-dataset hashing."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path


PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
import benchmark_runtime as runtime
DATASETS = (("math", "maths_split"), ("patents", "patents_split"), ("flickr", "mirflickr_split"))


def sha256(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def dataset_image_directory(dataset_root, split):
    split_directory = dataset_root / split
    nested_images = split_directory / "images"
    return nested_images if nested_images.is_dir() else split_directory


def dataset_split_image_ids(dataset_root, split, source_finder):
    """Read the whole split and check its size against the dataset's CSV."""
    directory = dataset_image_directory(dataset_root, split)
    image_ids = [image_id for image_id, _ in source_finder(str(directory), None)]
    split_csv = dataset_root / split / 'images.csv'
    metadata_csv = dataset_root / f'{split}_metadata' / 'images.csv'
    csv_path = next((path for path in (split_csv, metadata_csv) if path.is_file()), dataset_root / 'images.csv')
    if csv_path.is_file():
        with csv_path.open(encoding='utf-8-sig', newline='') as handle:
            declared = sum(row['split'] == split for row in csv.DictReader(handle))
        if len(image_ids) != declared:
            raise ValueError(f'Expected {declared} {split} images from {csv_path}, got {len(image_ids)}: {directory}')
    if not image_ids:
        raise ValueError(f'No {split} images: {directory}')
    return image_ids


def run_resumable_datasets(args, output, workers, *, entrypoint=None, after_run=None):
    from benchmarks import run_full_dataset_benchmark as full

    algorithms = list(args.algorithms) if args.algorithms is not None else list(full.benchmark.HASH_FUNCTIONS)
    transforms = list(full.benchmark.transformation_names(args.transform_suite))
    entrypoint = entrypoint or PROJECT / 'benchmarks' / 'run_full_dataset_benchmark.py'
    config = {
        'runner_kind': 'resumable_full_dataset',
        'dataset_order': args.datasets, 'splits': args.splits,
        'data_root': str(args.data_root.resolve()),
        'algorithms': algorithms, 'transform_suite': args.transform_suite,
        'transformations': transforms, 'limit': args.limit,
    }
    if args.shared_preprocessing:
        config['shared_preprocessing'] = True
    output.mkdir(parents=True, exist_ok=True)
    manifest_path = output / 'run_manifest.json'
    with full.output_lock(output):
        if manifest_path.exists():
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
            if any(manifest.get(key) != value for key, value in config.items()):
                raise ValueError('Dataset run configuration changed. Use the original arguments or a new --output.')
        else:
            manifest = {
                **config, 'split': args.splits[0] if len(args.splits) == 1 else None,
                'python': sys.executable, 'entrypoint': str(entrypoint),
                'entrypoint_sha256': sha256(entrypoint),
                'source_sha256': full.source_digest(),
                'distance': {method: full.distance_name(method) for method in algorithms},
                'tie_policy': 'worst', 'transform_categories': full.TRANSFORM_CATEGORIES,
                'outputs': [],
            }
        manifest.update(status='running', workers=workers)
        full.write_json(manifest_path, manifest)
        folders = dict(DATASETS)
        runs = [(split, name, folders[name]) for split in args.splits for name in args.datasets]
        try:
            for sequence, (split, name, folder) in enumerate(runs, 1):
                directory = dataset_image_directory(args.data_root / folder, split).resolve()
                inventory = full.discover(directory, args.limit)
                prefix = f'{sequence:02d}_{name}_{split}'
                run_output = output / prefix
                command = [sys.executable, '-u', str(entrypoint),
                           '--directory', str(directory), '--output', str(run_output),
                           '--dataset', name, '--split', split,
                           '--transform-suite', args.transform_suite, '--workers', str(workers)]
                command.extend(runtime.execution_arguments(args))
                command.extend(['--algorithms', *algorithms])
                if args.limit is not None:
                    command.extend(['--limit', str(args.limit)])
                print(f'Starting {name} {split}: {len(inventory)} images; {workers} workers', flush=True)
                start = time.perf_counter()
                result = subprocess.run(command, cwd=PROJECT, env=dict(os.environ, PYTHONUTF8='1'))
                if result.returncode:
                    raise RuntimeError(f'{name} {split} failed with code {result.returncode}; inspect {run_output / "progress.log"}')
                child = json.loads((run_output / 'run_manifest.json').read_text(encoding='utf-8'))
                expected_rows = len(inventory) * len(transforms) * len(algorithms)
                if (child['status'] != 'complete' or child['images'] != inventory
                        or child['config']['algorithms'] != algorithms
                        or child['config']['transformations'] != transforms
                        or child['csv_rows'] != expected_rows):
                    raise ValueError(f'Incomplete or unexpected results for {name} {split}')
                record = {
                    'dataset': name, 'split': split, 'input_directory': str(directory),
                    'command': command, 'images': len(inventory),
                    'transforms_per_image': len(transforms), 'csv_rows': child['csv_rows'],
                    'total_runtime_seconds': sum(session.get('elapsed_seconds', 0) for session in child['sessions']),
                    'subprocess_wall_seconds': time.perf_counter() - start,
                    'csv_sha256': sha256(run_output / 'hash_results.csv'),
                    **{key: f'{prefix}/{filename}' for key, filename in {
                        'summary': 'summary.txt', 'metrics_summary': 'metrics_summary.txt',
                        'timings': 'timings.txt', 'csv': 'hash_results.csv',
                        'manifest': 'run_manifest.json', 'progress': 'progress.log',
                    }.items()},
                }
                manifest['outputs'] = [item for item in manifest['outputs']
                                       if (item['dataset'], item['split']) != (name, split)]
                manifest['outputs'].append(record)
                full.write_json(manifest_path, manifest)
                print(f'Finished {name} {split}: {expected_rows} rows; {run_output}', flush=True)
                if after_run is not None:
                    after_run(run_output)
        except (Exception, KeyboardInterrupt):
            manifest['status'] = 'stopped'
            full.write_json(manifest_path, manifest)
            raise
        manifest['status'] = 'complete'
        full.write_json(manifest_path, manifest)
    print(f'All datasets complete: {output}', flush=True)


def main(argv=None, *, resumable_entrypoint=None, after_run=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--datasets", nargs="+", choices=tuple(name for name, _ in DATASETS), default=[name for name, _ in DATASETS], help="Datasets to run in the given order")
    parser.add_argument("--splits", nargs="+", choices=("test", "test_alt", "validation", "train"), default=["test"], help="Splits to run in the given order; test_alt requires --datasets math")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--data-root", type=Path, default=PROJECT.parent / 'datasets', help="Root containing the dataset split folders")
    parser.add_argument("--resumable", action="store_true", help="Use the full-dataset runner with persistent checkpoints and no default image limit")
    parser.add_argument("--algorithms", nargs="+", help="Run only the selected hash methods; also enables the resumable runner")
    parser.add_argument("--transform-suite", choices=("standard", "photo-stress", "overlays", "all"), default="standard")
    parser.add_argument("--workers", type=int, help="Image workers per run (defaults to main.WORKERS)")
    runtime.add_execution_arguments(parser, backend_default=None)
    parser.add_argument("--limit", type=int, help="Maximum images per dataset; defaults to each complete split")
    parser.add_argument("--entrypoint", type=Path, help="Optional benchmark entrypoint instead of main.py")
    parser.add_argument("--worker-budget-file", type=Path, help="Optional increasing worker quota JSON for an adaptive entrypoint")
    parser.add_argument("--worker-history-file", type=Path, help="Optional adaptive worker quota history JSON")
    args = parser.parse_args(argv)
    runtime.validate_execution_arguments(parser, args)
    if len(set(args.splits)) != len(args.splits):
        parser.error("Each split may be requested only once")
    if len(set(args.datasets)) != len(args.datasets):
        parser.error("Each dataset may be requested only once")
    if 'test_alt' in args.splits and args.datasets != ['math']:
        parser.error("test_alt is available only for --datasets math")
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be greater than zero")
    output = (args.output or PROJECT / "benchmarks" / "results" / f"datasets_{'_'.join(args.splits)}_{datetime.now():%Y%m%d_%H%M%S}").resolve()
    sys.path.insert(0, str(PROJECT))
    import main as benchmark
    from benchmark_distances import distance_name
    from benchmark_metrics import TRANSFORM_CATEGORIES
    transforms = benchmark.transformation_names(args.transform_suite)
    workers = args.workers if args.workers is not None else benchmark.WORKERS
    if workers < 1:
        parser.error("--workers must be greater than zero")
    if (args.worker_budget_file is None) != (args.worker_history_file is None):
        parser.error("--worker-budget-file and --worker-history-file must be supplied together")
    execution_flags = {'--hash-backend', '--memory-budget-mb', '--max-pending', '--checkpoint-every',
                       '--checkpoint-seconds', '--shared-preprocessing'}
    provided = sys.argv[1:] if argv is None else argv
    execution_requested = (any(argument.split('=', 1)[0] in execution_flags for argument in provided)
                           or args.hash_backend is not None or args.memory_budget_mb is not None
                           or args.max_pending is not None or args.shared_preprocessing
                           or args.checkpoint_every != 32
                           or args.checkpoint_seconds != 5)
    if args.resumable or args.algorithms is not None or execution_requested:
        from benchmarks import run_full_dataset_benchmark as full
        if args.algorithms is not None:
            unknown = set(args.algorithms) - full.HASH_FUNCTIONS.keys()
            if unknown:
                parser.error(f"Unknown algorithms: {', '.join(sorted(unknown))}. Choose from: {', '.join(full.HASH_FUNCTIONS)}")
            if len(set(args.algorithms)) != len(args.algorithms):
                parser.error("Each algorithm may be selected once")
            if full.MATH_256 in args.algorithms and 'math_hash' not in args.algorithms:
                parser.error("math_hash_256 shares the current math_hash pipeline; include math_hash too")
        if args.entrypoint is not None or args.worker_budget_file is not None:
            parser.error("The resumable runner cannot be combined with --entrypoint or worker budget files")
        if args.limit is not None and args.limit < 2:
            parser.error("The resumable runner needs --limit of at least two")
        run_resumable_datasets(args, output, workers, entrypoint=resumable_entrypoint, after_run=after_run)
        return
    inventories = {
        (name, split): dataset_split_image_ids(args.data_root / folder, split, benchmark.image_sources_from_directory)
        for split in args.splits for name, folder in DATASETS if name in args.datasets
    }
    limit = args.limit if args.limit is not None else max(map(len, inventories.values()))
    output.mkdir(parents=True, exist_ok=False)

    manifest = {
        "python": sys.executable,
        "dataset_order": args.datasets,
        "split": args.splits[0] if len(args.splits) == 1 else None,
        "splits": args.splits,
        "algorithms": list(benchmark.HASH_FUNCTIONS),
        "distance": {m: distance_name(m) for m in benchmark.HASH_FUNCTIONS},
        "tie_policy": "worst",
        "zero_signature_policy": "d(0,0)=0; d(0,nonzero)=1",
        "transform_categories": TRANSFORM_CATEGORIES,
        "bootstrap_data": "Per-output CSV contains a complete image_id x transform x hash_function rank grid. Pair methods by image_id within each dataset and split; exclude original for weighted scores.",
        "workers": workers,
        "limit": limit,
        "transform_suite": args.transform_suite,
        "transformations": transforms,
        "math_hash_arop_bins": {"M": benchmark.M, "N": benchmark.N, "O": benchmark.O},
        "entrypoint": str(args.entrypoint.resolve()) if args.entrypoint else str(PROJECT / "main.py"),
        "entrypoint_sha256": sha256(args.entrypoint.resolve() if args.entrypoint else PROJECT / "main.py"),
        "source_sha256": {p.relative_to(PROJECT).as_posix(): sha256(p) for p in sorted(PROJECT.rglob("*.py")) if ".venv" not in p.parts and "__pycache__" not in p.parts and "results" not in p.parts},
        "outputs": [],
    }
    manifest_path = output / "run_manifest.json"

    def save_manifest():
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    save_manifest()
    runs = [(split, name, folder) for split in args.splits for name, folder in DATASETS if name in args.datasets]
    for sequence, (split, name, folder) in enumerate(runs, 1):
        directory = dataset_image_directory(args.data_root / folder, split)
        expected_ids = inventories[name, split][:limit]
        prefix = f"{sequence:02d}_{name}_{split}"
        stdout_path = output / f"{prefix}.stdout.log"
        stderr_path = output / f"{prefix}.stderr.log"
        csv_path = output / f"{prefix}_hash_results.csv"
        summary_path = output / f"{prefix}_summary.txt"
        metrics_path = output / f"{prefix}_metrics_summary.txt"
        timings_path = output / f"{prefix}_timings.txt"
        command = [sys.executable, "-u", str(args.entrypoint.resolve() if args.entrypoint else PROJECT / "main.py")]
        if args.worker_budget_file is not None:
            command.extend(["--budget-file", str(args.worker_budget_file.resolve()),
                            "--history-file", str(args.worker_history_file.resolve())])
        command.extend(["--directory", str(directory),
                   "--transform-suite", args.transform_suite, "--limit", str(limit),
                   "--workers", str(workers), "--results-output", str(csv_path)])
        environment = dict(os.environ, PYTHONUTF8="1")
        print(f"Starting {name} {split}: {len(expected_ids)} images; {workers} workers", flush=True)
        start = time.perf_counter()
        with stdout_path.open("w", encoding="utf-8") as stdout, stderr_path.open("w", encoding="utf-8") as stderr:
            result = subprocess.run(command, cwd=PROJECT, env=environment, stdout=stdout, stderr=stderr)
        elapsed = time.perf_counter() - start
        if result.returncode:
            raise RuntimeError(f"{name} failed with code {result.returncode}; inspect {stderr_path}")
        text = stdout_path.read_text(encoding="utf-8")
        match = re.search(r"^Results saved to .*?^Total runtime: ([0-9.]+)s\s*$", text, re.MULTILINE | re.DOTALL)
        if not match:
            raise ValueError(f"Could not find complete final summary for {name}")
        summary_match = re.search(r"^Summary\s*\n(?P<summary>.*?)\nTiming\s*\n(?P<timings>.*)\Z", text, re.MULTILINE | re.DOTALL)
        if not summary_match:
            raise ValueError(f"Could not split summary and timings for {name}")
        summary_text = summary_match.group("summary").strip() + "\n"
        timing_start = text.find("Original pass:")
        if timing_start < 0:
            raise ValueError(f"Could not find original pass timing for {name}")
        timings_text = (
            text[timing_start:text.find("\nSummary", timing_start)].strip()
            + "\n\nTiming\n"
            + summary_match.group("timings").strip()
            + "\n"
        )
        summary_path.write_text(text[timing_start:].strip() + "\n", encoding="utf-8")
        metrics_path.write_text("Summary\n" + summary_text, encoding="utf-8")
        timings_path.write_text(timings_text, encoding="utf-8")
        with csv_path.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        algorithms = set(benchmark.HASH_FUNCTIONS)
        if {row["hash_function"] for row in rows} != algorithms:
            raise ValueError(f"Unexpected algorithms in {name} results")
        if {row["image_id"] for row in rows} != set(expected_ids):
            raise ValueError(f"Missing or unexpected images in {name} results")
        counts = Counter((row["hash_function"], row["image_id"]) for row in rows)
        query_counts = Counter((row["hash_function"], row["image_id"], row["transform"]) for row in rows)
        if (len(counts) != len(algorithms) * len(expected_ids)
                or set(counts.values()) != {len(transforms)}
                or {row["transform"] for row in rows} != set(transforms)
                or set(query_counts.values()) != {1}):
            raise ValueError(f"Incomplete transformations in {name} results")
        manifest["outputs"].append({
            "dataset": name,
            "split": split,
            "input_directory": str(directory),
            "command": command,
            "entrypoint": str(args.entrypoint.resolve() if args.entrypoint else PROJECT / "main.py"),
            "entrypoint_sha256": sha256(args.entrypoint.resolve() if args.entrypoint else PROJECT / "main.py"),
            "worker_capacity": workers,
            "images": len(expected_ids),
            "transforms_per_image": len(transforms),
            "csv_rows": len(rows),
            "total_runtime_seconds": float(match.group(1)),
            "subprocess_wall_seconds": elapsed,
            "summary": summary_path.name,
            "metrics_summary": metrics_path.name,
            "timings": timings_path.name,
            "csv": csv_path.name,
            "stdout": stdout_path.name,
            "stderr": stderr_path.name,
            "csv_sha256": sha256(csv_path),
        })
        if args.worker_history_file is not None:
            history_path = args.worker_history_file.resolve()
            manifest["outputs"][-1]["worker_history"] = str(history_path)
            manifest["outputs"][-1]["worker_history_sha256"] = sha256(history_path)
            manifest["outputs"][-1]["worker_quota_history"] = json.loads(history_path.read_text(encoding="utf-8"))
        save_manifest()
        print(f"Finished {name} {split}: {len(rows)} rows; Total runtime: {match.group(1)}s; {summary_path}", flush=True)
    print(f"All datasets complete: {output}", flush=True)


if __name__ == "__main__":
    main()
