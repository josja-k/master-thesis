"""Check optimized benchmark hashes against direct algorithm calls."""
import sys
import unittest
from pathlib import Path

import cv2
import numpy as np
from threadpoolctl import threadpool_limits

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hashes.math_hash_ablations import MathHashAblation
import run_thesis_benchmarks as runner


class SharedPreprocessingTests(unittest.TestCase):
    def test_final_benchmark_hashes_match_direct_calls_with_both_preprocessing_modes(self):
        previous_threads = cv2.getNumThreads()
        cv2.setNumThreads(1)
        self.addCleanup(cv2.setNumThreads, previous_threads)
        image = np.full((149, 233, 3), 255, np.uint8)
        cv2.line(image, (11, 19), (214, 130), (0, 0, 0), 2)
        cv2.circle(image, (91, 72), 37, (100, 60, 20), 3)
        cv2.putText(image, 'x+2', (139, 55), cv2.FONT_HERSHEY_SIMPLEX, .7, (50, 50, 50), 1)
        transforms = {'original', '10p_right_shift', 'contrast_0_5', 'gaussian_noise_10', 'jpeg_30'}
        checked = set()
        with threadpool_limits(limits=1), runner.no_blur_registry():
            methods = {name: runner.full.HASH_FUNCTIONS[name] for name in runner.MAIN_METHODS}
            direct = dict(methods)
            direct['math_hash_256'] = MathHashAblation(
                foreground_alignment=False, extraction_blur=False, branch_bits=128)
            for transform, query in runner.full.benchmark.generate_transformed_images(image, 'all'):
                if transform not in transforms:
                    continue
                expected = {method: np.asarray(function(query)).ravel() for method, function in direct.items()}
                for shared in (False, True):
                    actual, _, _ = runner.full.compute_hashes(query, methods, shared_preprocessing=shared)
                    for method in methods:
                        with self.subTest(transform=transform, method=method, shared=shared):
                            np.testing.assert_array_equal(actual[method], expected[method])
                checked.add(transform)
        self.assertEqual(checked, transforms)


if __name__ == '__main__':
    unittest.main()
