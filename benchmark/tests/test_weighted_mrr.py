import sys
import unittest
from collections import Counter
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))
from benchmark_metrics import TRANSFORM_CATEGORIES, summarize_mrr


class WeightedMrrTests(unittest.TestCase):
    def test_categories_have_equal_weight_and_original_is_excluded(self):
        ranks = {("hash", transform): [1, 1]
                 for transform in TRANSFORM_CATEGORIES["Geometric"]}
        ranks.update({("hash", "logo_overlay_20p"): [2, 4],
                      ("hash", "original"): [1, 1]})
        result = summarize_mrr(ranks)["hash"]
        self.assertAlmostEqual(result["weighted MRR"], (1 + 0.375) / 2)
        self.assertAlmostEqual(result["MRR"], (12 + 0.375) / 13)
        ranks["hash", "original"] = [100, 100]
        self.assertEqual(summarize_mrr(ranks)["hash"]["weighted MRR"], result["weighted MRR"])

    def test_transformations_are_averaged_before_categories(self):
        result = summarize_mrr({("hash", "5p_right_crop"): [1],
                                ("hash", "rotation_2deg"): [2, 2, 2],
                                ("hash", "logo_overlay_20p"): [4]})["hash"]
        self.assertAlmostEqual(result["weighted MRR"], (0.75 + 0.25) / 2)
        self.assertAlmostEqual(result["MRR"], 2.75 / 5)

    def test_weighted_recall_averages_transformations_then_categories(self):
        ranks = {("hash", "5p_right_crop"): [1],
                 ("hash", "rotation_2deg"): [6, 6, 6],
                 ("hash", "logo_overlay_20p"): [5],
                 ("hash", "original"): [100]}
        result = summarize_mrr(ranks)["hash"]
        self.assertEqual(result["weighted Recall@5"], .75)
        self.assertAlmostEqual(result["Recall@5"], 2 / 6)
        self.assertEqual(result["Recall@5 by category"]["Geometric"], .5)
        ranks["hash", "original"] = [1]
        self.assertEqual(summarize_mrr(ranks)["hash"]["weighted Recall@5"], .75)

    def test_all_five_categories_and_multiple_methods(self):
        ranks = {}
        for index, (category, transforms) in enumerate(TRANSFORM_CATEGORIES.items(), 1):
            for transform in transforms:
                ranks["first", transform] = [index]
                ranks["second", transform] = [1]
        result = summarize_mrr(ranks)
        self.assertAlmostEqual(result["first"]["weighted MRR"], sum(1 / n for n in range(1, 6)) / 5)
        self.assertEqual(result["second"]["weighted MRR"], 1)

    def test_original_only_has_no_weighted_score(self):
        import math
        result = summarize_mrr({("hash", "original"): [1]})["hash"]
        self.assertEqual(result["MRR"], 1)
        self.assertTrue(math.isnan(result["weighted MRR"]))

    def test_suite_mapping_is_complete_and_unique(self):
        import main
        names = [name for transforms in TRANSFORM_CATEGORIES.values() for name in transforms]
        self.assertEqual(Counter(names), Counter(main.transformation_names("all")))

    def test_unknown_empty_and_invalid_ranks_are_rejected(self):
        for ranks, error in [({("hash", "new_transform"): [1]}, KeyError),
                             ({("hash", "original"): []}, ValueError),
                             ({("hash", "original"): [0]}, ValueError)]:
            with self.subTest(ranks=ranks), self.assertRaises(error):
                summarize_mrr(ranks)


if __name__ == "__main__":
    unittest.main()
