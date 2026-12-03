"""Resumable full reference set benchmark with persistent hashes and live progress."""

from __future__ import annotations

import argparse
import contextlib
import csv
import hashlib
import io
import json
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
import pdqhash
from threadpoolctl import threadpool_limits

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
import main as benchmark
import benchmark_runtime as runtime
from benchmark_distances import distance_name, scaled_euclidean, merge_distance_counts, roc_counts
from benchmark_metrics import TRANSFORM_CATEGORIES, TRANSFORM_CATEGORY, format_mrr_summary, summarize_mrr
from hashes.math_hash_ablations import ABLATION_HASH_FUNCTIONS, ablation_configurations

FORMAT_VERSION = 2
MATH_256 = 'math_hash_256'


def math_hash_256_from_current(values):
    """Current Haar encoding: 128 structure bits plus 128 detail bits.

    The 432-bit encoding has 216 bits per branch. Haar contrast ordering,
    centering and the sign threshold are independent of the chosen bit budget.
    Thus these branch prefixes equal encoding the current features at 128 bits.
    """
    values = np.asarray(values)
    if values.shape[-1] != 432:
        raise ValueError('The derived 256-bit MathHash requires the current 432-bit encoding')
    return np.concatenate((values[..., :128], values[..., 216:344]), axis=-1)


def math_hash_256(image):
    return math_hash_256_from_current(benchmark.HASH_FUNCTIONS['math_hash'](image))


HASH_FUNCTIONS = {**benchmark.HASH_FUNCTIONS, **ABLATION_HASH_FUNCTIONS, MATH_256: math_hash_256}


def cached_hashes(blob, only=None):
    if only is None:
        values = deserialize(blob)
    else:
        with np.load(io.BytesIO(blob), allow_pickle=False) as archive:
            values = {only: archive[only]}
    return values


def archive_sources(output):
    for path in source_files():
        destination = output / 'sources' / source_relative_path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, destination)


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def write_json(path, value):
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    for attempt in range(6):
        try:
            temporary.replace(path)
            return
        except PermissionError:
            # Windows indexers and scanners can briefly hold the destination
            # open. Retain atomic replacement and propagate persistent errors.
            if os.name != 'nt' or attempt == 5:
                raise
            time.sleep(.05 * 2 ** attempt)


def serialize(**arrays):
    handle = io.BytesIO()
    np.savez_compressed(handle, **arrays)
    return handle.getvalue()


def deserialize(blob):
    with np.load(io.BytesIO(blob), allow_pickle=False) as archive:
        return {name: archive[name] for name in archive.files}


class Progress:
    def __init__(self, label, total, done=0, interval=5):
        self.label, self.total, self.done = label, total, done
        self.initial = done
        self.started = self.last = time.monotonic()
        self.interval = interval
        self.print()

    def print(self):
        elapsed = time.monotonic() - self.started
        rate = (self.done - self.initial) / elapsed if elapsed else 0
        eta = f'{(self.total - self.done) / rate / 60:.1f} min' if rate else 'pending'
        print(f'[{self.label}] {self.done:,}/{self.total:,} '
              f'({100 * self.done / self.total:.1f}%) | {rate:.2f}/s | ETA {eta}', flush=True)
        self.last = time.monotonic()

    def update(self, count=1):
        self.done += count
        if self.done == self.total or time.monotonic() - self.last >= self.interval:
            self.print()


class Tee:
    def __init__(self, terminal, log):
        self.terminal, self.log = terminal, log

    def write(self, text):
        self.terminal.write(text)
        self.log.write(text)
        self.log.flush()

    def flush(self):
        self.terminal.flush()
        self.log.flush()


@contextlib.contextmanager
def output_lock(output):
    """An OS lock is released even when a process crashes or is interrupted."""
    with (output / 'run.lock').open('a+b') as handle:
        if handle.tell() == 0:
            handle.write(b'0')
            handle.flush()
        handle.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise RuntimeError(f'Another process is using {output}') from error
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == 'nt':
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def open_cache(path):
    connection = sqlite3.connect(path)
    connection.execute('PRAGMA journal_mode=WAL')
    connection.execute('PRAGMA synchronous=FULL')
    connection.execute('''CREATE TABLE IF NOT EXISTS images (
        image_index INTEGER PRIMARY KEY, sha256 TEXT NOT NULL,
        width INTEGER NOT NULL, height INTEGER NOT NULL,
        original BLOB NOT NULL, original_seconds BLOB NOT NULL,
        original_quality INTEGER NOT NULL, transformed BLOB,
        transformed_seconds BLOB, transformed_quality BLOB)''')
    connection.execute('''CREATE TABLE IF NOT EXISTS evaluation (
        method TEXT NOT NULL, transform_index INTEGER NOT NULL,
        batch_start INTEGER NOT NULL, data BLOB NOT NULL, seconds REAL NOT NULL,
        PRIMARY KEY (method, transform_index, batch_start))''')
    connection.commit()
    return connection


def discover(directory, limit=None):
    images = sorted((p for p in directory.rglob('*')
                     if p.is_file() and p.suffix.lower() in {'.jpg', '.jpeg', '.png'}),
                    key=lambda p: p.relative_to(directory).as_posix())
    if limit:
        images = images[:limit]
    if len(images) < 2:
        raise ValueError(f'Need at least two images: {directory}')
    return [{'image_id': p.relative_to(directory).as_posix(),
             'size': p.stat().st_size, 'mtime_ns': p.stat().st_mtime_ns}
            for p in images]


def source_files():
    paths = [PROJECT / name for name in ('main.py', 'photo_stress.py', 'benchmark_metrics.py', 'benchmark_distances.py', 'benchmark_runtime.py')]
    paths.append(PROJECT.parent / 'requirements.txt')
    for folder in ('hashes', 'vendor'):
        paths.extend((PROJECT / folder).rglob('*.py'))
    paths.append(Path(__file__).resolve())
    return sorted(set(paths))


def source_relative_path(path):
    """Give the shared environment specification a stable archive name."""
    return Path('requirements.txt') if path == PROJECT.parent / 'requirements.txt' else path.relative_to(PROJECT)


def source_digest():
    return {source_relative_path(p).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in source_files()}


def initialize(args, methods):
    manifest_path = args.output / 'run_manifest.json'
    config = {'format_version': FORMAT_VERSION, 'directory': str(args.directory),
              'transform_suite': args.transform_suite,
              'transformations': list(benchmark.transformation_names(args.transform_suite)),
              'algorithms': list(methods), 'limit': args.limit,
              'query_batch': args.query_batch, 'source_sha256': source_digest(),
              'python_version': platform.python_version(),
              'packages': {name: __import__(name).__version__
                           for name in ('numpy', 'cv2', 'pdqhash', 'imagehash', 'skimage')}}
    if getattr(args, 'shared_preprocessing', False):
        config['shared_preprocessing'] = True
    inventory = discover(args.directory, args.limit)
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        for label in ('dataset', 'split'):
            if getattr(args, label) and manifest.get(label) and getattr(args, label) != manifest[label]:
                raise ValueError(f'Cannot change the recorded {label} on resume')
        if inventory != manifest['images']:
            raise ValueError('Input inventory changed. Restore the original files or choose a new --output.')
        if config != manifest['config']:
            raise ValueError('Run configuration, software or source changed. Use the archived '
                             'sources and original arguments to resume, or choose a new --output.')
        print(f'Resuming {args.output}', flush=True)
    else:
        if (args.output / 'hash_cache.sqlite').exists():
            raise ValueError('Cache exists without its manifest. Choose a new --output.')
        manifest = {'created_utc': utc_now(), 'config': config, 'images': inventory,
                    'status': 'initialized', 'sessions': [],
                    'distance': {m: distance_name(m) for m in methods},
                    'tie_policy': 'worst', 'zero_signature_policy': 'd(0,0)=0; d(0,nonzero)=1',
                    'hash_storage': 'Compressed NumPy arrays in SQLite, preserving VisHash signed levels.'}
        archive_sources(args.output)
        packages = subprocess.run([sys.executable, '-m', 'pip', 'freeze'], capture_output=True, text=True, check=True)
        (args.output / 'environment.txt').write_text(packages.stdout, encoding='utf-8')
        write_json(manifest_path, manifest)
        print(f'Created {args.output}', flush=True)
    manifest['dataset'] = args.dataset or manifest.get('dataset') or args.directory.name
    manifest['split'] = args.split or manifest.get('split') or 'full'
    manifest['hash_timing_mode'] = ('shared_preprocessing' if config.get('shared_preprocessing') else 'standalone')
    manifest['transform_categories'] = TRANSFORM_CATEGORIES
    manifest['algorithm_definitions'] = {
        name: definition for name, definition in getattr(benchmark, 'HASH_DEFINITIONS', {}).items()
        if name in methods
    }
    if ablations := ablation_configurations(methods):
        manifest['ablation_variants'] = ablations
    manifest['bootstrap_data'] = {
        'ranks': 'hash_results.csv', 'image_mapping': 'images.csv',
        'unit': 'source image; retain all transformations and pair methods by image_id',
        'reference_set': 'all originals in this run; fixed for resampling',
        'weighted_metrics': ['MRR', 'Recall@5'], 'exclude_original': True}
    if MATH_256 in methods:
        manifest['derived_algorithms'] = {MATH_256: {
            'source_algorithm': 'math_hash', 'source_length': 432, 'length': 256,
            'structure_slice': [0, 128], 'detail_slice': [216, 344],
            'timing': 'Derived from shared 432-bit hashes. Hashing time is zero; shared work is charged to math_hash.'}}
    if args.prepare_only:
        manifest['prepared_utc'] = utc_now()
    else:
        manifest['sessions'].append({'started_utc': utc_now(), 'workers': args.workers,
                                     'reference_set_chunk': args.reference_set_chunk, 'command': sys.argv,
                                     'execution': args.execution})
        manifest['status'] = 'running'
    write_json(manifest_path, manifest)
    return manifest


def read_image(path):
    data = path.read_bytes()
    image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f'Cannot decode image: {path}')
    return image, hashlib.sha256(data).hexdigest()


def compute_hashes(image, methods, shared_preprocessing=False):
    hashes, seconds, quality = {}, {}, -1
    shared = runtime.SharedPreprocessing(image) if shared_preprocessing else None
    for name, function in methods.items():
        if name == MATH_256:
            continue
        start = time.perf_counter()
        if (shared is not None and name in {'ahash', 'dhash', 'phash', 'pdq', 'vishash', 'PDQ_vishash_aligned'}
                and function is benchmark.HASH_FUNCTIONS.get(name)):
            values, method_quality = shared.compute(name)
            values = np.asarray(values)
            if name == 'pdq':
                quality = method_quality
        elif name == 'pdq':
            values, quality = pdqhash.compute(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
            values = np.asarray(values, dtype=bool)
        else:
            values = np.asarray(function(image))
        # int8 stores both binary bits and all seven VisHash levels exactly.
        if not np.array_equal(values, values.astype(np.int8)):
            raise ValueError(f'{name} has values that do not fit losslessly in int8')
        hashes[name] = values.astype(np.int8).ravel()
        seconds[name] = time.perf_counter() - start
    if MATH_256 in methods:
        hashes[MATH_256] = math_hash_256_from_current(hashes['math_hash'])
        # Shared extraction/encoding cost is already counted under math_hash.
        seconds[MATH_256] = 0.0
    return hashes, seconds, int(quality)


def hash_image_job(task):
    """Read image pixels inside the worker; return only compact cache records."""
    index, path, methods, suite, transforms, original, shared = task
    image, digest = read_image(Path(path))

    def compute(query):
        # Keep the two-argument standalone interface for instrumented callers.
        return (compute_hashes(query, methods, True) if shared else compute_hashes(query, methods))

    if original is None:
        hashes, seconds, quality = compute(image)
        return (index, digest, image.shape[1], image.shape[0], serialize(**hashes),
                serialize(**{m: np.array(s) for m, s in seconds.items()}), quality)
    expected_digest, blob, original_quality = original
    if digest != expected_digest:
        raise ValueError(f'Image changed after original hashing: {path}')
    originals = cached_hashes(blob)
    hashes, seconds = {m: [] for m in methods}, {m: [] for m in methods}
    qualities, names = [], []
    for name, query in benchmark.generate_transformed_images(image, suite):
        names.append(name)
        if name == 'original':
            values, timings, quality = originals, dict.fromkeys(methods, 0.0), original_quality
        else:
            values, timings, quality = compute(query)
        for method in methods:
            hashes[method].append(values[method])
            seconds[method].append(timings[method])
        qualities.append(quality)
    if names != transforms:
        raise ValueError('Transformation sequence changed')
    return (serialize(**{m: np.stack(v) for m, v in hashes.items()}),
            serialize(**{m: np.array(v) for m, v in seconds.items()}),
            serialize(pdq=np.array(qualities, dtype=np.int16)), index)


def cache_hashes(args, manifest, connection, methods):
    inventory = manifest['images']
    settings = args.execution
    # The derived function may belong to a dynamically loaded runner module;
    # workers derive its bits directly and do not need to pickle that function.
    worker_methods = {m: None if m == MATH_256 else f for m, f in methods.items()}
    dimensions = {row[0]: row[1:] for row in connection.execute('SELECT image_index, width, height FROM images')}

    def cost(task):
        index, path = task[:2]
        if index not in dimensions:
            from PIL import Image
            with Image.open(path) as image:
                dimensions[index] = image.size
        return runtime.image_memory_estimate(*dimensions[index], args.transform_suite)

    worker = runtime.process_hash_job if settings['hash_backend'] == 'process' else hash_image_job
    # Reuse the same processes for both passes. Cached originals, image pixels,
    # SQLite connections and the entire reference set are never sent to every worker.
    with runtime.hash_executor(settings['hash_backend'], settings['hash_workers']) as pool:
        for transformed in (False, True):
            completed = {row[0] for row in connection.execute(
                'SELECT image_index FROM images' + (' WHERE transformed IS NOT NULL' if transformed else ''))}
            progress = Progress('Transformed hashes' if transformed else 'Original hashes',
                                len(inventory), len(completed), args.progress_seconds)

            def jobs():
                for index, item in enumerate(inventory):
                    if index in completed:
                        continue
                    original = (connection.execute('SELECT sha256, original, original_quality FROM images '
                                                   'WHERE image_index=?', (index,)).fetchone()
                                if transformed else None)
                    yield (index, str(args.directory / item['image_id']), worker_methods,
                           args.transform_suite, manifest['config']['transformations'], original,
                           settings['shared_preprocessing'])

            records = runtime.completed_map(pool, worker, jobs(), settings['max_pending'],
                                            weight=cost if settings['memory_budget_bytes'] else None,
                                            memory_budget=settings['memory_budget_bytes'])
            statement = ('''UPDATE images SET transformed=?, transformed_seconds=?,
                            transformed_quality=? WHERE image_index=?''' if transformed else
                         '''INSERT INTO images (image_index, sha256, width, height, original,
                            original_seconds, original_quality) VALUES (?, ?, ?, ?, ?, ?, ?)''')
            with runtime.checkpoint_writer(connection, settings['checkpoint_every'],
                                           settings['checkpoint_seconds']) as write:
                for record in records:
                    write(statement, record)
                    progress.update()


def encode_hashes(values, method):
    """Pack binary bits; retain VisHash's 144 signed coordinates."""
    values = np.asarray(values)
    if method == 'vishash':
        if values.shape[-1] != 144 or np.any(values < -3) or np.any(values > 3):
            raise ValueError('Expected 144 VisHash levels in [-3, 3]')
        return values.astype(np.int8)
    if np.any((values != 0) & (values != 1)):
        raise ValueError(f'{method} must be binary')
    packed = np.packbits(values.astype(bool), axis=-1, bitorder='little')
    padding = (-packed.shape[-1]) % 8
    packed = np.pad(packed, [(0, 0)] * (packed.ndim - 1) + [(0, padding)])
    return np.ascontiguousarray(packed).view('<u8')


def packed_distances(queries, reference_set, method):
    if method == 'vishash':
        return scaled_euclidean(queries, reference_set)
    xor = np.bitwise_xor(queries[:, None, :], reference_set[None, :, :])
    return np.bitwise_count(xor).sum(axis=2, dtype=np.uint16)


def evaluate_batch(queries, reference_set, targets, method, length, reference_set_chunk):
    positive = packed_distances(queries, reference_set[targets], method).diagonal().copy()
    ranks = np.zeros(len(queries), dtype=np.uint32)
    best_ranks = np.ones(len(queries), dtype=np.uint32)
    real = method == 'vishash'
    supports, counts = [], []
    negative = np.zeros(length + 1, dtype=np.int64)
    nearest_index = np.zeros(len(queries), dtype=np.uint32)
    nearest_distance = np.full(len(queries), np.inf if real else length + 1,
                               dtype=np.float64 if real else np.uint16)
    negative_index = nearest_index.copy()
    negative_distance = nearest_distance.copy()
    for start in range(0, len(reference_set), reference_set_chunk):
        distances = packed_distances(queries, reference_set[start:start + reference_set_chunk], method)
        ranks += np.count_nonzero(distances <= positive[:, None], axis=1).astype(np.uint32)
        best_ranks += np.count_nonzero(distances < positive[:, None], axis=1).astype(np.uint32)
        if not real:
            negative += np.bincount(distances.ravel(), minlength=length + 1)
        local = distances.argmin(axis=1)
        local_distance = distances[np.arange(len(queries)), local]
        better = local_distance < nearest_distance
        nearest_distance[better] = local_distance[better]
        nearest_index[better] = (start + local[better]).astype(np.uint32)
        matching = (targets >= start) & (targets < start + distances.shape[1])
        distances[np.flatnonzero(matching), targets[matching] - start] = np.inf if real else length + 1
        if real:
            support, frequencies = np.unique(distances[np.isfinite(distances)], return_counts=True)
            supports.append(support)
            counts.append(frequencies)
        local = distances.argmin(axis=1)
        local_distance = distances[np.arange(len(queries)), local]
        better = local_distance < negative_distance
        negative_distance[better] = local_distance[better]
        negative_index[better] = (start + local[better]).astype(np.uint32)
    if real:
        support, negative = merge_distance_counts(supports, counts)
    else:
        negative -= np.bincount(positive, minlength=length + 1)
    result = dict(ranks=ranks, best_ranks=best_ranks, positive=positive, negative=negative,
                nearest_index=nearest_index, nearest_distance=nearest_distance,
                negative_index=negative_index, negative_distance=negative_distance)
    if real:
        result['negative_support'] = support
    return result


def evaluation_key(method):
    # Identify checkpoints that use VisHash's scaled Euclidean distance.
    return 'vishash_scaled_euclidean_v1' if method == 'vishash' else method


def combine_batches(records, method):
    """Stream checkpoints and merge real-distance counts in a balanced tree.

    Retaining every batch's threshold arrays at once would require memory
    proportional to all query-to-reference-set pairs on a full-dataset run.
    """
    queries, levels, negative = [], [], None
    for record in records:
        queries.append({k: v for k, v in record.items() if k not in ('negative', 'negative_support')})
        if method != 'vishash':
            negative = record['negative'].copy() if negative is None else negative + record['negative']
            continue
        histogram = record['negative_support'], record['negative']
        level = 0
        while level < len(levels) and levels[level] is not None:
            other = levels[level]
            histogram = merge_distance_counts([other[0], histogram[0]], [other[1], histogram[1]])
            levels[level] = None
            level += 1
        if level == len(levels):
            levels.append(None)
        levels[level] = histogram
    if not queries:
        raise ValueError('No evaluation batches')
    result = {key: np.concatenate([r[key] for r in queries]) for key in queries[0]}
    if method == 'vishash':
        remaining = [h for h in levels if h is not None]
        result['negative_support'], negative = merge_distance_counts(
            [h[0] for h in remaining], [h[1] for h in remaining])
    result['negative'] = negative
    return result


def evaluate(args, manifest, connection, methods):
    """Keep only one method's query hashes in RAM; checkpoint each query batch."""
    count = len(manifest['images'])
    transforms = manifest['config']['transformations']
    evaluations = args.output / 'evaluation'
    evaluations.mkdir(exist_ok=True)
    for method in methods:
        reference_set = None
        queries = None
        loading = Progress(f'Loading cached {method}', count, interval=args.progress_seconds)
        for index, original_blob, query_blob in connection.execute(
                'SELECT image_index, original, transformed FROM images ORDER BY image_index'):
            original = cached_hashes(original_blob, only=method)[method]
            query = cached_hashes(query_blob, only=method)[method]
            if reference_set is None:
                length = len(original)
                reference_set = np.empty((count, length), dtype=np.int8)
                queries = np.empty((count, len(transforms), length), dtype=np.int8)
            reference_set[index], queries[index] = original, query
            loading.update()
        encoded_reference_set = encode_hashes(reference_set, method)
        encoded_queries = encode_hashes(queries, method)
        del reference_set, queries
        print(f'Evaluating {method}: {length} coordinates; {count:,} reference-set originals', flush=True)
        for transform_index, transform in enumerate(transforms):
            finished = {row[0] for row in connection.execute(
                'SELECT batch_start FROM evaluation WHERE method=? AND transform_index=?',
                (evaluation_key(method), transform_index))}
            done = sum(min(args.query_batch, count - start) for start in finished)
            progress = Progress(f'{method} / {transform}', count, done, args.progress_seconds)

            def job(start):
                clock = time.perf_counter()
                end = min(start + args.query_batch, count)
                result = evaluate_batch(encoded_queries[start:end, transform_index], encoded_reference_set,
                                        np.arange(start, end), method, length, args.reference_set_chunk)
                return start, serialize(**result), time.perf_counter() - clock

            with ThreadPoolExecutor(max_workers=args.workers) as pool:
                jobs = (start for start in range(0, count, args.query_batch) if start not in finished)
                with runtime.checkpoint_writer(connection, args.execution['checkpoint_every'],
                                               args.execution['checkpoint_seconds']) as write:
                    for start, blob, seconds in runtime.completed_map(pool, job, jobs,
                            getattr(args, 'max_pending', None) or args.workers * 2):
                        write('INSERT INTO evaluation VALUES (?, ?, ?, ?, ?)',
                              (evaluation_key(method), transform_index, start, blob, seconds))
                        progress.update(min(args.query_batch, count - start))
            records = (deserialize(row[0]) for row in connection.execute(
                'SELECT data FROM evaluation WHERE method=? AND transform_index=? ORDER BY batch_start',
                (evaluation_key(method), transform_index)))
            result = combine_batches(records, method)
            if len(result['ranks']) != count or int(result['negative'].sum()) != count * (count - 1):
                raise ValueError(f'Incomplete evaluation: {method}, {transform}')
            target = evaluations / f'{method}_{transform_index:02d}_{transform}.npz'
            target.write_bytes(serialize(**result))
        del encoded_reference_set, encoded_queries


def export(args, manifest, connection, methods):
    count = len(manifest['images'])
    transforms = manifest['config']['transformations']
    ranks_by_transform, metrics, lengths = {}, {}, {}
    with (args.output / 'images.csv').open('w', newline='', encoding='utf-8') as handle:
        writer = csv.writer(handle)
        writer.writerow(['image_index', 'image_id', 'sha256', 'width', 'height', 'bytes'])
        for index, digest, width, height in connection.execute(
                'SELECT image_index, sha256, width, height FROM images ORDER BY image_index'):
            item = manifest['images'][index]
            writer.writerow([index, item['image_id'], digest, width, height, item['size']])
    example = cached_hashes(connection.execute('SELECT original FROM images LIMIT 1').fetchone()[0])
    lengths = {m: len(example[m]) for m in methods}
    hash_seconds = {m: 0.0 for m in methods}
    for original, transformed in connection.execute('SELECT original_seconds, transformed_seconds FROM images'):
        originals, transformed = deserialize(original), deserialize(transformed)
        for method in methods:
            hash_seconds[method] += float(originals.get(method, 0.0)) + float(np.sum(transformed.get(method, 0.0)))
    fields = ['hash_function', 'image_id', 'transform', 'rank', 'hamming_distance',
              'best_tied_rank', 'nearest_image_id', 'nearest_distance',
              'nearest_negative_image_id', 'nearest_negative_distance', 'distance', 'distance_metric',
              'dataset', 'split', 'category']
    progress = Progress('Exporting metrics', len(methods) * len(transforms), interval=args.progress_seconds)
    # Regenerate exports from committed cache; an interrupted export is safe to repeat.
    with (args.output / 'hash_results.csv').open('w', newline='', encoding='utf-8') as handle:
        writer = csv.writer(handle)
        writer.writerow(fields)
        for method in methods:
            metrics[method] = {}
            for transform_index, transform in enumerate(transforms):
                path = args.output / 'evaluation' / f'{method}_{transform_index:02d}_{transform}.npz'
                data = deserialize(path.read_bytes())
                ranks, positive, negative = data['ranks'], data['positive'], data['negative']
                ranks_by_transform[method, transform] = ranks.tolist()
                if method == 'vishash':
                    _, positive_counts, negative = roc_counts(positive, data['negative_support'], negative)
                else:
                    positive_counts = np.bincount(positive, minlength=lengths[method] + 1)
                values = {
                    'MRR': float(np.mean(1.0 / ranks)),
                    'mean first-TP rank': float(ranks.mean()),
                    'median first-TP rank': float(np.median(ranks)),
                    'Recall@1': float(np.mean(ranks <= 1)),
                    'Recall@5': float(np.mean(ranks <= 5)),
                    'TPR@FPR=0.01': benchmark.tpr_at_fpr_from_histograms(positive_counts, negative, .01),
                    'TPR@FPR=0.001': benchmark.tpr_at_fpr_from_histograms(positive_counts, negative, .001),
                }
                if method != 'vishash':
                    values['mean normalized Hamming distance'] = float(positive.mean() / lengths[method])
                metrics[method][transform] = values
                for i, item in enumerate(manifest['images']):
                    writer.writerow([method, item['image_id'], transform, int(ranks[i]),
                                     '' if method == 'vishash' else int(positive[i]),
                                     int(data['best_ranks'][i]),
                                     manifest['images'][int(data['nearest_index'][i])]['image_id'],
                                     data['nearest_distance'][i].item(),
                                     manifest['images'][int(data['negative_index'][i])]['image_id'],
                                     data['negative_distance'][i].item(), positive[i].item(), distance_name(method),
                                     manifest['dataset'], manifest['split'], TRANSFORM_CATEGORY[transform]])
                progress.update()
    summaries = summarize_mrr(ranks_by_transform)
    write_json(args.output / 'metrics.json', {'distance': manifest['distance'], 'dataset': manifest['dataset'], 'split': manifest['split'],
                                           'metrics_by_transform': metrics, 'aggregate': summaries})
    lines = [f'Processed {count} images',
             'Distance metrics: binary hashes use Hamming; VisHash uses scaled Euclidean. Worst tied ranks.', '', 'Summary']
    for transform in transforms:
        for method in methods:
            values = metrics[method][transform]
            # Match the text layout accepted by the existing performance viewer.
            values = {k: v for k, v in values.items() if k != 'Recall@1'}
            lines.append(f'{method}, {transform}: ' + ', '.join(f'{k} {v:.4f}' for k, v in values.items()))
    lines.extend(['', format_mrr_summary(summaries)])
    metrics_text = '\n'.join(lines) + '\n'
    (args.output / 'metrics_summary.txt').write_text(metrics_text, encoding='utf-8')
    timings = ['Timing', 'Hashing times are cumulative across workers and all versions.', '', 'Timing by hash']
    if manifest['config'].get('shared_preprocessing'):
        timings.insert(2, 'Shared preprocessing enabled. Per-method hashing times charge shared '
                       'conversions to their first consumer and are not standalone algorithm latency.')
    if MATH_256 in methods:
        timings.insert(2, 'math_hash_256 is derived from shared math_hash hashes. Its zero hashing time excludes the shared feature extraction; it is not standalone latency.')
    for method in methods:
        ranking = connection.execute('SELECT SUM(seconds) FROM evaluation WHERE method=?', (evaluation_key(method),)).fetchone()[0]
        timings.append(f'{method}: hashing {hash_seconds[method]:.2f}s '
                       f'({hash_seconds[method] / count:.4f}s/image), ranking {ranking:.2f}s, '
                       f'hash-specific total {hash_seconds[method] + ranking:.2f}s')
    timing_text = '\n'.join(timings) + '\n'
    (args.output / 'timings.txt').write_text(timing_text, encoding='utf-8')
    (args.output / 'summary.txt').write_text(metrics_text + '\n' + timing_text, encoding='utf-8')
    with (args.output / 'aggregate_mrr.csv').open('w', newline='', encoding='utf-8') as handle:
        writer = csv.writer(handle)
        writer.writerow(['dataset', 'algorithm', 'images', 'versions_per_image', 'MRR', 'weighted MRR', 'Recall@5', 'weighted Recall@5', 'split', 'distance_metric'])
        for method, values in summaries.items():
            writer.writerow([manifest['dataset'], method, count, len(transforms), values['MRR'], values['weighted MRR'],
                             values['Recall@5'], values['weighted Recall@5'], manifest['split'], distance_name(method)])
    with (args.output / 'algorithm_timings.csv').open('w', newline='', encoding='utf-8') as handle:
        writer = csv.writer(handle)
        writer.writerow(['algorithm', 'hashing_seconds', 'hashing_seconds_per_source_image', 'ranking_seconds'])
        for method in methods:
            ranking = connection.execute('SELECT SUM(seconds) FROM evaluation WHERE method=?', (evaluation_key(method),)).fetchone()[0]
            writer.writerow([method, hash_seconds[method], hash_seconds[method] / count, ranking])
    manifest['hash_lengths'] = lengths
    manifest['csv_rows'] = count * len(transforms) * len(methods)
    manifest['status'] = 'complete'
    manifest['completed_utc'] = utc_now()
    write_json(args.output / 'run_manifest.json', manifest)
    print('\n' + format_mrr_summary(summaries), flush=True)


def run(args):
    started = time.perf_counter()
    methods = {name: HASH_FUNCTIONS[name] for name in args.algorithms}
    args.execution = runtime.execution_settings(args, methods)
    manifest = initialize(args, methods)
    count = len(manifest['images'])
    print(f'{count:,} images | {len(methods)} algorithms | '
          f'{len(manifest["config"]["transformations"])} versions | {args.workers} workers', flush=True)
    print('Reference set: every original in this run. Re-running this command resumes committed work.', flush=True)
    settings = args.execution
    budget = settings['memory_budget_bytes']
    memory_label = f'estimated job-memory budget {budget / runtime.MIB:.0f} MiB' if budget else 'memory budget disabled'
    print(f'Hash execution: {settings["hash_workers"]} {settings["hash_backend"]} workers; '
          f'{settings["max_pending"]} pending jobs; {memory_label}', flush=True)
    print(f'Durable checkpoints every {settings["checkpoint_every"]} records or '
          f'{settings["checkpoint_seconds"]:g}s between completed records. '
          'Oversized images run alone; image dimensions are preserved.', flush=True)
    connection = open_cache(args.output / 'hash_cache.sqlite')
    if args.prepare_only:
        try:
            originals, transformed = connection.execute(
                'SELECT COUNT(*), COALESCE(SUM(transformed IS NOT NULL), 0) FROM images').fetchone()
            batches = connection.execute('SELECT COUNT(*) FROM evaluation').fetchone()[0]
            if originals and MATH_256 in methods:
                original = connection.execute('SELECT original FROM images LIMIT 1').fetchone()[0]
                assert cached_hashes(original)[MATH_256].shape == (256,)
            print(f'Prepared. Reusing {originals:,} original-image records, {transformed:,} transformed-image records, '
                  f'and {batches:,} evaluation batches. No image hashing was started.', flush=True)
        finally:
            connection.close()
        return
    previous = cv2.getNumThreads()
    try:
        cv2.setNumThreads(1)
        with threadpool_limits(limits=1):
            cache_hashes(args, manifest, connection, methods)
            evaluate(args, manifest, connection, methods)
            export(args, manifest, connection, methods)
        connection.execute('PRAGMA wal_checkpoint(TRUNCATE)')
    except (Exception, KeyboardInterrupt):
        manifest['status'] = 'stopped'
        manifest['sessions'][-1].update(ended_utc=utc_now(), elapsed_seconds=time.perf_counter() - started,
                                        status='stopped')
        write_json(args.output / 'run_manifest.json', manifest)
        raise
    finally:
        connection.close()
        cv2.setNumThreads(previous)
    manifest['sessions'][-1].update(ended_utc=utc_now(), elapsed_seconds=time.perf_counter() - started,
                                    status='complete')
    write_json(args.output / 'run_manifest.json', manifest)
    total_seconds = sum(s.get('elapsed_seconds', 0) for s in manifest['sessions'])
    with (args.output / 'summary.txt').open('a', encoding='utf-8') as handle:
        handle.write(f'Total runtime: {total_seconds:.2f}s\n')
    with (args.output / 'timings.txt').open('a', encoding='utf-8') as handle:
        handle.write(f'Total runtime: {total_seconds:.2f}s\n')
    with (args.output / 'run_timings.csv').open('w', newline='', encoding='utf-8') as handle:
        writer = csv.writer(handle)
        writer.writerow(['session', 'started_utc', 'ended_utc', 'status', 'elapsed_seconds', 'workers'])
        for index, session in enumerate(manifest['sessions'], 1):
            writer.writerow([index, session['started_utc'], session.get('ended_utc', ''),
                             session.get('status', 'interrupted'), session.get('elapsed_seconds', ''),
                             session['workers']])
    print(f'Complete. Results: {args.output}', flush=True)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--dataset', help='Dataset label recorded in exports, defaults to the directory name')
    parser.add_argument('--split', help='Split label recorded in exports, defaults to full')
    parser.add_argument('--workers', type=int, default=4)
    runtime.add_execution_arguments(parser)
    parser.add_argument('--algorithms', nargs='+', choices=tuple(HASH_FUNCTIONS),
                        default=list(benchmark.HASH_FUNCTIONS))
    parser.add_argument('--prepare-only', action='store_true',
                        help='Validate the run and report reusable work, without hashing or evaluating images')
    parser.add_argument('--transform-suite', choices=benchmark.TRANSFORM_SUITES, default='all')
    parser.add_argument('--limit', type=int, help='Optional pilot limit; omitted means every image')
    parser.add_argument('--query-batch', type=int, default=32)
    parser.add_argument('--reference-set-chunk', type=int, default=4096)
    parser.add_argument('--progress-seconds', type=float, default=5)
    args = parser.parse_args(argv)
    runtime.validate_execution_arguments(parser, args)
    if MATH_256 in args.algorithms and 'math_hash' not in args.algorithms:
        parser.error('math_hash_256 shares the current math_hash pipeline; include math_hash too')
    if not hasattr(np, 'bitwise_count'):
        parser.error('NumPy >=2.0 is required for packed population counts')
    for name in ('workers', 'query_batch', 'reference_set_chunk', 'progress_seconds'):
        if getattr(args, name) <= 0:
            parser.error(f'--{name.replace("_", "-")} must be positive')
    if args.limit is not None and args.limit < 2:
        parser.error('--limit must be at least two')
    if len(set(args.algorithms)) != len(args.algorithms):
        parser.error('Each algorithm may be selected once')
    args.directory, args.output = args.directory.resolve(), args.output.resolve()
    if not args.directory.is_dir():
        parser.error(f'Input directory does not exist: {args.directory}')
    if args.output.is_relative_to(args.directory):
        parser.error('--output must be outside the input directory')
    return args


def main(argv=None):
    args = parse_args(argv)
    args.output.mkdir(parents=True, exist_ok=True)
    with output_lock(args.output), (args.output / 'progress.log').open('a', encoding='utf-8') as log:
        with contextlib.redirect_stdout(Tee(sys.stdout, log)), contextlib.redirect_stderr(Tee(sys.stderr, log)):
            try:
                run(args)
            except (Exception, KeyboardInterrupt):
                import traceback
                traceback.print_exc()
                print('Stopped. Committed hashes and evaluation batches are retained. '
                      'Run the same command to resume.', flush=True)
                raise


if __name__ == '__main__':
    main()
