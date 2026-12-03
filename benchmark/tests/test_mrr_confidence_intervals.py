import csv
import importlib.util
import contextlib
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np


SCRIPT = Path(__file__).resolve().parents[1] / "benchmarks" / "mrr_confidence_intervals.py"
spec = importlib.util.spec_from_file_location("mrr_confidence_intervals", SCRIPT)
analysis = importlib.util.module_from_spec(spec)
spec.loader.exec_module(analysis)


class MrrConfidenceIntervalTests(unittest.TestCase):
    def write_csv(self, directory, rows):
        path = Path(directory) / "ranks.csv"
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["hash_function", "image_id", "transform", "rank"])
            writer.writerows(rows)
        return path

    def test_bootstrap_keeps_correlated_transformations_together(self):
        # Each image has twenty identical outcomes. Resampling forty query rows
        # independently would falsely narrow the interval around 0.75.
        transforms = [f"transform_{index}" for index in range(20)]
        rows = [("hash", image, transform, rank)
                for image, rank in [("a", 1), ("b", 2)]
                for transform in transforms]
        with tempfile.TemporaryDirectory(dir=SCRIPT.parent) as directory:
            path = self.write_csv(directory, rows)
            scores, _, _ = analysis.load_image_scores(path, ["hash"], transforms, 2)
        point, lower, upper = analysis.bootstrap_intervals(scores, seed=42)
        np.testing.assert_allclose(point, [0.75])
        np.testing.assert_allclose(lower, [0.5])
        np.testing.assert_allclose(upper, [1.0])

    def test_original_exclusion_and_balanced_average(self):
        rows = [("hash", "a", "original", 1), ("hash", "a", "crop", 1),
                ("hash", "a", "blur", 2), ("hash", "b", "original", 1),
                ("hash", "b", "crop", 2), ("hash", "b", "blur", 2)]
        with tempfile.TemporaryDirectory(dir=SCRIPT.parent) as directory:
            path = self.write_csv(directory, rows)
            scores, images, selected = analysis.load_image_scores(
                path, ["hash"], ["original", "crop", "blur"], 2,
            )
            inclusive, _, _ = analysis.load_image_scores(
                path, ["hash"], ["original", "crop", "blur"], 2, True,
            )
        self.assertEqual(images, ["a", "b"])
        self.assertEqual(selected, ["crop", "blur"])
        self.assertAlmostEqual(float(scores.mean()), 0.625)
        self.assertAlmostEqual(float(inclusive.mean()), 0.75)

    def test_incomplete_duplicate_and_invalid_ranks_are_rejected(self):
        valid = [("hash", "a", "crop", 1), ("hash", "b", "crop", 2)]
        cases = [valid[:1], valid + valid[:1],
                 [("hash", "a", "crop", 0), valid[1]]]
        with tempfile.TemporaryDirectory(dir=SCRIPT.parent) as directory:
            for rows in cases:
                with self.subTest(rows=rows):
                    path = self.write_csv(directory, rows)
                    with self.assertRaises(ValueError):
                        analysis.load_image_scores(path, ["hash"], ["crop"], 2)

    def test_constant_scores_and_reproducibility(self):
        scores = np.array([[1.0, 0.5], [1.0, 0.5], [1.0, 0.5]])
        first = analysis.bootstrap_intervals(scores, resamples=1_000, seed=7)
        second = analysis.bootstrap_intervals(scores, resamples=1_000, seed=7)
        for value, repeated in zip(first, second):
            np.testing.assert_array_equal(value, [1.0, 0.5])
            np.testing.assert_array_equal(value, repeated)

    def test_category_weights_match_thesis_for_both_metrics(self):
        transforms = ['original', 'crop', 'shift', 'light']
        categories = {'Original': ['original'], 'Geometric': ['crop', 'shift'], 'Photometric': ['light']}
        # Unequal category sizes distinguish equal-category from equal-transform weighting.
        ranks = np.tile(np.array([1, 1, 2, 6])[None, :, None], (6, 1, 1))
        scores, selected, weights = analysis.image_metrics(ranks, transforms, categories)
        self.assertEqual(selected, ['crop', 'shift', 'light'])
        self.assertEqual(weights, {'crop': .25, 'shift': .25, 'light': .5})
        np.testing.assert_allclose(scores[:, 0, 0], 11 / 24)
        np.testing.assert_allclose(scores[:, 0, 1], .5)
        unweighted, _, _ = analysis.image_metrics(ranks, transforms, categories, 'transformation')
        self.assertNotAlmostEqual(float(scores[0, 0, 0]), float(unweighted[0, 0, 0]))
        # The original self-query must never affect category-weighted scores.
        ranks[:, 0] = 6
        changed, _, _ = analysis.image_metrics(ranks, transforms, categories)
        np.testing.assert_array_equal(changed, scores)

    def test_paired_intervals_preserve_covariance_and_difference_direction(self):
        # Individual intervals overlap, but the method difference is constant.
        a = np.array([.1, .3, .5, .8])
        scores = np.stack((a, a + .1), axis=1)[..., None]
        results, paired = analysis.summarize_bootstrap(scores, ['a', 'b'], ['weighted MRR'], seed=11)
        self.assertLess(results[1]['ci_lower'], results[0]['ci_upper'])
        for key in ('difference', 'ci_lower', 'ci_upper'):
            self.assertAlmostEqual(paired[0][key], -.1)
        _, reversed_pairs = analysis.summarize_bootstrap(scores[:, ::-1], ['b', 'a'], ['weighted MRR'], seed=11)
        for key in ('difference', 'ci_lower', 'ci_upper'):
            self.assertAlmostEqual(reversed_pairs[0][key], .1)

    def test_exclusions_reweight_retained_transformations_and_categories(self):
        transforms = ['original', 'crop', 'shift', 'light']
        categories = {'Original': ['original'], 'Geometric': ['crop', 'shift'], 'Photometric': ['light']}
        ranks = np.tile(np.array([1, 1, 2, 6])[None, :, None], (6, 1, 1))
        scores, selected, weights = analysis.image_metrics(
            ranks, transforms, categories, exclude_transformations=['shift'])
        self.assertEqual(selected, ['crop', 'light'])
        self.assertEqual(weights, {'crop': .5, 'light': .5})
        np.testing.assert_allclose(scores[:, 0, 0], 7 / 12)
        np.testing.assert_allclose(scores[:, 0, 1], .5)
        # Dropping the last transformation in a category removes that category.
        scores, _, weights = analysis.image_metrics(
            ranks, transforms, categories, exclude_transformations=['light'])
        self.assertEqual(weights, {'crop': .5, 'shift': .5})
        np.testing.assert_allclose(scores[:, 0, 0], .75)
        np.testing.assert_allclose(scores[:, 0, 1], 1)
        scores, _, weights = analysis.image_metrics(
            ranks, transforms, categories, weighting='transformation', exclude_transformations=['shift'])
        self.assertEqual(weights, {'crop': .5, 'light': .5})
        np.testing.assert_allclose(scores[:, 0, 0], 7 / 12)

    def test_unknown_duplicate_and_empty_exclusions_are_rejected(self):
        ranks = np.ones((2, 2, 1), dtype=int)
        for exclusions, message in ((['typo'], 'not in saved suite'),
                                    (['crop', 'crop'], 'duplicates'), (['crop'], 'No transformations')):
            with self.subTest(exclusions=exclusions), self.assertRaisesRegex(ValueError, message):
                analysis.image_metrics(ranks, ['original', 'crop'], {'Geometric': ['crop']},
                                       exclude_transformations=exclusions)

    def test_paired_distribution_matches_manual_source_image_resampling(self):
        scores = np.array([[[.2, .3], [.6, .7]], [[.4, .8], [.1, .2]], [[.9, 1], [.7, .8]]])
        samples = analysis.bootstrap_samples(scores, resamples=500, seed=18)
        rng = np.random.default_rng(18)
        indices = rng.integers(0, 3, size=(500, 3))
        expected = scores[indices].mean(axis=1)
        np.testing.assert_array_equal(samples, expected)
        _, paired = analysis.summarize_bootstrap(scores, ['a', 'b'], ['mrr', 'recall'], resamples=500, seed=18)
        expected_bounds = np.quantile(expected[:, 0] - expected[:, 1], [.025, .975], axis=0)
        for index, row in enumerate(paired):
            np.testing.assert_allclose([row['ci_lower'], row['ci_upper']], expected_bounds[:, index])

    def test_unknown_duplicate_and_original_categories_are_rejected(self):
        ranks = np.ones((2, 1, 1), dtype=int)
        for categories in ({}, {'A': ['crop'], 'B': ['crop']}, {'Original': ['crop']}):
            with self.subTest(categories=categories), self.assertRaises(ValueError):
                analysis.image_metrics(ranks, ['crop'], categories)

    def test_single_completed_run_and_filtered_incomplete_suite_agree(self):
        with tempfile.TemporaryDirectory(dir=SCRIPT.parent) as directory:
            root = Path(directory)
            child = root / 'math_validation'
            child.mkdir()
            methods, transforms = ['a', 'b'], ['original', 'crop', 'shift', 'light']
            categories = {'Original': ['original'], 'Geometric': ['crop', 'shift'], 'Photometric': ['light']}
            rows = [(method, str(image), transform, rank)
                    for image in range(6) for method, ranks in [('a', [1, 1, 2, 6]), ('b', [1, 2, 2, 3])]
                    for transform, rank in zip(transforms, ranks)]
            path = self.write_csv(child, rows)
            path.rename(child / 'hash_results.csv')
            path = child / 'hash_results.csv'
            child_manifest = dict(status='complete', dataset='math', split='validation',
                config=dict(algorithms=methods, transformations=transforms, transform_suite='all'),
                images=[dict(image_id=str(i)) for i in range(6)], transform_categories=categories)
            (child / 'run_manifest.json').write_text(json.dumps(child_manifest))
            (child / 'metrics.json').write_text(json.dumps({'aggregate': {
                'a': {'weighted MRR': 11/24, 'weighted Recall@5': .5},
                'b': {'weighted MRR': 5/12, 'weighted Recall@5': 1.0}}}))
            root_manifest = dict(dataset_order=['math', 'flickr'], splits=['validation', 'test'], split=None,
                algorithms=methods, transformations=transforms, transform_categories=categories,
                outputs=[dict(dataset='math', split='validation', images=6, csv='math_validation/hash_results.csv',
                              csv_sha256=hashlib.sha256(path.read_bytes()).hexdigest())])
            (root / 'run_manifest.json').write_text(json.dumps(root_manifest))
            before = path.read_bytes()
            with contextlib.redirect_stdout(io.StringIO()):
                analysis.main([str(child), '--output-prefix', str(root / 'single')])
                analysis.main([str(root), '--datasets', 'math', '--splits', 'validation',
                               '--output-prefix', str(root / 'filtered')])
            single = json.loads((root / 'single.json').read_text())
            filtered = json.loads((root / 'filtered.json').read_text())
            self.assertEqual(single['results'], filtered['results'])
            self.assertEqual(single['paired_differences'], filtered['paired_differences'])
            self.assertEqual(single['settings']['resamples'], 10_000)
            self.assertEqual(single['settings']['confidence'], .95)
            self.assertTrue(single['inputs'][0]['benchmark_metrics_verified'])
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(len(single['results']), 4)
            self.assertEqual(len(single['paired_differences']), 2)
            with (root / 'single.paired.csv').open(newline='') as handle:
                self.assertEqual(len(list(csv.DictReader(handle))), 2)
            self.assertIn('| Split |', (root / 'single.md').read_text())
            for prefix in ('single', 'filtered'):
                figures = root / f'{prefix}_figures'
                expected = {f'math_validation_{chart}.{extension}'
                            for chart in ('score_intervals', 'score_heatmap',
                                          'pairwise_heatmap', 'pairwise_intervals')
                            for extension in ('png', 'svg')}
                self.assertEqual({path.name for path in figures.iterdir()}, expected)
                self.assertTrue(all(path.stat().st_size > 0 for path in figures.iterdir()))
            with contextlib.redirect_stdout(io.StringIO()):
                analysis.main([str(child), '--exclude-transformations', 'light'])
            excluded_path = child / 'mrr_confidence_intervals_excluding_light.json'
            self.assertTrue((child / 'mrr_confidence_intervals_excluding_light_figures'
                             / 'math_validation_score_intervals.png').is_file())
            excluded = json.loads(excluded_path.read_text())
            self.assertEqual(excluded['settings']['exclude_transformations'], ['light'])
            self.assertEqual(excluded['inputs'][0]['transformations'], ['crop', 'shift'])
            self.assertTrue(excluded['inputs'][0]['baseline_benchmark_metrics_verified'])
            self.assertFalse(excluded['inputs'][0]['benchmark_metrics_verified'])
            excluded_estimates = {(r['method'], r['metric']): r['estimate'] for r in excluded['results']}
            self.assertAlmostEqual(excluded_estimates['a', 'weighted MRR'], .75)
            self.assertAlmostEqual(excluded_estimates['b', 'weighted MRR'], .5)
            self.assertAlmostEqual(excluded_estimates['a', 'weighted Recall@5'], 1)
            self.assertEqual(excluded['inputs'][0]['bootstrap_spawn_key'], single['inputs'][0]['bootstrap_spawn_key'])
            self.assertEqual(json.loads((root / 'single.json').read_text()), single)
            self.assertEqual(path.read_bytes(), before)
            # Excluding a transformation must not bypass validation of its saved rows.
            path.write_text(path.read_text().replace('a,0,light,6', 'a,0,light,0'))
            with self.assertRaisesRegex(ValueError, 'outside reference set'), contextlib.redirect_stdout(io.StringIO()):
                analysis.main([str(child), '--exclude-transformations', 'light'])
            path.write_bytes(before)
            with self.assertRaisesRegex(ValueError, 'overwrite benchmark inputs'), contextlib.redirect_stdout(io.StringIO()):
                analysis.main([str(child), '--output-prefix', str(child / 'hash_results')])
            with self.assertRaisesRegex(ValueError, 'No completed output'):
                analysis.collect_runs(root)
            path.write_text(path.read_text() + '\n')
            with self.assertRaisesRegex(ValueError, 'checksum'), contextlib.redirect_stdout(io.StringIO()):
                analysis.main([str(root), '--datasets', 'math', '--splits', 'validation'])

    def test_csv_metadata_and_image_identity_are_validated(self):
        with tempfile.TemporaryDirectory(dir=SCRIPT.parent) as directory:
            path = self.write_csv(directory, [('a', 'x', 'crop', 1), ('a', 'y', 'crop', 2)])
            with self.assertRaisesRegex(ValueError, 'source IDs'):
                analysis.load_rank_grid(path, ['a'], ['crop'], 2, image_ids=['x', 'z'])
            path.write_text('hash_function,image_id,transform,rank,dataset,split,category\n'
                            'a,x,crop,1,math,validation,Geometric\n'
                            'a,y,crop,2,math,validation,Geometric\n')
            with self.assertRaisesRegex(ValueError, 'unexpected dataset'):
                analysis.load_rank_grid(path, ['a'], ['crop'], 2, dataset='flickr')
            with self.assertRaisesRegex(ValueError, 'category disagrees'):
                analysis.load_rank_grid(path, ['a'], ['crop'], 2, categories={'Photometric': ['crop']})


if __name__ == "__main__":
    unittest.main()
