"""Reproduce or verify both recorded dataset splits."""
import argparse
import json
from pathlib import Path

from split_reproduction import DATASETS, ROOT, replay, verify_directory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    replay_parser = commands.add_parser('replay', help='Reproduce both splits from the original archives')
    replay_parser.add_argument('--datasets', type=Path, default=ROOT / 'datasets', help='Directory containing mirflickr25k.zip and I20200128.tar')
    replay_parser.add_argument('--patents-archive', type=Path, help='Path to I20200128.tar when stored separately')
    replay_parser.add_argument('--output', type=Path, required=True, help='Output root for new split directories')
    verify_parser = commands.add_parser('verify', help='Verify both split directories')
    verify_parser.add_argument('directory', type=Path, help='Root containing mirflickr_split and patents_split')
    args = parser.parse_args()
    for name, dataset in DATASETS.items():
        if args.command == 'replay':
            source = args.patents_archive if name == 'patents' and args.patents_archive else args.datasets / dataset.archive
            result = replay(source, args.output / f'{name}_split', dataset)
        else:
            result = verify_directory(args.directory / f'{name}_split', dataset)
        print(json.dumps({'dataset': name, **result}, indent=2))


if __name__ == '__main__':
    main()
