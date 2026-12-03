"""Rank a synthetic original against one hard negative with the thesis query transformations."""

import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
from pathlib import Path

import cv2
import numpy as np

from .pair_inputs import benchmark, collect_pairs, fields, load_groups, read_csv


FULL = benchmark.full
SUITE = 'all'
BOOTSTRAP_RESAMPLES = 100_000
BOOTSTRAP_SEED = 41891
OUTCOMES = ('true_win', 'tie', 'false_win')


def template_family(graph_id):
    return re.sub(r'-\d{2}$', '', graph_id.split('-', 1)[1])


def hash_queries(graphs, dataset, index, archive, methods, transformations, workers):
    def work(graph):
        _, (negatives, _) = graph
        original = negatives[0][0]['original']
        image, _ = FULL.read_image(dataset / original)
        results = {method: [] for method in methods}
        names = []
        for name, pixels in FULL.benchmark.generate_transformed_images(image, SUITE):
            names.append(name)
            if name == 'original':
                values = {method: archive[method][index[original]] for method in methods}
            else:
                values, _, _ = FULL.compute_hashes(pixels, methods)
            for method in methods:
                results[method].append(values[method])
        if names != transformations:
            raise ValueError(f'Unexpected transformation sequence for {original}')
        return results

    with ThreadPoolExecutor(max_workers=workers) as executor:
        for count, result in enumerate(executor.map(work, graphs), start=1):
            if count == 1 or count % 20 == 0 or count == len(graphs):
                print(f'Hashed queries for {count}/{len(graphs)} graphs', flush=True)
            yield result


def trial_distances(method, queries, archive, reference_indices):
    return FULL.packed_distances(FULL.encode_hashes(queries, method),
                                 FULL.encode_hashes(archive[method][reference_indices], method), method)


def verify_replay(fixture_path, graphs, index, archive):
    """Check the two distances against some trials from the previous scorer."""
    example_ids = {graphs[i][0] for i in (0, len(graphs) // 2, len(graphs) - 1)}
    rows = [row for row in read_csv(fixture_path) if row['graph_id'] in example_ids]
    if Counter(row['algorithm'] for row in rows) != {method: 18 for method in archive}:
        raise ValueError('Expected 18 previous trials per method in the replay check')
    for row in rows:
        method = row['algorithm']
        distances = trial_distances(method, archive[method][[index[row['query_image_id']]]], archive,
                                    [index[row['true_image_id']], index[row['false_image_id']]])[0]
        expected = [float(row['true_distance']), float(row['false_distance'])]
        np.testing.assert_allclose(distances, expected, rtol=1e-14, atol=1e-15)
    return len(rows)


def evaluate(output, graphs, index, archive, query_hashes, transformations):
    methods = list(archive)
    trial_keys = []
    wins = {method: [] for method in methods}
    counts = defaultdict(Counter)
    with (output / 'trials.csv').open('x', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(('algorithm', 'graph_id', 'template_family', 'query_transform', 'content_variant_id',
                         'original_image_id', 'negative_image_id', 'true_distance', 'false_distance', 'outcome'))
        for (graph_id, (negatives, _)), queries in zip(graphs, query_hashes, strict=True):
            original = negatives[0][0]['original']
            refs = [index[original], *(index[pair['variant']] for pair, _ in negatives)]
            distances = {method: trial_distances(method, queries[method], archive, refs) for method in methods}
            for col, (pair, facets) in enumerate(negatives, start=1):
                content_groups = list(fields(pair, facets))
                subgroup = 'Text only' if 'Text only' in facets else 'Other content edits'
                for i, transform in enumerate(transformations):
                    is_transformed = transform != 'original'
                    trial_keys.append((template_family(graph_id), subgroup, transform))
                    groups = [('query_transform', transform), ('query_transform_by_content', f'{transform} / {subgroup}')]
                    if is_transformed:
                        groups.extend([('overall', 'All'), ('content_subgroup', subgroup), *content_groups])
                        groups.extend(('query_transform_by_field', f'{transform} / {change}')
                                      for kind, change in content_groups if kind == 'content_field')
                    for method, matrix in distances.items():
                        true, false = matrix[i, [0, col]].tolist()
                        outcome = OUTCOMES[0] if true < false else OUTCOMES[1] if true == false else OUTCOMES[2]
                        wins[method].append(outcome == OUTCOMES[0])
                        writer.writerow((method, graph_id, template_family(graph_id), transform, pair['variant_id'],
                                         original, pair['variant'], true, false, outcome))
                        for group in groups:
                            counts[method, *group][outcome] += 1
    return trial_keys, wins, counts


def permutation_p(differences):
    """Exact two-sided probability of a sum at least as extreme after family-level sign flips."""
    probabilities = np.ones(1)
    for magnitude in np.abs(differences[differences != 0]):
        step = np.zeros(magnitude + 1)
        step[[0, magnitude]] = 0.5
        probabilities = np.convolve(probabilities, step)
    signed_sums = 2 * np.arange(probabilities.size) - (probabilities.size - 1)
    return float(probabilities[np.abs(signed_sums) >= abs(differences.sum())].sum())


def compare_algorithms(keys, wins):
    methods = list(wins)
    outcomes = np.array(list(wins.values()), dtype=int).T
    templates, subgroups, transformations = np.array(keys).T
    transformed = transformations != 'original'
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    overall, stratified = [], []
    for name, mask, rows in [('All', transformed, overall),
                             ('Text only', transformed & (subgroups == 'Text only'), stratified),
                             ('Other content edits', transformed & (subgroups == 'Other content edits'), stratified)]:
        if not mask.any():
            continue
        families, indices = np.unique(templates[mask], return_inverse=True)
        totals = np.bincount(indices)
        family_wins = np.zeros((len(families), len(methods)), dtype=int)
        np.add.at(family_wins, indices, outcomes[mask])
        resamples = rng.multinomial(len(families), np.full(len(families), 1 / len(families)),
                                    size=BOOTSTRAP_RESAMPLES).astype(float)
        estimates = (resamples @ family_wins) / (resamples @ totals)[:, None]
        for a, b in combinations(range(len(methods)), 2):
            differences = family_wins[:, a] - family_wins[:, b]
            low, high = 100 * np.quantile(estimates[:, a] - estimates[:, b], [0.025, 0.975])
            rows.append(dict(subgroup=name, algorithm_a=methods[a], algorithm_b=methods[b], trials=int(totals.sum()),
                             families=len(families), difference_pp=100 * int(differences.sum()) / int(totals.sum()),
                             ci95_low_pp=float(low), ci95_high_pp=float(high), p=permutation_p(differences)))
    return overall + stratified


def write_reports(output, counts, comparisons):
    with (output / 'summary.csv').open('x', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(('algorithm', 'grouping', 'change', 'trials', 'true_wins', 'ties', 'false_wins',
                         'true_win_rate', 'tie_rate', 'false_win_rate'))
        for (method, grouping, change), counter in sorted(counts.items()):
            values = [counter[outcome] for outcome in OUTCOMES]
            total = sum(values)
            writer.writerow([method, grouping, change, total, *values, *(count / total for count in values)])
    with (output / 'paired_comparisons.csv').open('x', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(comparisons[0]))
        writer.writeheader()
        writer.writerows(comparisons)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('dataset', 'definitions', 'hash-run', 'thesis-manifest', 'output'):
        parser.add_argument(f'--{option}', required=True, type=Path)
    parser.add_argument('--replay-trials', type=Path, help='previous visual_trials.csv for a distance replay check')
    parser.add_argument('--workers', type=int, default=4)
    args = parser.parse_args()
    if args.workers < 1:
        parser.error('--workers must be positive')

    cv2.setNumThreads(1)
    config = json.loads(args.thesis_manifest.read_text(encoding='utf-8'))['config']
    methods = config['algorithms']
    transformations = config['transformations']
    if (config['transform_suite'] != SUITE or transformations != list(FULL.benchmark.transformation_names(SUITE))
            or methods != list(benchmark.MAIN_METHODS)):
        parser.error('the current thesis registry or transformations differ from the reference run')
    pair_bytes = (args.dataset / 'pairs.csv').read_bytes()
    checksum = hashlib.sha256(pair_bytes).hexdigest()
    cached = json.loads((args.hash_run / 'metrics.json').read_text(encoding='utf-8'))
    if cached['pairs_sha256'] != checksum or cached['algorithms'] != methods:
        parser.error('the synthetic reference hashes use a different manifest or algorithm set')
    pairs = load_groups(pair_bytes, args.definitions)
    index, families = collect_pairs(pairs, args.dataset, args.hash_run)
    graphs = sorted(families.items())
    family_count = len({template_family(graph) for graph in families})
    with np.load(args.hash_run / 'hashes.npz', allow_pickle=False) as saved:
        archive = {method: saved[method] for method in methods}
    replay_count = 0 if args.replay_trials is None else verify_replay(args.replay_trials, graphs, index, archive)

    with benchmark.no_blur_registry():
        registry = {method: FULL.HASH_FUNCTIONS[method] for method in methods}
        for _, (negatives, _) in graphs[::max(1, len(graphs) // 6)]:
            for image_id in (negatives[0][0]['original'], negatives[0][0]['variant']):
                image, _ = FULL.read_image(args.dataset / image_id)
                hashes, _, _ = FULL.compute_hashes(image, registry)
                for method in methods:
                    np.testing.assert_array_equal(hashes[method], archive[method][index[image_id]],
                                                  err_msg=f'Cached reference differs for {method}/{image_id}')
        args.output.mkdir(parents=True)
        print(f'{len(graphs)} graphs | {len(transformations) - 1} transforms | {len(methods)} methods | '
              f'{replay_count} previous trials verified', flush=True)
        queries = hash_queries(graphs, args.dataset, index, archive, registry, transformations, args.workers)
        keys, wins, counts = evaluate(args.output, graphs, index, archive, queries, transformations)

    write_reports(args.output, counts, compare_algorithms(keys, wins))
    FULL.write_json(args.output / 'run_manifest.json', {
        'protocol': 'thesis-transformed-query-one-hard-negative-v1', 'reference_count_per_trial': 2,
        'distractor_count': 0, 'pairs_sha256': checksum, 'reference_archive': str(args.hash_run.resolve()),
        'reference_archive_sha256': hashlib.sha256((args.hash_run / 'hashes.npz').read_bytes()).hexdigest(),
        'thesis_manifest_sha256': hashlib.sha256(args.thesis_manifest.read_bytes()).hexdigest(),
        'algorithms': methods, 'transformations': transformations, 'graphs': len(graphs),
        'template_families': family_count, 'query_count': len(graphs) * (len(transformations) - 1),
        'trial_count': sum(transform != 'original' for _, _, transform in keys),
        'original_baseline_trial_count': sum(transform == 'original' for _, _, transform in keys),
        'bootstrap_seed': BOOTSTRAP_SEED, 'bootstrap_resamples': BOOTSTRAP_RESAMPLES,
        'original_baseline_excluded_from_overall': True, 'replayed_previous_trials': replay_count,
    })
    print(f'Wrote pairwise results to {args.output}', flush=True)


if __name__ == '__main__':
    main()
