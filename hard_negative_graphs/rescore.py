import argparse
import csv
from pathlib import Path

from .change_groups import content_subgroups
from .run_transformed_pairs import compare_algorithms, template_family


def rescore(run):
    wins = {}
    trial_ids = {}
    with (run / 'trials.csv').open(encoding='utf-8', newline='') as stream:
        for row in csv.DictReader(stream):
            if row['query_transform'] == 'full_colour_inversion':
                continue
            method = row['algorithm']
            identifier = (row['graph_id'], row['query_transform'], row['content_variant_id'])
            if method not in wins:
                wins[method] = []
                trial_ids[method] = []
            trial_ids[method].append(identifier)
            wins[method].append(row['outcome'] == 'true_win')
    definitions = Path(__file__).resolve().parent / 'definitions'
    groups = content_subgroups(definitions)
    first_ids = next(iter(trial_ids.values()))
    if any(ids != first_ids for ids in trial_ids.values()):
        raise ValueError('Methods do not cover identical ordered trials')
    keys = [(template_family(graph),
             groups[graph, variant],
             transform) for graph, transform, variant in first_ids]
    comparisons = compare_algorithms(keys, wins)
    output = run / 'paired_comparisons_excluding_inversion.csv'
    with output.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(comparisons[0]))
        writer.writeheader()
        writer.writerows(comparisons)
    print(f'Updated {output}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    rescore(parser.parse_args().run.resolve())
