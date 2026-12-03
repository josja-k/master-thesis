"""Regenerate the thesis example figures from the external datasets."""
import argparse
import csv
from pathlib import Path
import shutil
from statistics import mean

from generate_results_figures import render
from update_results_table import REPO_ROOT, THESIS_ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-root', type=Path, default=REPO_ROOT / 'datasets')
    parser.add_argument('--output', type=Path, default=THESIS_ROOT / 'contents/results/assets')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    run = REPO_ROOT / 'results/noblur-ablation-validation/02_math_validation'
    image = args.data_root / 'maths_split/validation/image_00858.png'
    render(run, image, args.output, 'original')
    # Thin-line example to show how erosion is an issue
    render(REPO_ROOT / 'results/noblur-benchmark-test-alt/01_math_test_alt',
           args.data_root / 'maths_split/test_alt/alt_00012.png', args.output, 'line_erosion_1px')
    (args.output / 'alt_00012-line_erosion_1px-details-masks.png').unlink()
    for original, target in [('base.png', 'hard-negative-sine-original.png'),
                             ('content-view.png', 'hard-negative-sine-axis-labels.png')]:
        shutil.copy2(args.data_root / 'hard_negative_graphs_200/images/g022-sine' / original,
                     args.output / target)
    # These two per-image means are quoted in the extraction-blur discussion.
    scores = {'math_hash': [], 'math_hash_blur': []}
    with (run / 'hash_results.csv').open(encoding='utf-8', newline='') as stream:
        for row in csv.DictReader(stream):
            if row['image_id'] == image.name and row['transform'] != 'original' and row['hash_function'] in scores:
                scores[row['hash_function']].append(1 / int(row['rank']))
    for method, values in scores.items():
        if len(values) != 37:
            raise ValueError(f'Expected 37 transformed queries for {method}')
        print(f'{image.name}, {method}: {100 * mean(values):.2f}% MRR')


if __name__ == '__main__':
    main()
