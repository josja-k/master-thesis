import contextlib
import csv
import importlib.util
import io
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
spec = importlib.util.spec_from_file_location('full_benchmark', PROJECT / 'benchmarks/run_full_dataset_benchmark.py')
full = importlib.util.module_from_spec(spec)
spec.loader.exec_module(full)


class PackedDistanceTests(unittest.TestCase):
    def test_math256_equals_current_features_encoded_at_128_bits_per_branch(self):
        from hashes import math_hash as current
        from hashes.math_hash_unaligned import normalize_unaligned
        rng = np.random.default_rng(19)
        image = rng.integers(0, 256, (91, 127, 3), dtype=np.uint8)
        for transform, query in full.benchmark.generate_transformed_images(image, 'all'):
            grey = current._limit_input_dimension(cv2.cvtColor(query, cv2.COLOR_BGR2GRAY))
            aligned = normalize_unaligned(grey, current.threshold_foreground(grey))
            details, structure = current.extract_details_and_structure(aligned)
            expected = np.concatenate([
                current.haar_bits(current.arop_features(structure), 128),
                current.haar_bits(current.arop_features(details), 128),
            ])
            actual = full.math_hash_256(query)
            with self.subTest(transform=transform):
                self.assertEqual(actual.shape, (256,))
                np.testing.assert_array_equal(actual, expected)
        # The second prefix begins at the detail branch, not bit 128 or bit 256.
        raw = np.arange(432)
        np.testing.assert_array_equal(full.math_hash_256_from_current(raw),
                                      np.r_[np.arange(128), np.arange(216, 344)])

    def test_binary_packing_matches_hamming_including_padding(self):
        rng = np.random.default_rng(12)
        for method, length in [('pdq', 256), ('PDQ_aligned', 256), ('PDQ_vishash_aligned', 256), ('math_hash', 432), ('ahash', 64), ('binary_padding', 67)]:
            reference_set = rng.integers(0, 2, (17, length), dtype=np.int8)
            reference_set[5] = reference_set[3]  # Exact duplicates exercise worst-tie ranking.
            queries = reference_set[[3, 7, 11]].copy()
            queries[1, :7] = 0
            expected = np.count_nonzero(queries[:, None] != reference_set[None, :], axis=2)
            packed_queries, packed_reference_set = full.encode_hashes(queries, method), full.encode_hashes(reference_set, method)
            np.testing.assert_array_equal(full.packed_distances(packed_queries, packed_reference_set, method), expected)
            for chunk in (1, 4, 100):
                actual = full.evaluate_batch(packed_queries, packed_reference_set, np.array([3, 7, 11]), method, length, chunk)
                positive = expected[np.arange(3), [3, 7, 11]]
                np.testing.assert_array_equal(actual['positive'], positive)
                np.testing.assert_array_equal(actual['ranks'], np.count_nonzero(expected <= positive[:, None], axis=1))
                np.testing.assert_array_equal(actual['best_ranks'], 1 + np.count_nonzero(expected < positive[:, None], axis=1))
                negative = np.bincount(expected.ravel(), minlength=length + 1) - np.bincount(positive, minlength=length + 1)
                np.testing.assert_array_equal(actual['negative'], negative)
                self.assertEqual(int(actual['negative'].sum()), 3 * 16)
                np.testing.assert_array_equal(actual['nearest_index'], expected.argmin(axis=1))
                without_target = expected.copy()
                without_target[np.arange(3), [3, 7, 11]] = length + 1
                np.testing.assert_array_equal(actual['negative_index'], without_target.argmin(axis=1))


class FullRunTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='.full-benchmark-test-', dir=PROJECT)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.images = self.root / 'images'
        self.images.mkdir()
        self.output = self.root / 'run'
        rng = np.random.default_rng(42)
        for index in range(4):
            image = rng.integers(0, 256, (72, 96, 3), dtype=np.uint8)
            cv2.rectangle(image, (8 + index * 7, 12), (50, 55), (20, 60, 120), 4)
            self.assertTrue(cv2.imwrite(str(self.images / f'im{index}.png'), image))
        self.arguments = ['--directory', str(self.images), '--output', str(self.output),
                          '--workers', '2', '--query-batch', '3', '--reference-set-chunk', '2']

    def quiet_run(self):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            full.main(self.arguments)

    def test_all_ablations_export_exact_ranks_and_resume_without_hashing(self):
        methods = {'math_hash': full.benchmark.HASH_FUNCTIONS['math_hash'], **full.ABLATION_HASH_FUNCTIONS}
        self.assertFalse(set(full.ABLATION_HASH_FUNCTIONS) & set(full.benchmark.HASH_FUNCTIONS))
        self.arguments.extend(['--algorithms', *methods, '--transform-suite', 'all'])
        self.quiet_run()
        reference_csv = self.root / 'ablation_reference.csv'
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            full.benchmark.run_benchmark(self.images, reference_csv, methods, workers=2, transform_suite='all')

        def ranks(path):
            with path.open(newline='', encoding='utf-8') as handle:
                return {(row['hash_function'], row['image_id'], row['transform']):
                        (int(row['rank']), float(row['distance'])) for row in csv.DictReader(handle)}

        self.assertEqual(ranks(self.output / 'hash_results.csv'), ranks(reference_csv))
        manifest = json.loads((self.output / 'run_manifest.json').read_text())
        self.assertEqual(manifest['csv_rows'], 4 * 38 * len(methods))
        self.assertEqual(set(manifest['ablation_variants']), set(full.ABLATION_HASH_FUNCTIONS))
        for name, config in manifest['ablation_variants'].items():
            self.assertEqual(manifest['hash_lengths'][name], config['hash_bits'])
            self.assertEqual(manifest['distance'][name], 'hamming')
        self.assertTrue((self.output / 'sources/hashes/math_hash_ablations.py').is_file())
        csv_before = (self.output / 'hash_results.csv').read_bytes()
        with patch.object(full, 'compute_hashes', side_effect=AssertionError('Cached ablations must not run')):
            self.quiet_run()
        self.assertEqual(csv_before, (self.output / 'hash_results.csv').read_bytes())

    def test_complete_run_matches_existing_benchmark_and_resumes_without_hashing(self):
        self.assertIn('PDQ_aligned', full.benchmark.HASH_FUNCTIONS)
        self.quiet_run()
        baseline_csv = self.root / 'baseline.csv'
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            reference = full.benchmark.run_benchmark(self.images, baseline_csv, full.benchmark.HASH_FUNCTIONS,
                                                     workers=2, transform_suite='all')
        def read_rows(path):
            with path.open(newline='', encoding='utf-8') as handle:
                return {(r['hash_function'], r['image_id'], r['transform']):
                        (int(r['rank']), float(r['distance']), r['distance_metric']) for r in csv.DictReader(handle)}
        self.assertEqual(read_rows(self.output / 'hash_results.csv'), read_rows(baseline_csv))
        manifest = json.loads((self.output / 'run_manifest.json').read_text())
        self.assertEqual(manifest['status'], 'complete')
        self.assertEqual(manifest['csv_rows'], 4 * 38 * len(full.benchmark.HASH_FUNCTIONS))
        metrics = json.loads((self.output / 'metrics.json').read_text())
        for (method, transform), summary in reference['summary'].items():
            path = self.output / 'evaluation' / f'{method}_{manifest["config"]["transformations"].index(transform):02d}_{transform}.npz'
            result = full.deserialize(path.read_bytes())
            np.testing.assert_array_equal(result['negative'], summary['negative_histogram'])
            self.assertAlmostEqual(metrics['aggregate'][method]['weighted MRR'], reference['mrr_summary'][method]['weighted MRR'])
            self.assertAlmostEqual(metrics['aggregate'][method]['weighted Recall@5'], reference['mrr_summary'][method]['weighted Recall@5'])
            if method == 'vishash':
                np.testing.assert_array_equal(result['negative_support'], summary['negative_support'])
                self.assertNotIn('mean normalized Hamming distance', metrics['metrics_by_transform'][method][transform])
        with (self.output / 'hash_results.csv').open(newline='', encoding='utf-8') as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len({(r['hash_function'], r['image_id'], r['transform']) for r in rows}),
                         4 * 38 * len(full.benchmark.HASH_FUNCTIONS))
        self.assertTrue(all(r['dataset'] == 'images' and r['split'] == 'full' for r in rows))
        self.assertTrue(all(r['hamming_distance'] == '' for r in rows if r['hash_function'] == 'vishash'))
        csv_before = (self.output / 'hash_results.csv').read_bytes()
        # Remove one committed evaluation batch to simulate an interrupted evaluation.
        with contextlib.closing(sqlite3.connect(self.output / 'hash_cache.sqlite')) as connection:
            connection.execute("DELETE FROM evaluation WHERE method='pdq' AND transform_index=4 AND batch_start=3")
            connection.commit()
        with patch.object(full, 'compute_hashes', side_effect=AssertionError('Already cached hashes must not run')):
            self.quiet_run()
        self.assertEqual(csv_before, (self.output / 'hash_results.csv').read_bytes())
        with contextlib.closing(sqlite3.connect(self.output / 'hash_cache.sqlite')) as connection:
            blob = connection.execute('SELECT transformed_quality FROM images LIMIT 1').fetchone()[0]
            self.assertEqual(full.deserialize(blob)['pdq'].shape, (38,))
        self.assertTrue((self.output / 'sources/benchmarks/run_full_dataset_benchmark.py').is_file())
        self.assertIn('ETA', (self.output / 'progress.log').read_text())

    def test_interrupted_hashing_preserves_commits_and_resumes(self):
        actual = full.compute_hashes
        calls = []
        def interrupt(image, methods):
            calls.append(1)
            if len(calls) == 3:
                raise RuntimeError('simulated interruption')
            return actual(image, methods)
        self.arguments[self.arguments.index('--workers') + 1] = '1'
        with patch.object(full, 'compute_hashes', side_effect=interrupt):
            with self.assertRaisesRegex(RuntimeError, 'simulated interruption'):
                self.quiet_run()
        with contextlib.closing(sqlite3.connect(self.output / 'hash_cache.sqlite')) as connection:
            self.assertEqual(connection.execute('SELECT COUNT(*) FROM images').fetchone()[0], 2)
        self.assertEqual(json.loads((self.output / 'run_manifest.json').read_text())['status'], 'stopped')
        self.quiet_run()
        self.assertEqual(json.loads((self.output / 'run_manifest.json').read_text())['status'], 'complete')

    def test_resume_rejects_changed_inputs(self):
        self.arguments.extend(['--algorithms', 'ahash', '--transform-suite', 'overlays'])
        self.quiet_run()
        (self.images / 'extra.png').write_bytes((self.images / 'im0.png').read_bytes())
        with self.assertRaisesRegex(ValueError, 'inventory changed'):
            self.quiet_run()


if __name__ == '__main__':
    unittest.main()
