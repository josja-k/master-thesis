"""Hash the generated synthetic images for the transformed-pair experiment."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np

from .pair_inputs import benchmark


def prepare(dataset, output):
    pairs_bytes = (dataset / 'pairs.csv').read_bytes()
    pairs = list(csv.DictReader(pairs_bytes.decode('utf-8-sig').splitlines()))
    names = sorted({row[key] for row in pairs for key in ('original', 'variant')})
    output.mkdir(parents=True, exist_ok=False)
    values = {method: [] for method in benchmark.MAIN_METHODS}
    inventory = []
    full = benchmark.full
    with benchmark.no_blur_registry():
        methods = {name: full.HASH_FUNCTIONS[name] for name in values}
        for name in names:
            image, digest = full.read_image(dataset / name)
            hashes, _, _ = full.compute_hashes(image, methods)
            inventory.append({'image_id': name, 'sha256': digest})
            for method in methods:
                values[method].append(hashes[method])
    np.savez_compressed(output / 'hashes.npz', **{key: np.stack(v) for key, v in values.items()})
    with (output / 'images.csv').open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=['image_id', 'sha256'])
        writer.writeheader()
        writer.writerows(inventory)
    (output / 'metrics.json').write_text(json.dumps({
        'pairs_sha256': hashlib.sha256(pairs_bytes).hexdigest(),
        'algorithms': list(values),
    }, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    prepare(args.dataset.resolve(), args.output.resolve())
