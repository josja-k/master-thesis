"""Execution helpers shared by the resumable benchmark's parent and spawned workers."""

from __future__ import annotations

from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, ThreadPoolExecutor, wait
from contextlib import contextmanager
import multiprocessing
import math
import os
import time

MIB = 1024 * 1024
_worker_limits = None


def add_execution_arguments(parser, backend_default='auto'):
    parser.add_argument('--hash-backend', choices=('auto', 'thread', 'process'), default=backend_default,
                        help='Hash workers: auto uses processes for plain PDQ, threads otherwise; enables resumable runner')
    parser.add_argument('--memory-budget-mb', type=float,
                        help='Estimated transient hash-job memory in MiB; default 60%% of available RAM, 0 disables admission limit')
    parser.add_argument('--max-pending', type=int, help='Maximum submitted hash/evaluation jobs; default twice the worker count')
    parser.add_argument('--checkpoint-every', type=int, default=32, help='Commit every N cache records; default 32, 1 commits each record')
    parser.add_argument('--checkpoint-seconds', type=float, default=5,
                        help='Also commit after this interval when a record completes; default 5 seconds')
    parser.add_argument('--shared-preprocessing', action='store_true',
                        help='Share exact RGB/Pillow conversions; reported hash times are throughput costs, not standalone latency')


def validate_execution_arguments(parser, args):
    for name in ('max_pending', 'checkpoint_every', 'checkpoint_seconds'):
        value = getattr(args, name)
        if value is not None and (not math.isfinite(value) or value <= 0):
            parser.error(f'--{name.replace("_", "-")} must be positive and finite')
    if args.memory_budget_mb is not None and (not math.isfinite(args.memory_budget_mb) or args.memory_budget_mb < 0):
        parser.error('--memory-budget-mb must be nonnegative and finite')


def execution_arguments(args):
    result = ['--hash-backend', args.hash_backend or 'auto',
              '--checkpoint-every', str(args.checkpoint_every),
              '--checkpoint-seconds', str(args.checkpoint_seconds)]
    for name in ('memory_budget_mb', 'max_pending'):
        value = getattr(args, name)
        if value is not None:
            result.extend(['--' + name.replace('_', '-'), str(value)])
    if args.shared_preprocessing:
        result.append('--shared-preprocessing')
    return result


def available_memory():
    """Available physical bytes, without an optional monitoring dependency."""
    if os.name == 'nt':
        import ctypes

        class MemoryStatus(ctypes.Structure):
            _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [
                (name, ctypes.c_ulonglong) for name in
                ('total', 'available', 'page_total', 'page_available', 'virtual_total',
                 'virtual_available', 'extended_available')]

        status = MemoryStatus()
        status.length = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return status.available
    else:
        try:
            with open('/proc/meminfo') as handle:
                for line in handle:
                    if line.startswith('MemAvailable:'):
                        return int(line.split()[1]) * 1024
            return os.sysconf('SC_AVPHYS_PAGES') * os.sysconf('SC_PAGE_SIZE')
        except (OSError, ValueError, AttributeError):
            pass
    return None


def image_memory_estimate(width, height, transform_suite):
    # Original pixels, color/float conversions, and full-resolution transform
    # temporaries can coexist. Padding adds up to 10% along each axis.
    expansion = 1.21 if transform_suite in ('standard', 'all') else 1.0
    bytes_per_pixel = 64 if transform_suite in ('photo-stress', 'all') else 48
    return 64 * MIB + int(width * height * expansion * bytes_per_pixel)


def completed_map(executor, function, items, max_pending, *, weight=None, memory_budget=None):
    """Bound submitted work by count and estimated bytes; yield completed jobs.

    Unlike an ordered map, a slow first item cannot hold up replenishing the
    pool. An image larger than the entire estimate budget runs alone. The
    budget is an estimate of transient job memory, not an OS allocation limit.
    """
    if max_pending < 1:
        raise ValueError('max_pending must be greater than zero')
    if memory_budget is not None and memory_budget <= 0:
        raise ValueError('memory_budget must be positive')
    items = iter(items)
    pending, used = {}, 0
    waiting = None
    exhausted = False
    try:
        while pending or not exhausted or waiting is not None:
            while len(pending) < max_pending:
                if waiting is None:
                    try:
                        item = next(items)
                    except StopIteration:
                        exhausted = True
                        break
                    cost = max(0, weight(item)) if weight else 0
                    waiting = item, cost
                item, cost = waiting
                if pending and memory_budget and used + cost > memory_budget:
                    break
                pending[executor.submit(function, item)] = cost
                used += cost
                waiting = None
            if not pending:
                break
            done, _ = wait(pending, return_when=FIRST_COMPLETED)
            for future in done:
                used -= pending.pop(future)
                yield future.result()
    finally:
        for future in pending:
            future.cancel()


def initialize_hash_worker():
    import cv2
    # Load numerical dependencies before inspecting their native thread pools.
    from benchmarks import run_full_dataset_benchmark  # noqa: F401
    from threadpoolctl import threadpool_limits
    global _worker_limits
    cv2.setNumThreads(1)
    _worker_limits = threadpool_limits(limits=1)


def process_hash_job(task):
    # Importable worker entrypoint supports Windows spawn, including runners
    # whose algorithm registry was extended in the parent process.
    from benchmarks import run_full_dataset_benchmark as full
    return full.hash_image_job(task)


@contextmanager
def hash_executor(backend, workers):
    if backend == 'process':
        executor = ProcessPoolExecutor(max_workers=workers,
                                       mp_context=multiprocessing.get_context('spawn'),
                                       initializer=initialize_hash_worker)
    else:
        executor = ThreadPoolExecutor(max_workers=workers)
    try:
        yield executor
    finally:
        executor.shutdown(wait=True, cancel_futures=True)


def execution_settings(args, methods):
    requested = getattr(args, 'hash_backend', 'auto')
    backend = requested
    if backend == 'auto':
        backend = 'process' if 'pdq' in methods and args.workers > 1 else 'thread'
    available = available_memory()
    configured = getattr(args, 'memory_budget_mb', None)
    budget = int(configured * MIB) if configured else None
    if configured is None and available:
        budget = max(1, int(available * .6))
    workers = args.workers
    if backend == 'process' and budget:
        # Imported interpreters consume memory even while idle. Leave room
        # for at least one 64 MiB job before starting additional processes.
        workers = min(workers, max(1, (budget - 64 * MIB) // (192 * MIB)))
        if requested == 'auto' and workers == 1:
            backend = 'thread'
        else:
            budget = max(1, budget - workers * 128 * MIB)
    return {'hash_backend': backend, 'hash_workers': workers,
            'requested_workers': args.workers, 'available_memory_bytes': available,
            'memory_budget_bytes': budget,
            'max_pending': getattr(args, 'max_pending', None) or workers * 2,
            'checkpoint_every': getattr(args, 'checkpoint_every', 32),
            'checkpoint_seconds': getattr(args, 'checkpoint_seconds', 5.0),
            'shared_preprocessing': getattr(args, 'shared_preprocessing', False)}


@contextmanager
def checkpoint_writer(connection, every=32, seconds=5.0):
    """Batch durable FULL-sync transactions, including completed work on failure."""
    count, last = 0, time.monotonic()

    def execute(statement, parameters):
        nonlocal count, last
        try:
            connection.execute(statement, parameters)
        except BaseException:
            connection.rollback()
            raise
        count += 1
        if count >= every or time.monotonic() - last >= seconds:
            connection.commit()
            count, last = 0, time.monotonic()

    try:
        yield execute
    finally:
        # Completed records survive a graceful worker failure or Ctrl+C. A
        # hard kill/power loss can require repeating only the uncommitted batch.
        connection.commit()


class SharedPreprocessing:
    """Reuse exact RGB/Pillow conversions within one transformed image only."""
    def __init__(self, image):
        self.image = image
        self._rgb = self._pillow_gray = None

    @property
    def rgb(self):
        if self._rgb is None:
            import cv2
            self._rgb = cv2.cvtColor(self.image, cv2.COLOR_BGR2RGB)
        return self._rgb

    def compute(self, name):
        import numpy as np
        if name in ('ahash', 'dhash', 'phash'):
            import imagehash
            from PIL import Image
            if self._pillow_gray is None:
                self._pillow_gray = Image.fromarray(self.rgb).convert('L')
            function = {'ahash': imagehash.average_hash, 'dhash': imagehash.dhash,
                        'phash': imagehash.phash}[name]
            return function(self._pillow_gray).hash.ravel(), -1
        if name == 'pdq':
            import pdqhash
            values, quality = pdqhash.compute(self.rgb)
            return np.asarray(values, dtype=bool), int(quality)
        if name in ('vishash', 'PDQ_vishash_aligned'):
            from vendor.vishash.vishash import ImageSignature
            signature = ImageSignature()
            if name == 'vishash':
                return signature.generate_signature(self.rgb).ravel(), -1
            import pdqhash
            signature.preprocess_image(self.rgb)
            (top, bottom), (left, right) = signature.crop_image()
            values, _ = pdqhash.compute(self.rgb[top:bottom, left:right])
            return np.asarray(values, dtype=bool), -1
        raise KeyError(name)
