"""Calculate source-image bootstrap intervals from archived benchmark ranks.

Example, from mathematical-diagram-perceptual-hashing:
    .venv/Scripts/python.exe benchmarks/mrr_confidence_intervals.py benchmarks/results/all_validation

Category-weighted MRR and Recall@5 exclude original queries. Images are
resampled with replacement, retaining all their transformations and methods.
The reference set and transformation suite remain fixed. Inputs may be a suite root
or one completed full-dataset run.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import sys
from itertools import combinations
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from benchmark_metrics import TRANSFORM_CATEGORIES


def load_rank_grid(path, methods, transformations, expected_images, *,
                   image_ids=None, dataset=None, split=None, categories=None):
    """Validate exact source/method/transform pairing before calculating scores."""
    rows = {}
    expected_methods = set(methods)
    expected_transforms = set(transformations)
    if len(expected_methods) != len(methods) or len(expected_transforms) != len(transformations):
        raise ValueError("Manifest contains duplicate methods or transformations")
    if not methods or not transformations or expected_images < 2:
        raise ValueError("Need methods, transformations, and at least two source images")
    category_map = category_mapping(categories) if categories is not None else None
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"hash_function", "image_id", "transform", "rank"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError(f"{path}: missing required CSV columns")
        for row in reader:
            method, image, transform = row["hash_function"], row["image_id"], row["transform"]
            if method not in expected_methods or transform not in expected_transforms or not image:
                raise ValueError(f"{path}: unexpected method, transformation, or empty image ID")
            for field, expected in (("dataset", dataset), ("split", split)):
                if expected is not None and field in row and row[field] != expected:
                    raise ValueError(f"{path}: unexpected {field}")
            if category_map is not None and "category" in row and row["category"] != category_map.get(transform):
                raise ValueError(f"{path}: category disagrees with manifest for {transform}")
            rank = int(row["rank"])
            if not 1 <= rank <= expected_images:
                raise ValueError(f"{path}: rank {rank} outside reference set size {expected_images}")
            key = (image, transform, method)
            if key in rows:
                raise ValueError(f"{path}: duplicate result {key}")
            rows[key] = rank
    images = sorted({key[0] for key in rows})
    expected_rows = expected_images * len(methods) * len(transformations)
    if len(images) != expected_images or len(rows) != expected_rows:
        raise ValueError(f"{path}: incomplete grid, found {len(images)} images and {len(rows)} rows; "
                         f"expected {expected_images} images and {expected_rows} rows")
    if image_ids is not None and (len(image_ids) != expected_images or set(images) != set(image_ids)):
        raise ValueError(f"{path}: source IDs disagree with manifest")
    grid = np.array([[[rows[image, transform, method] for method in methods]
                      for transform in transformations] for image in images], dtype=np.int64)
    return grid, images


def load_image_scores(path, methods, transformations, expected_images, include_original=False):
    """Legacy helper: average reciprocal rank with equal transformation weights."""
    ranks, images = load_rank_grid(path, methods, transformations, expected_images)
    selected = [name for name in transformations if include_original or name != "original"]
    if not selected:
        raise ValueError(f"{path}: no transformations selected")
    reciprocal_ranks = 1.0 / ranks[:, [transformations.index(name) for name in selected]]
    return reciprocal_ranks.mean(axis=1), images, selected


def category_mapping(categories):
    mapping = {}
    for category, transforms in categories.items():
        for transform in transforms:
            if transform in mapping:
                raise ValueError(f"Transformation appears in multiple categories: {transform}")
            mapping[transform] = category
    return mapping


def image_metrics(ranks, transformations, categories, weighting="category", include_original=False,
                  exclude_transformations=()):
    """Return image x method x metric scores and selected transformation weights."""
    if weighting == "category" and include_original:
        raise ValueError("Category-weighted metrics always exclude original queries")
    excluded = set(exclude_transformations)
    if len(excluded) != len(exclude_transformations):
        raise ValueError("Excluded transformations must not contain duplicates")
    unknown = excluded - set(transformations)
    if unknown:
        raise ValueError(f"Excluded transformations not in saved suite: {', '.join(sorted(unknown))}")
    selected = [i for i, name in enumerate(transformations)
                if name not in excluded and (include_original or name != "original")]
    if not selected:
        raise ValueError("No transformations selected")
    names = [transformations[i] for i in selected]
    if weighting == "category":
        mapping = category_mapping(categories)
        if any(name not in mapping or mapping[name] == "Original" for name in names):
            raise ValueError("Every non-original transformation needs a non-original category")
        groups = {mapping[name] for name in names}
        weights = np.array([1.0 / (len(groups) * sum(mapping[t] == mapping[name] for t in names))
                            for name in names])
    elif weighting == "transformation":
        weights = np.full(len(names), 1.0 / len(names))
    else:
        raise ValueError(f"Unknown weighting: {weighting}")
    selected_ranks = ranks[:, selected]
    values = np.stack((1.0 / selected_ranks, selected_ranks <= 5), axis=-1)
    scores = np.einsum("itmk,t->imk", values, weights)
    return scores, names, dict(zip(names, weights.tolist()))


def bootstrap_samples(image_scores, resamples=10_000, seed=42):
    """Draw source images once per replicate, shared by all methods and metrics."""
    image_scores = np.asarray(image_scores)
    if image_scores.ndim < 2 or len(image_scores) < 2 or not np.isfinite(image_scores).all():
        raise ValueError("At least two source images are required")
    if resamples < 2:
        raise ValueError("Use at least two resamples")
    rng = np.random.default_rng(seed)
    estimates = np.empty((resamples, *image_scores.shape[1:]))
    for start in range(0, resamples, 256):
        stop = min(start + 256, resamples)
        indices = rng.integers(0, len(image_scores), size=(stop - start, len(image_scores)))
        estimates[start:stop] = image_scores[indices].mean(axis=1)
    return estimates


def percentile_bounds(estimates, confidence):
    if not 0 < confidence < 1:
        raise ValueError("Confidence must be between 0 and 1")
    tail = (1 - confidence) / 2
    return np.quantile(estimates, [tail, 1 - tail], axis=0, method="linear")


def bootstrap_intervals(image_scores, resamples=10_000, confidence=0.95, seed=42):
    """Legacy helper with the same paired draws used by the weighted analysis."""
    estimates = bootstrap_samples(image_scores, resamples, seed)
    lower, upper = percentile_bounds(estimates, confidence)
    return image_scores.mean(axis=0), lower, upper


def summarize_bootstrap(scores, methods, metrics, *, resamples=10_000, confidence=0.95, seed=42):
    estimates = bootstrap_samples(scores, resamples, seed)
    point = scores.mean(axis=0)
    lower, upper = percentile_bounds(estimates, confidence)
    results, paired = [], []
    for index, method in enumerate(methods):
        for metric_index, metric in enumerate(metrics):
            results.append(dict(method=method, metric=metric, estimate=float(point[index, metric_index]),
                                ci_lower=float(lower[index, metric_index]), ci_upper=float(upper[index, metric_index])))
    for a, b in combinations(range(len(methods)), 2):
        # Differences use the very same bootstrap replicates, preserving covariance.
        low, high = percentile_bounds(estimates[:, a] - estimates[:, b], confidence)
        for metric_index, metric in enumerate(metrics):
            paired.append(dict(method_a=methods[a], method_b=methods[b], metric=metric,
                               difference=float(point[a, metric_index] - point[b, metric_index]),
                               ci_lower=float(low[metric_index]), ci_upper=float(high[metric_index])))
    return results, paired


def render_report(results, paired, settings):
    level = f"{settings['confidence'] * 100:g}%"
    lines = [
        "# Retrieval confidence intervals", "",
        f"Resamples: {settings['resamples']:,}; seed: {settings['seed']}; confidence: {level}; "
        f"weighting: {settings['weighting']}; original queries "
        + ("included" if settings['include_original'] else "excluded") + "; excluded transformations: "
        + (', '.join(settings['exclude_transformations']) or 'none') + ".", "",
        "## Score estimates", "",
        "| Dataset | Split | Method | Metric | Images | Estimate | CI lower | CI upper |",
        "| --- | --- | --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for row in results:
        lines.append(f"| {row['dataset']} | {row['split']} | {row['method']} | {row['metric']} | "
                     f"{row['source_images']} | {row['estimate']:.6f} | {row['ci_lower']:.6f} | {row['ci_upper']:.6f} |")
    lines.extend(["", "## Paired differences (A minus B)", "",
                  "| Dataset | Split | A | B | Metric | Difference | CI lower | CI upper |",
                  "| --- | --- | --- | --- | --- | ---: | ---: | ---: |"])
    for row in paired:
        lines.append(f"| {row['dataset']} | {row['split']} | {row['method_a']} | {row['method_b']} | "
                     f"{row['metric']} | {row['difference']:.6f} | {row['ci_lower']:.6f} | {row['ci_upper']:.6f} |")
    lines.append("")
    return "\n".join(lines)


def read_manifest(path):
    data = path.read_bytes()
    return json.loads(data), hashlib.sha256(data).hexdigest()


def collect_runs(root, datasets=None, splits=None):
    """Select completed runs without requiring unrelated suite runs to finish."""
    manifest, digest = read_manifest(root / 'run_manifest.json')
    if 'config' in manifest:
        if manifest.get('status') != 'complete':
            raise ValueError("The selected run is not complete")
        dataset, split = manifest['dataset'], manifest['split']
        if (datasets and datasets != [dataset]) or (splits and splits != [split]):
            raise ValueError("Filters do not match the selected run")
        return manifest, digest, [dict(dataset=dataset, split=split, csv=root / 'hash_results.csv',
            images=len(manifest['images']), image_ids=[item['image_id'] for item in manifest['images']],
            methods=manifest['config']['algorithms'], transformations=manifest['config']['transformations'],
            categories=manifest.get('transform_categories', TRANSFORM_CATEGORIES),
            transform_suite=manifest['config']['transform_suite'], manifest_sha256=digest,
            metrics_path=root / 'metrics.json')]
    available_splits = manifest.get('splits') or [manifest['split']]
    selected_datasets, selected_splits = datasets or manifest['dataset_order'], splits or available_splits
    if not set(selected_datasets) <= set(manifest['dataset_order']) or not set(selected_splits) <= set(available_splits):
        raise ValueError("Unknown dataset or split filter")
    outputs = {}
    for run in manifest['outputs']:
        key = run['dataset'], run.get('split', manifest.get('split'))
        if key in outputs:
            raise ValueError("Manifest contains duplicate dataset/split runs")
        outputs[key] = run
    runs = []
    for dataset in selected_datasets:
        for split in selected_splits:
            if (dataset, split) not in outputs:
                raise ValueError(f"No completed output for {dataset}/{split}; select completed datasets and splits")
            run = outputs[dataset, split]
            path = root / run['csv']
            child_path = path.parent / 'run_manifest.json'
            if child_path != root / 'run_manifest.json' and child_path.exists():
                _, _, children = collect_runs(path.parent, [dataset], [split])
                child = children[0]
                if (child['methods'] != manifest['algorithms']
                        or child['transformations'] != manifest['transformations']
                        or child['images'] != run['images']):
                    raise ValueError("Suite and child manifest disagree")
            else:
                child = dict(dataset=dataset, split=split, csv=path, images=run['images'],
                    image_ids=None, methods=manifest['algorithms'], transformations=manifest['transformations'],
                    categories=manifest.get('transform_categories', TRANSFORM_CATEGORIES),
                    transform_suite=manifest.get('transform_suite', 'standard'), manifest_sha256=digest,
                    metrics_path=None)
            child['expected_csv_sha256'] = run.get('csv_sha256')
            runs.append(child)
    return manifest, digest, runs


def write_csv(path, rows, fields):
    with path.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_directory", type=Path)
    parser.add_argument("--resamples", type=int, default=10_000)
    parser.add_argument("--confidence", type=float, default=0.95)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--datasets", nargs='+', help="Analyse only selected completed datasets")
    parser.add_argument("--splits", nargs='+', help="Analyse only selected completed splits")
    parser.add_argument("--weighting", choices=('category', 'transformation'), default='category')
    parser.add_argument("--include-original", action="store_true")
    parser.add_argument("--exclude-transformations", nargs='+', default=[], metavar='TRANSFORM',
                        help="Omit these saved transformations and recalculate the metric weights")
    parser.add_argument("--output-prefix", type=Path,
                        help="Output path prefix; defaults to RUN_DIRECTORY/mrr_confidence_intervals")
    args = parser.parse_args(argv)
    if args.resamples < 2 or not 0 < args.confidence < 1 or args.seed < 0:
        parser.error("Require resamples >= 2, 0 < confidence < 1, and seed >= 0")
    if args.include_original and args.weighting == 'category':
        parser.error("Category-weighted metrics exclude original; use --weighting transformation for legacy analysis")
    for selected in (args.datasets, args.splits, args.exclude_transformations):
        if selected and len(selected) != len(set(selected)):
            parser.error("Dataset, split and transformation filters must not contain duplicates")
    root = args.run_directory.resolve()
    _, digest, runs = collect_runs(root, args.datasets, args.splits)
    settings = {"resamples": args.resamples, "confidence": args.confidence, "seed": args.seed,
                "include_original": args.include_original, "bootstrap_unit": "source_image",
                "interval": "percentile", "quantile_method": "linear", "fixed_reference_set": True,
                "weighting": args.weighting, "paired_difference": "method_a minus method_b",
                "exclude_transformations": sorted(args.exclude_transformations),
                "multiple_comparison_adjustment": None, "manifest_sha256": digest,
                "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "numpy_version": np.__version__, "python_version": sys.version,
                "rng": "PCG64", "stream_derivation": "SeedSequence(seed, spawn_key=SHA256(compact UTF-8 JSON [dataset,split]) first four little-endian uint32 words)"}
    results, paired, inputs, image_rows = [], [], [], []
    metrics = ['weighted MRR', 'weighted Recall@5'] if args.weighting == 'category' else ['MRR', 'Recall@5']
    for run in runs:
        path, methods = run['csv'], run['methods']
        csv_digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if run.get('expected_csv_sha256') and csv_digest != run['expected_csv_sha256']:
            raise ValueError(f"CSV checksum disagrees with suite manifest: {path}")
        ranks, images = load_rank_grid(path, methods, run['transformations'], run['images'],
            image_ids=run['image_ids'], dataset=run['dataset'], split=run['split'], categories=run['categories'])
        scores, selected, weights = image_metrics(ranks, run['transformations'], run['categories'],
                                                 args.weighting, args.include_original,
                                                 args.exclude_transformations)
        baseline_verified = False
        selection_changed = selected != [t for t in run['transformations'] if t != 'original']
        if args.weighting == 'category' and run['metrics_path'] and run['metrics_path'].exists():
            saved = json.loads(run['metrics_path'].read_text())['aggregate']
            baseline_scores = image_metrics(ranks, run['transformations'], run['categories'])[0] if selection_changed else scores
            for index, method in enumerate(methods):
                for metric_index, metric in enumerate(metrics):
                    if not np.isclose(baseline_scores[:, index, metric_index].mean(), saved[method][metric], rtol=1e-12, atol=1e-12):
                        raise ValueError(f"Reconstructed metric disagrees with saved benchmark: {method}/{metric}")
            baseline_verified = True
        key = hashlib.sha256(json.dumps([run['dataset'], run['split']], separators=(',', ':')).encode()).digest()
        spawn_key = tuple(int(v) for v in np.frombuffer(key[:16], dtype='<u4'))
        stream = np.random.SeedSequence(args.seed, spawn_key=spawn_key)
        rows, differences = summarize_bootstrap(scores, methods, metrics, resamples=args.resamples,
                                                 confidence=args.confidence, seed=stream)
        identity = dict(dataset=run['dataset'], split=run['split'], source_images=len(images),
                        transformations_per_image=len(selected), queries=len(images) * len(selected))
        results.extend({**identity, **row} for row in rows)
        paired.extend({**identity, **row} for row in differences)
        for i, image in enumerate(images):
            for j, method in enumerate(methods):
                for k, metric in enumerate(metrics):
                    image_rows.append(dict(dataset=run['dataset'], split=run['split'], image_id=image,
                                           method=method, metric=metric, score=float(scores[i, j, k])))
        inputs.append(dict(dataset=run['dataset'], split=run['split'], csv=str(path), sha256=csv_digest,
                           manifest_sha256=run['manifest_sha256'], source_images=len(images), image_ids=images,
                           algorithms=methods, transformations=selected, transform_suite=run['transform_suite'],
                           available_transformations=run['transformations'],
                           excluded_transformations=sorted(args.exclude_transformations),
                           transform_categories=run['categories'], transformation_weights=weights,
                           bootstrap_spawn_key=list(spawn_key),
                           benchmark_metrics_verified=baseline_verified and not selection_changed,
                           baseline_benchmark_metrics_verified=baseline_verified))
    suffix = '' if args.weighting == 'category' else '_transformation_weighted'
    if args.include_original:
        suffix += '_including_original'
    if args.datasets:
        suffix += '_' + '_'.join(args.datasets)
    if args.splits:
        suffix += '_' + '_'.join(args.splits)
    if args.exclude_transformations:
        suffix += '_excluding_' + '_'.join(sorted(args.exclude_transformations))
    prefix = args.output_prefix or root / f"mrr_confidence_intervals{suffix}"
    prefix = prefix.resolve()
    protected = {root / 'run_manifest.json'}
    for run in runs:
        protected.update((run['csv'], run['csv'].parent / 'run_manifest.json'))
        if run['metrics_path']:
            protected.add(run['metrics_path'])
    destinations = {Path(f'{prefix}{suffix}') for suffix in
                    ('.csv', '.paired.csv', '.per_image.csv', '.json', '.md')}
    if destinations & protected:
        raise ValueError("Output prefix would overwrite benchmark inputs")
    prefix.parent.mkdir(parents=True, exist_ok=True)
    write_csv(Path(f'{prefix}.csv'), results, list(results[0]))
    write_csv(Path(f'{prefix}.paired.csv'), paired,
              ['dataset', 'split', 'source_images', 'transformations_per_image', 'queries',
               'method_a', 'method_b', 'metric', 'difference', 'ci_lower', 'ci_upper'])
    write_csv(Path(f'{prefix}.per_image.csv'), image_rows, list(image_rows[0]))
    report = render_report(results, paired, settings)
    Path(f"{prefix}.json").write_text(
        json.dumps({"settings": settings, "inputs": inputs, "results": results, "paired_differences": paired}, indent=2) + "\n",
        encoding="utf-8",
    )
    Path(f"{prefix}.md").write_text(report, encoding="utf-8")
    print(f"Saved score tables, paired differences, per-image scores, JSON and Markdown to {prefix}.*", flush=True)
    subprocess.run(
        [sys.executable, str(Path(__file__).resolve().parents[1] / 'plot_retrieval_report.py'),
         str(Path(f'{prefix}.md')), '--output-dir', str(Path(f'{prefix}_figures'))],
        check=True,
    )


if __name__ == "__main__":
    main()
