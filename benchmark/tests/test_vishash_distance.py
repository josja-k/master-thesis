import importlib.util
import sys
import unittest
from pathlib import Path

import numpy as np

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
from benchmark_distances import scaled_euclidean, roc_counts
import main

spec = importlib.util.spec_from_file_location('full_distance_test', PROJECT / 'benchmarks/run_full_dataset_benchmark.py')
full = importlib.util.module_from_spec(spec)
spec.loader.exec_module(full)


class VisHashDistanceTests(unittest.TestCase):
    def test_upstream_formula_zero_cases_and_signed_levels(self):
        rng = np.random.default_rng(456)
        reference_set = rng.integers(-3, 4, (17, 144), dtype=np.int8)
        reference_set[0] = 0
        reference_set[1] = reference_set[2]
        queries = reference_set[[0, 2, 5]].copy()
        queries[2, :40] = -3
        expected = np.empty((3, 17))
        for i, a in enumerate(queries.astype(float)):
            for j, b in enumerate(reference_set.astype(float)):
                denominator = np.linalg.norm(a) + np.linalg.norm(b)
                expected[i, j] = np.linalg.norm(a - b) / denominator if denominator else 0
        np.testing.assert_array_equal(scaled_euclidean(queries, reference_set), expected)
        self.assertEqual(expected[0, 0], 0)
        np.testing.assert_array_equal(expected[0, 1:], 1)
        targets = np.array([0, 2, 5])
        positives = expected[np.arange(3), targets]
        negatives = expected[np.arange(17)[None, :] != targets[:, None]]
        for chunk in (1, 4, 50):
            actual = full.evaluate_batch(full.encode_hashes(queries, 'vishash'),
                                         full.encode_hashes(reference_set, 'vishash'), targets, 'vishash', 144, chunk)
            np.testing.assert_array_equal(actual['positive'], positives)
            np.testing.assert_array_equal(actual['ranks'], (expected <= positives[:, None]).sum(axis=1))
            np.testing.assert_array_equal(actual['best_ranks'], 1 + (expected < positives[:, None]).sum(axis=1))
            support, counts = np.unique(negatives, return_counts=True)
            np.testing.assert_array_equal(actual['negative_support'], support)
            np.testing.assert_array_equal(actual['negative'], counts)
            np.testing.assert_array_equal(actual['nearest_index'], expected.argmin(axis=1))
            unrelated = expected.copy()
            unrelated[np.arange(3), targets] = np.inf
            np.testing.assert_array_equal(actual['negative_index'], unrelated.argmin(axis=1))
            for i, target in enumerate(targets):
                rank, distance, _ = main.rank_hash(queries[i], reference_set, target, method='vishash')
                self.assertEqual(rank, actual['ranks'][i])
                self.assertEqual(distance, positives[i])

    def test_real_roc_matches_threshold_enumeration_with_ties(self):
        positive = np.array([0, .1251, .1251, .9, 1])
        negative = np.array([0, .125, .1251, .1251, .3, .6, 1, 1])
        thresholds = np.union1d(positive, negative)
        tpr = np.r_[0, [(positive <= t).mean() for t in thresholds]]
        fpr = np.r_[0, [(negative <= t).mean() for t in thresholds]]
        unique = np.unique(fpr)
        best = np.array([tpr[fpr == x].max() for x in unique])
        support, counts = np.unique(negative, return_counts=True)
        _, pc, nc = roc_counts(positive, support, counts)
        for target in (0, .001, .01, .2, .5, 1):
            expected = np.interp(target, unique, best)
            self.assertEqual(main.tpr_at_fpr(positive, negative, target), expected)
            self.assertEqual(main.tpr_at_fpr_from_histograms(pc, nc, target), expected)

    def test_streamed_checkpoint_merge_preserves_ranks_and_exact_thresholds(self):
        rng = np.random.default_rng(90)
        reference_set = rng.integers(-3, 4, (17, 144), dtype=np.int8)
        queries = reference_set.copy()
        queries[:, :24] = 0
        expected = full.evaluate_batch(queries, reference_set, np.arange(17), 'vishash', 144, 4)
        records = (full.evaluate_batch(queries[start:start + 3], reference_set,
                                       np.arange(start, min(start + 3, 17)), 'vishash', 144, 4)
                   for start in range(0, 17, 3))
        actual = full.combine_batches(records, 'vishash')
        for key in expected:
            np.testing.assert_array_equal(actual[key], expected[key])


if __name__ == '__main__':
    unittest.main()
