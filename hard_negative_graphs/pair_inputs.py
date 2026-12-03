"""Compare an original match with content-changing candidates using saved hashes."""

import csv
import hashlib
import sys
from collections import defaultdict
from pathlib import Path

from .change_groups import load_groups as load_groups

__all__ = ['benchmark', 'collect_pairs', 'fields', 'load_groups', 'read_csv']

PROJECT = Path(__file__).resolve().parents[1] / 'benchmark'
sys.path.insert(0, str(PROJECT))
import run_thesis_benchmarks as benchmark


def read_csv(path):
    with path.open(encoding='utf-8', newline='') as stream:
        return list(csv.DictReader(stream))


def collect_pairs(pairs, dataset, hash_run):
    images = {row['image_id']: (i, row['sha256'])
              for i, row in enumerate(read_csv(hash_run / 'images.csv'))}
    expected = {pair[field] for pair, _ in pairs.values() for field in ('original', 'variant')}
    if images.keys() != expected:
        raise ValueError('The saved hashes and pair manifest cover different images')
    for name, (_, checksum) in images.items():
        if hashlib.sha256((dataset / name).read_bytes()).hexdigest() != checksum:
            raise ValueError(f'The saved hash has a different source image: {name}')
    families = defaultdict(lambda: ([], []))
    for pair, facets in pairs.values():
        families[pair['graph_id']][pair['kind'] == 'visual'].append((pair, facets))
    if any(not negative or not visual for negative, visual in families.values()):
        raise ValueError('Each graph needs a visual and a content-changing variant')
    return {name: i for name, (i, _) in images.items()}, families


def fields(pair, facets):
    yield f'{pair["kind"]}_variant', pair['variant_id']
    yield from ((f'{pair["kind"]}_field', name) for name in sorted(facets))

