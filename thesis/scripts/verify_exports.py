"""Regenerate all Typst JSON inputs in a temporary directory and compare values."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def values(value):
    if isinstance(value, dict):
        return {key: values(item) for key, item in value.items()
                if key not in {'source_run', 'source_report', 'source_runs'}}
    if isinstance(value, list):
        return [values(item) for item in value]
    return value


def main():
    (ROOT / 'build').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / 'build') as temporary:
        for name in ['results', 'overview', 'pairwise', 'pdq', 'oracle', 'hard_negative', 'test_alt_comparison']:
            script = {'overview': 'update_overview_tables.py', 'test_alt_comparison': 'update_test_alt_comparison.py'}.get(
                name, f'update_{name}_table.py')
            output = Path(temporary) / f'{name}.json'
            subprocess.run([sys.executable, str(ROOT / 'thesis/scripts' / script),
                            '--output', str(output)], cwd=ROOT, check=True, capture_output=True)
            asset = {'results': 'transformation_metrics', 'test_alt_comparison': 'test_alt_comparison'}.get(
                name, f'{name}_metrics')
            expected = json.loads((ROOT / f'thesis/contents/results/assets/{asset}.json').read_text())
            actual = json.loads(output.read_text())
            assert values(actual) == values(expected), f'{asset}: exported numbers changed'
            print(f'{asset}: all exported values match')


if __name__ == '__main__':
    main()
