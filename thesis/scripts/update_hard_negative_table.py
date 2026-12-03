"""Export inversion-excluded hard-negative scores to the thesis table asset."""

import argparse
import csv
import json
from math import isclose
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / 'thesis/contents/results/assets'
DEFAULT_RUN = ROOT / 'results/hard-negative-transformed-pairs'
METRIC = 'Strict pairwise win rate'
INVERSION = 'full_colour_inversion'


def export_pairwise(run, algorithms, aggregate_rows):
    with (run / 'paired_comparisons_excluding_inversion.csv').open(encoding='utf-8', newline='') as stream:
        comparisons = {(row['subgroup'], row['algorithm_a'], row['algorithm_b']): row for row in csv.DictReader(stream)}

    matrices = {}
    for subgroup, aggregate in zip(('All', 'Other content edits'), aggregate_rows, strict=True):
        rates = aggregate['metrics'][METRIC]
        ranked = sorted(zip(algorithms, rates, strict=True), key=lambda entry: entry[1], reverse=True)
        rows = []
        for i, (first, first_rate) in enumerate(ranked):
            cells = []
            for second, second_rate in ranked[i + 1:]:
                comparison = comparisons.get((subgroup, first['id'], second['id']))
                sign = 1
                if comparison is None:
                    comparison = comparisons[subgroup, second['id'], first['id']]
                    sign = -1
                estimate = sign * float(comparison['difference_pp']) / 100
                if (int(comparison['trials']) != aggregate['trials']
                        or not isclose(estimate, first_rate - second_rate, abs_tol=1e-12)):
                    raise ValueError(f'Pairwise results disagree with the aggregate scores for {subgroup}')
                lower, upper = sorted(sign * float(comparison[bound]) / 100 for bound in ('ci95_low_pp', 'ci95_high_pp'))
                cells.append(dict(estimate=estimate, ci_lower=lower, ci_upper=upper))
            rows.append(cells)
        matrices[subgroup] = dict(algorithms=[algorithm for algorithm, _ in ranked], metrics={METRIC: rows})
    return matrices


def export_table(run, catalog):
    benchmark = json.loads(catalog.read_text(encoding='utf-8'))
    algorithms = benchmark['runs'][benchmark['primary']]['algorithms']
    manifest = json.loads((run / 'run_manifest.json').read_text(encoding='utf-8'))
    if [algorithm['id'] for algorithm in algorithms] != manifest['algorithms']:
        raise ValueError('The benchmark and thesis list different algorithm configurations')

    with (run / 'summary.csv').open(encoding='utf-8', newline='') as stream:
        counts = {(row['algorithm'], row['grouping'], row['change']): (int(row['true_wins']), int(row['trials']))
                  for row in csv.DictReader(stream)}

    categories = sorted({change for _, grouping, change in counts if grouping == 'content_field'})
    selections = [('All edits', 'overall', 'All', 'query_transform', INVERSION, True)]
    selections.extend(('Axis-label edits only' if category == 'Text only' else category,
                       'content_field', category, 'query_transform_by_field', f'{INVERSION} / {category}', False)
                      for category in categories)
    selections.append(('All except axis-label-only edits', 'content_subgroup', 'Other content edits',
                       'query_transform_by_content', f'{INVERSION} / Other content edits', True))

    rows = []
    for label, grouping, change, inverse_grouping, inverse_change, aggregate in selections:
        scores, denominators = [], set()
        for algorithm in algorithms:
            method = algorithm['id']
            wins, trials = counts[method, grouping, change]
            inverse_wins, inverse_trials = counts[method, inverse_grouping, inverse_change]
            retained_wins, retained_trials = wins - inverse_wins, trials - inverse_trials
            if not 0 <= retained_wins <= retained_trials or retained_trials == 0:
                raise ValueError(f'Invalid retained counts for {method} / {label}')
            scores.append(retained_wins / retained_trials)
            denominators.add(retained_trials)
        if len(denominators) != 1:
            raise ValueError(f'Trial counts differ across algorithms for {label}')
        rows.append(dict(label=label, aggregate=aggregate, trials=denominators.pop(), metrics={METRIC: scores}))

    return dict(algorithms=algorithms, metrics=[METRIC], rows=rows,
                pairwise=export_pairwise(run, algorithms, (rows[0], rows[-1])),
                query_transformations=[name for name in manifest['transformations']
                                       if name not in {'original', INVERSION}])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, default=DEFAULT_RUN)
    parser.add_argument('--output', type=Path, default=ASSETS / 'hard_negative_metrics.json')
    args = parser.parse_args()
    data = export_table(args.run, ASSETS / 'transformation_metrics.json')
    args.output.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
