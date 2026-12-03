"""Run the thesis pipeline. Use --help for stages; result exports stay in results/."""
import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def run(*arguments):
    subprocess.run([sys.executable, *map(str, arguments)], cwd=ROOT, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='stage', required=True)
    commands.add_parser('tables', help='Regenerate all seven Typst JSON inputs from saved result exports')
    benchmark = commands.add_parser('benchmark', help='Run final hashes, retrieval metrics and bootstrap intervals')
    benchmark.add_argument('experiment', choices=['benchmark-test', 'benchmark-test-alt', 'ablation-validation', 'ablation-test', 'ablation-test-alt', 'benchmark-validation-train'],
                           help='benchmark-test-alt and ablation-test-alt evaluate only maths/test_alt')
    benchmark.add_argument('--data-root', type=Path, default=ROOT / 'datasets')
    benchmark.add_argument('--output', type=Path, required=True, help='New result folder; keep published exports intact')
    benchmark.add_argument('--limit', type=int, help='Small pilot limit per split; omit for the full experiment')
    benchmark.add_argument('--workers', type=int, default=4)
    bootstrap = commands.add_parser('bootstrap', help='Recompute intervals from saved ranks without hashing')
    bootstrap.add_argument('run', type=Path)
    compare = commands.add_parser('compare-test-alt', help='Compare saved maths test and test_alt ranks')
    compare.add_argument('--original', type=Path, default=ROOT / 'results/noblur-benchmark-test/02_math_test')
    compare.add_argument('--alternative', type=Path, default=ROOT / 'results/noblur-benchmark-test-alt/01_math_test_alt')
    compare.add_argument('--data-root', type=Path, default=ROOT / 'datasets')
    commands.add_parser('hard-negatives',help='Generate synthetic images, hash references, and evaluate transformed pairs')
    figures = commands.add_parser('figures', help='Regenerate the four figure assets used in the results chapter')
    figures.add_argument('--data-root', type=Path, default=ROOT / 'datasets')
    compile_parser = commands.add_parser('thesis', help='Compile the thesis from the saved Typst inputs')
    compile_parser.add_argument('--output', type=Path, default=ROOT / 'build/thesis.pdf')
    args = parser.parse_args()
    if args.stage == 'tables':
        for name in ['results', 'overview', 'pairwise', 'pdq', 'oracle', 'hard_negative', 'test_alt_comparison']:
            script = {'overview': 'update_overview_tables.py', 'test_alt_comparison': 'update_test_alt_comparison.py'}.get(
                name, f'update_{name}_table.py')
            run(ROOT / 'thesis/scripts' / script)
    elif args.stage == 'benchmark':
        extra = [] if args.limit is None else ['--limit', args.limit]
        run(ROOT / 'benchmark/run_thesis_benchmarks.py', args.experiment,
            '--data-root', args.data_root.resolve(), '--output', args.output.resolve(),
            '--workers', args.workers, *extra)
    elif args.stage == 'bootstrap':
        run(ROOT / 'benchmark/benchmarks/mrr_confidence_intervals.py', args.run.resolve(),
            '--resamples', '10000', '--confidence', '0.95', '--seed', '42',
            '--exclude-transformations', 'full_colour_inversion',
            '--output-prefix', args.run.resolve() / 'mrr_ci_no_colour_inversion')
    elif args.stage == 'compare-test-alt':
        run(ROOT / 'benchmark/benchmarks/compare_test_alt.py', '--original', args.original.resolve(),
            '--alternative', args.alternative.resolve(), '--data-root', args.data_root.resolve())
    elif args.stage == 'figures':
        run(ROOT / 'thesis/scripts/generate_examples.py', '--data-root', args.data_root.resolve())
    elif args.stage == 'hard-negatives':
        dataset = ROOT / 'datasets/hard_negative_graphs_200'
        references = ROOT / 'results/hard-negative-reference'
        output = ROOT / 'results/hard-negative-transformed-pairs'
        run('-m', 'hard_negative_graphs.generate', ROOT / 'hard_negative_graphs/definitions', '--output', dataset)
        run('-m', 'hard_negative_graphs.prepare_references', '--dataset', dataset, '--output', references)
        run('-m', 'hard_negative_graphs.run_transformed_pairs', '--dataset', dataset,
            '--definitions', ROOT / 'hard_negative_graphs/definitions', '--hash-run', references,
            '--thesis-manifest', ROOT / 'results/noblur-benchmark-test/02_math_test/run_manifest.json', '--output', output)
        run('-m', 'hard_negative_graphs.rescore', output)
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(['typst', 'compile', str(ROOT / 'thesis/thesis.typ'), str(args.output)], cwd=ROOT, check=True)


if __name__ == '__main__':
    main()
