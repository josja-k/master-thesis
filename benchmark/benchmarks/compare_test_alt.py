"""Compare completed original and alternative maths test benchmark runs.

Reads saved ranks only; no hashing or tuning. Cross-split intervals use
independent source-image bootstrap draws for the two disjoint splits, while
methods within a split share draws, matching the thesis intervals.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

import numpy as np
import mrr_confidence_intervals as ci

ROOT = Path(__file__).resolve().parents[2]
LABELS = {
    'math_hash': 'MathHash (432, no blur)',
    'math_hash_blur': 'MathHash (432, extraction blur)',
    'math_hash_256': 'MathHash (256, no blur)',
    'math_hash_aligned': 'MathHash (aligned, extraction blur)',
    'ahash': 'aHash', 'dhash': 'dHash', 'phash': 'pHash', 'pdq': 'PDQ',
    'PDQ_aligned': 'PDQ (MathHash alignment)',
    'PDQ_vishash_aligned': 'PDQ (VisHash crop)', 'vishash': 'VisHash',
}
METRICS = ('weighted MRR', 'weighted Recall@5')
EXCLUDED = ['full_colour_inversion']
IMAGES = 600
VERSIONS = 38
# Settings that must match for the two runs to be comparable at all.
REQUIRED_CONFIG = ('algorithms', 'transform_suite', 'transformations', 'query_batch', 'shared_preprocessing')
REQUIRED_DEFINITIONS = ('distance', 'tie_policy', 'algorithm_definitions', 'transform_categories')
# Settings that are recorded; a rerun from this repository has different source paths.
RECORDED_CONFIG = ('source_sha256', 'packages', 'python_version')


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_csv(path, rows):
    with path.open('w', encoding='utf8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def spawn_key(dataset, split):
    """The bootstrap stream key used by mrr_confidence_intervals for a run."""
    digest = hashlib.sha256(json.dumps([dataset, split], separators=(',', ':')).encode()).digest()
    return tuple(int(v) for v in np.frombuffer(digest[:16], dtype='<u4'))


def published_name(name):
    """Map historical alternative IDs such as alt_00001__source__hash.png to alt_00001.png."""
    match = re.fullmatch(r'alt_(\d+)(?:__.+)?\.png', name)
    return f'alt_{int(match[1]):05d}.png' if match else name


def plot_comparison(destination, methods, rows):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    def row(method, metric):
        return next(r for r in rows if r['method'] == method and r['metric'] == metric)

    order = sorted(methods, key=lambda m: -row(m, METRICS[0])['test_alt'])
    fig, axes = plt.subplots(1, 2, figsize=(12, 6), sharey=True)
    for ax, metric in zip(axes, METRICS):
        subset = [row(m, metric) for m in order]
        y = np.arange(len(order))
        for key, prefix, color, offset, label in [('original', 'original', '#3568a4', -.10, 'Original test'),
                                                  ('test_alt', 'alt', '#c45c26', .10, 'test_alt')]:
            points = np.array([r[key] * 100 for r in subset])
            low = np.array([r[prefix + '_ci_lower'] * 100 for r in subset])
            high = np.array([r[prefix + '_ci_upper'] * 100 for r in subset])
            ax.errorbar(points, y + offset, xerr=np.stack((points - low, high - points)), fmt='o',
                        color=color, markersize=4, capsize=2, label=label, zorder=3)
        for i, r in enumerate(subset):
            ax.plot([r['original'] * 100, r['test_alt'] * 100], [i - .10, i + .10], color='#b0b0b0', lw=.9)
        ax.set_title(metric.replace('weighted ', 'Category-weighted '), fontsize=11)
        ax.set_xlabel('Score (%)')
        ax.grid(axis='x', color='#e5e5e5')
        ax.set_axisbelow(True)
        ax.spines[['top', 'right']].set_visible(False)
        ax.set_yticks(y, labels=[LABELS[m] for m in order], fontsize=9)
    axes[0].invert_yaxis()
    axes[1].legend(loc='lower right', fontsize=9)
    fig.suptitle('Original maths test versus test_alt', fontsize=13)
    fig.text(.5, .02, '600 sources and references per split; 95% source-image bootstrap intervals. '
             'Unchanged queries and full colour inversion excluded.', ha='center', fontsize=8)
    fig.tight_layout(rect=(0, .05, 1, .95))
    fig.savefig(destination / 'comparison_scores.png', dpi=200)
    fig.savefig(destination / 'comparison_scores.pdf')
    plt.close(fig)


def load(path):
    manifest = read(path / 'run_manifest.json')
    if manifest['status'] != 'complete':
        raise ValueError(f'{path}: run is not complete')
    config = manifest['config']
    methods, transforms = config['algorithms'], config['transformations']
    ranks, _ = ci.load_rank_grid(
        path / 'hash_results.csv', methods, transforms, len(manifest['images']),
        image_ids=[a['image_id'] for a in manifest['images']],
        dataset=manifest['dataset'], split=manifest['split'],
        categories=manifest['transform_categories'])
    scores, selected, weights = ci.image_metrics(
        ranks, transforms, manifest['transform_categories'], exclude_transformations=EXCLUDED)
    return manifest, ranks, scores, selected, weights


def check_runs(old, alt):
    if old['split'] != 'test' or alt['split'] != 'test_alt' or {old['dataset'], alt['dataset']} != {'math'}:
        raise ValueError('Expected a maths test run and a maths test_alt run')
    for manifest in (old, alt):
        if manifest['config']['limit'] is not None or len(manifest['images']) != IMAGES:
            raise ValueError('Both runs must cover all 600 images (no --limit)')
        if manifest['csv_rows'] != IMAGES * VERSIONS * len(manifest['config']['algorithms']):
            raise ValueError('Unexpected number of rank rows')
    for key in REQUIRED_CONFIG:
        if old['config'][key] != alt['config'][key]:
            raise ValueError(f'Changed configuration: {key}')
    for key in REQUIRED_DEFINITIONS:
        if old[key] != alt[key]:
            raise ValueError(f'Changed definition: {key}')
    if {a['image_id'] for a in old['images']} & {a['image_id'] for a in alt['images']}:
        raise ValueError('The two splits share image IDs')
    differences = {}
    for key in RECORDED_CONFIG:
        before, after = old['config'].get(key), alt['config'].get(key)
        if isinstance(before, dict) and isinstance(after, dict):
            changed = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
        else:
            changed = [] if before == after else [str(key)]
        if changed:
            differences[key] = changed
    return differences


def compare(old_path, alt_path, data_root, destination, resamples=10_000):
    old, old_ranks, old_scores, selected, weights = load(old_path)
    alt, alt_ranks, alt_scores, alt_selected, alt_weights = load(alt_path)
    environment_differences = check_runs(old, alt)
    if selected != alt_selected or weights != alt_weights:
        raise ValueError('The runs weight transformations differently')
    methods, transforms = old['config']['algorithms'], old['config']['transformations']

    # Reproduce the thesis point estimates and intervals before comparing.
    original_report = read(old_path / 'mrr_ci_no_colour_inversion.json')
    if resamples != original_report['settings']['resamples']:
        raise ValueError('Use the bootstrap count of the original thesis intervals')
    old_key = tuple(original_report['inputs'][0]['bootstrap_spawn_key'])
    alt_key = spawn_key(alt['dataset'], alt['split'])
    if old_key != spawn_key(old['dataset'], old['split']) or old_key == alt_key:
        raise ValueError('Unexpected bootstrap stream keys')
    seed = original_report['settings']['seed']
    old_boot = ci.bootstrap_samples(old_scores, resamples, np.random.SeedSequence(seed, spawn_key=old_key))
    alt_boot = ci.bootstrap_samples(alt_scores, resamples, np.random.SeedSequence(seed, spawn_key=alt_key))
    old_bounds = ci.percentile_bounds(old_boot, .95)
    alt_bounds = ci.percentile_bounds(alt_boot, .95)
    delta_bounds = ci.percentile_bounds(alt_boot - old_boot, .95)
    for j, method in enumerate(methods):
        for k, metric in enumerate(METRICS):
            published = next(x for x in original_report['results'] if x['method'] == method and x['metric'] == metric)
            if not np.allclose([old_scores[:, j, k].mean(), old_bounds[0][j, k], old_bounds[1][j, k]],
                               [published['estimate'], published['ci_lower'], published['ci_upper']],
                               rtol=0, atol=1e-12):
                raise ValueError(f'Could not reproduce the thesis interval for {method} {metric}')

    rows = []
    for j, method in enumerate(methods):
        for k, metric in enumerate(METRICS):
            before, after = old_scores[:, j, k].mean(), alt_scores[:, j, k].mean()
            rows.append(dict(method=method, label=LABELS[method], metric=metric,
                             original=float(before), test_alt=float(after), difference=float(after - before),
                             original_ci_lower=float(old_bounds[0][j, k]), original_ci_upper=float(old_bounds[1][j, k]),
                             alt_ci_lower=float(alt_bounds[0][j, k]), alt_ci_upper=float(alt_bounds[1][j, k]),
                             difference_ci_lower=float(delta_bounds[0][j, k]),
                             difference_ci_upper=float(delta_bounds[1][j, k])))
    rank_metrics = [('MRR', lambda a: 1 / a), ('Recall@5', lambda a: a <= 5)]
    categories, transformations = [], []
    for j, method in enumerate(methods):
        for category, names in old['transform_categories'].items():
            names = [t for t in names if t in selected]
            if not names:
                continue
            ix = [transforms.index(t) for t in names]
            for metric, fn in rank_metrics:
                before, after = float(fn(old_ranks[:, ix, j]).mean()), float(fn(alt_ranks[:, ix, j]).mean())
                categories.append(dict(method=method, category=category, metric=metric,
                                       original=before, test_alt=after, difference=after - before))
        for i, transform in enumerate(transforms):
            for metric, fn in rank_metrics:
                before, after = float(fn(old_ranks[:, i, j]).mean()), float(fn(alt_ranks[:, i, j]).mean())
                transformations.append(dict(method=method, transform=transform, metric=metric,
                                            in_weighted_score=transform in selected,
                                            original=before, test_alt=after, difference=after - before))
    # Differences between methods within test_alt remain paired.
    pairs = []
    for reference in ('math_hash', 'math_hash_blur'):
        a = methods.index(reference)
        for other in methods:
            if other == reference:
                continue
            b = methods.index(other)
            bounds = ci.percentile_bounds(alt_boot[:, a] - alt_boot[:, b], .95)
            for k, metric in enumerate(METRICS):
                pairs.append(dict(method_a=reference, method_b=other, metric=metric,
                                  difference=float((alt_scores[:, a, k] - alt_scores[:, b, k]).mean()),
                                  ci_lower=float(bounds[0][k]), ci_upper=float(bounds[1][k])))

    # Check the run's images against the dataset manifest and report source books.
    dataset = data_root / 'maths_split'
    with (dataset / 'images.csv').open(encoding='utf-8-sig', newline='') as stream:
        dataset_images = list(csv.DictReader(stream))
    with (dataset / 'books.csv').open(encoding='utf-8-sig', newline='') as stream:
        book_titles = {r['book_id']: r['title'] for r in csv.DictReader(stream)}
    alt_inventory = [r for r in dataset_images if r['split'] == 'test_alt']
    with (alt_path / 'images.csv').open(encoding='utf-8-sig', newline='') as stream:
        run_images = list(csv.DictReader(stream))
    if ({published_name(a['image_id']): a['sha256'] for a in run_images}
            != {a['filename']: a['sha256'] for a in alt_inventory}):
        raise ValueError(f'The test_alt run does not match {dataset / "images.csv"}')
    old_books = dict(Counter(book_titles[r['book_id']] for r in dataset_images if r['split'] == 'test'))
    alt_books = dict(Counter(book_titles[r['book_id']] for r in alt_inventory))

    settings = dict(
        source_images_per_split=IMAGES, reference_images_per_split=IMAGES, algorithms=methods,
        versions_per_image=VERSIONS, scored_transformations=len(selected),
        exclusions=['original', *EXCLUDED], transformation_weights=weights,
        resamples=resamples, confidence=.95, seed=seed,
        original_bootstrap_spawn_key=old_key, alternative_bootstrap_spawn_key=alt_key,
        original_thesis_estimates_and_intervals_reproduced=True,
        environment_differences=environment_differences,
        original_run=str(old_path), alternative_run=str(alt_path),
        original_manifest_sha256=sha(old_path / 'run_manifest.json'),
        alt_manifest_sha256=sha(alt_path / 'run_manifest.json'),
        original_csv_sha256=sha(old_path / 'hash_results.csv'),
        alt_csv_sha256=sha(alt_path / 'hash_results.csv'),
        dataset_manifest_sha256=sha(dataset / 'images.csv'),
        analysis_script_sha256=sha(Path(__file__)))
    report = dict(settings=settings, overall=rows, categories=categories, transformations=transformations,
                  alternative_paired_comparisons=pairs, original_books=old_books, alternative_books=alt_books)

    destination.mkdir(parents=True, exist_ok=True)
    (destination / 'comparison.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf8')
    write_csv(destination / 'comparison.csv', rows)
    write_csv(destination / 'category_comparison.csv', categories)
    write_csv(destination / 'transformation_comparison.csv', transformations)
    write_csv(destination / 'alternative_paired_comparisons.csv', pairs)
    plot_comparison(destination, methods, rows)

    lines = ['# Original test versus test_alt', '']
    for key, changed in environment_differences.items():
        lines.append(f'Differs between runs: {key} ({", ".join(changed)})')
    if environment_differences:
        lines.append('')
    table_start = len(lines)
    lines += ['| Method | Original MRR (%) | Alt MRR (%) | Difference [95% CI] (pp) '
              '| Original R@5 (%) | Alt R@5 (%) | Difference [95% CI] (pp) |',
              '|---|---:|---:|---:|---:|---:|---:|']

    def cell(r):
        return f"{r['difference']*100:+.2f} [{r['difference_ci_lower']*100:+.2f}, {r['difference_ci_upper']*100:+.2f}]"

    for method in methods:
        m, r = [next(x for x in rows if x['method'] == method and x['metric'] == metric) for metric in METRICS]
        lines.append(f"| {LABELS[method]} | {m['original']*100:.2f} | {m['test_alt']*100:.2f} | {cell(m)} "
                     f"| {r['original']*100:.2f} | {r['test_alt']*100:.2f} | {cell(r)} |")
    lines += ['', '![Original versus alternative scores](comparison_scores.png)', '',
              '## MRR by category', '', '| Method | Category | Original | Alt | Difference |', '|---|---|---:|---:|---:|']
    for r in categories:
        if r['metric'] == 'MRR':
            lines.append(f"| {LABELS[r['method']]} | {r['category']} | {r['original']*100:.2f} "
                         f"| {r['test_alt']*100:.2f} | {r['difference']*100:+.2f} |")
    lines += ['', '## Largest transformation changes for MathHash', '',
              '| Transformation | Original MRR | Alt MRR | Difference |', '|---|---:|---:|---:|']
    mathhash = [x for x in transformations if x['method'] == 'math_hash' and x['metric'] == 'MRR' and x['in_weighted_score']]
    for r in sorted(mathhash, key=lambda x: -abs(x['difference']))[:10]:
        lines.append(f"| {r['transform']} | {r['original']*100:.2f} | {r['test_alt']*100:.2f} | {r['difference']*100:+.2f} |")
    lines += ['', '## Source composition', '', '| Split | Book | Images |', '|---|---|---:|']
    for split, books in [('original', old_books), ('test_alt', alt_books)]:
        for book, count in sorted(books.items(), key=lambda x: -x[1]):
            lines.append(f'| {split} | {book} | {count} |')
    (destination / 'comparison.md').write_text('\n'.join(lines) + '\n', encoding='utf8')
    print('\n'.join(lines[:table_start + 2 + len(methods)]))
    print(f'\nSaved full comparison to {destination}')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--original', type=Path, default=ROOT / 'results/noblur-benchmark-test/02_math_test')
    parser.add_argument('--alternative', type=Path, default=ROOT / 'results/noblur-benchmark-test-alt/01_math_test_alt')
    parser.add_argument('--data-root', type=Path, default=ROOT / 'datasets')
    parser.add_argument('--output', type=Path, help='Defaults to the parent folder of --alternative')
    parser.add_argument('--resamples', type=int, default=10_000)
    args = parser.parse_args(argv)
    alternative = args.alternative.resolve()
    compare(args.original.resolve(), alternative, args.data_root.resolve(),
            (args.output or alternative.parent).resolve(), args.resamples)


if __name__ == '__main__':
    main()
