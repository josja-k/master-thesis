import hashlib
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
from threadpoolctl import threadpool_limits

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hashes import math_hash as baseline
from hashes import math_hash_ablations as ablations
from hashes.math_hash_unaligned import math_hash as unaligned_hash


def diagram():
    image = np.full((149, 233, 3), 255, np.uint8)
    cv2.line(image, (11, 19), (214, 130), (0, 0, 0), 2)
    cv2.circle(image, (91, 72), 37, (100, 60, 20), 3)
    cv2.putText(image, "x+2", (139, 55), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (50, 50, 50), 1)
    return image


class MathHashAblationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        previous_threads = cv2.getNumThreads()
        cv2.setNumThreads(1)
        cls.addClassCleanup(cv2.setNumThreads, previous_threads)
        limits = threadpool_limits(limits=1)
        limits.__enter__()
        cls.addClassCleanup(limits.__exit__, None, None, None)

    def test_signatures_match_pre_consolidation_outputs_across_all_transforms(self):
        import main

        # Independent fingerprints captured before the shared-pipeline refactor.
        expected = {
            "aligned": "5fa65af822ab0081940b2876501c501e1aa4bbf74bbbc4f14d10d9033e77e05d",
            "unaligned": "90f15d774c3bba2753fcb537c21d6bc94d945002b4d0e3129d90d6836a5afd95",
            "math_hash_details_only": "92cdb0a0b1f2848f2965278abcd01c4f9e5dc60bddae4f457a907fd3b0d856e1",
            "math_hash_structure_only": "b749291f8d3b9d9670330113468b607dc403a3e94977bb0f682e2ea7b1cd07e3",
            "math_hash_no_alignment": "90f15d774c3bba2753fcb537c21d6bc94d945002b4d0e3129d90d6836a5afd95",
            "math_hash_no_power": "2666dde06f7131d3914eae62e170a051ab2c5b2a2fd6c3abf22768254f8dfdb5",
            "math_hash_no_extraction_blur": "4d8783e5bacf296bf6201aec8d87de4810624c53a8cccac07266209995a35a0a",
            "math_hash_no_tensor_smoothing": "5f644043e05be111440060b8e8e3e20b89fcc382f048ad15a17510a766183413",
            "math_hash_no_component_filter": "3b1f88519fcc2c88e8bb68448d1e74d586194e44c648db7b49805f9f7742214e",
            "math_hash_fixed_foreground": "7562299769757c26f35692e01aa230386846eb777f942b0a1555052d00c7c85f",
            "math_hash_dct": "1bfaa361a8f97fe6c63b03de3680d567451f817b396a1f21bf3dc4a05cab21a7",
            "math_hash_balanced_216": "fb0a469ca8e7d8da792d22f1620992b3d9dede7386c75e8e4163ef4971ff9233",
        }
        methods = {"aligned": baseline.math_hash, "unaligned": unaligned_hash,
                   **ablations.ABLATION_HASH_FUNCTIONS}
        digests = {name: hashlib.sha256() for name in methods}
        for _, image in main.generate_transformed_images(diagram(), "all"):
            for name, function in methods.items():
                digests[name].update(np.packbits(function(image)).tobytes())
        for name, digest in digests.items():
            with self.subTest(method=name):
                self.assertEqual(digest.hexdigest(), expected[name])

    def test_default_pipeline_and_branch_controls_match_baseline_across_all_transforms(self):
        import main

        baseline_pipeline = ablations.MathHashAblation()
        for transform, image in main.generate_transformed_images(diagram(), "all"):
            expected = baseline.math_hash(img=image)
            with self.subTest(transform=transform):
                np.testing.assert_array_equal(baseline_pipeline(image), expected)
                np.testing.assert_array_equal(ablations.ABLATION_HASH_FUNCTIONS["math_hash_structure_only"](image),
                                              expected[:216])
                np.testing.assert_array_equal(ablations.ABLATION_HASH_FUNCTIONS["math_hash_details_only"](image),
                                              expected[216:])
                np.testing.assert_array_equal(ablations.ABLATION_HASH_FUNCTIONS["math_hash_balanced_216"](image),
                                              np.r_[expected[:108], expected[216:324]])

    def test_single_branch_skips_unused_extraction(self):
        with patch.object(cv2, "Canny", side_effect=AssertionError("Unused structure branch")):
            ablations.ABLATION_HASH_FUNCTIONS["math_hash_details_only"](diagram())
        with patch.object(baseline, "_clean_extraction_mask", side_effect=AssertionError("Unused detail branch")):
            ablations.ABLATION_HASH_FUNCTIONS["math_hash_structure_only"](diagram())

    def test_no_power_equals_baseline_with_only_power_changed(self):
        image = diagram()
        with patch.object(baseline, "AROP_POWER", 1.0):
            expected = baseline.math_hash(image)
        np.testing.assert_array_equal(ablations.ABLATION_HASH_FUNCTIONS["math_hash_no_power"](image), expected)
        mask = np.random.default_rng(7).integers(0, 2, (31, 57), dtype=np.uint8) * 255
        raw = ablations.arop_features(mask, power=1.0)
        self.assertEqual(raw.sum(), np.count_nonzero(mask))
        np.testing.assert_array_equal(raw ** baseline.AROP_POWER, baseline.arop_features(mask))

    def test_smoothing_ablations_match_baseline_with_only_target_blurs_bypassed(self):
        image = diagram()
        blur = cv2.GaussianBlur
        for method, bypass, expected_count in (
            ("math_hash_no_extraction_blur", lambda img, kernel: kernel == (5, 5), 1),
            ("math_hash_no_tensor_smoothing", lambda img, kernel: img.dtype == np.float32, 6),
        ):
            calls = []

            def selective_blur(img, kernel, *args, **kwargs):
                if bypass(img, kernel):
                    calls.append(1)
                    return img
                return blur(img, kernel, *args, **kwargs)

            with self.subTest(method=method), patch.object(cv2, "GaussianBlur", side_effect=selective_blur):
                expected = baseline.math_hash(image)
            self.assertEqual(len(calls), expected_count)
            np.testing.assert_array_equal(ablations.ABLATION_HASH_FUNCTIONS[method](image), expected)

    def test_no_component_filter_equals_baseline_with_identity_cleanup_including_fallback(self):
        cases = [diagram(), np.full((35, 29, 3), 255, np.uint8)]
        with patch.object(baseline, "_clean_extraction_mask", side_effect=lambda mask: mask):
            expected = [baseline.math_hash(image) for image in cases]
        method = ablations.ABLATION_HASH_FUNCTIONS["math_hash_no_component_filter"]
        for image, reference in zip(cases, expected):
            np.testing.assert_array_equal(method(image), reference)

        # Under normal extraction blur an isolated dot forms a tiny dark island.
        aligned = np.full((256, 256), 255, np.uint8)
        aligned[100, 100] = 0
        config = ablations.MathHashAblation(extraction_blur=False, component_filter=False)
        kept = ablations._extract_branches(aligned, config)["details"]
        self.assertEqual(np.count_nonzero(kept), 1)
        self.assertFalse(baseline._clean_extraction_mask(kept).any())

    def test_fixed_foreground_equals_baseline_with_only_otsu_disabled(self):
        image = diagram()
        with patch.object(baseline, "USE_OTSU_THRESHOLD", False):
            expected = baseline.math_hash(image)
        np.testing.assert_array_equal(ablations.ABLATION_HASH_FUNCTIONS["math_hash_fixed_foreground"](image), expected)

    def test_no_alignment_preserves_unaligned_coordinates_masking_and_aspect_ratio(self):
        grey = np.full((128, 256), 240, np.uint8)
        grey[10:20, 30:50] = 20
        mask = np.zeros_like(grey)
        mask[10:20, 30:50] = 255
        actual = ablations.normalize_unaligned(grey, mask)
        expected = np.full((256, 256), 255, np.uint8)
        expected[74:84, 30:50] = 20
        np.testing.assert_array_equal(actual, expected)
        self.assertFalse(np.array_equal(actual, baseline.align_and_normalize(grey, mask)))
        np.testing.assert_array_equal(ablations.normalize_unaligned(grey, np.zeros_like(mask)),
                                      np.full((256, 256), 255, np.uint8))

        image = np.repeat(grey[..., None], 3, axis=2)
        with patch.object(baseline, "align_and_normalize", side_effect=ablations.normalize_unaligned):
            reference = baseline.math_hash(image)
        np.testing.assert_array_equal(ablations.ABLATION_HASH_FUNCTIONS["math_hash_no_alignment"](image), reference)

    def test_dct_matches_separable_opencv_transform_and_uses_216_non_dc_modes(self):
        shape = (baseline.M, baseline.N, baseline.O)
        basis = ablations._dct_basis(shape, 216)
        self.assertEqual(basis.shape, (216, 256))
        self.assertFalse(basis.flags.writeable)
        np.testing.assert_allclose(basis.sum(axis=1, dtype=np.float64), 0, atol=1e-6)
        np.testing.assert_allclose(basis.astype(np.float64) @ basis.T, np.eye(216), atol=1e-6)

        feature = np.random.default_rng(23).uniform(0, 100, 256).astype(np.float32)
        centered = feature - feature.mean()
        transformed = centered.reshape(shape)
        for axis in range(3):
            transformed = np.apply_along_axis(lambda values: cv2.dct(values[:, None])[:, 0], axis, transformed)
        modes = sorted(np.ndindex(shape), key=lambda mode: (
            sum((mode[axis] / shape[axis]) ** 2 for axis in range(3)), mode,
        ))[1:217]
        coefficients = np.array([transformed[mode] for mode in modes])
        np.testing.assert_allclose(centered @ basis.T, coefficients, rtol=2e-5, atol=2e-5)
        expected = coefficients > 1e-6 * np.linalg.norm(centered)
        np.testing.assert_array_equal(ablations.dct_bits(feature), expected)
        np.testing.assert_array_equal(ablations.dct_bits(feature * 4 + 17), expected)
        self.assertFalse(ablations.dct_bits(np.ones(256, np.float32)).any())

    def test_all_variants_are_deterministic_binary_preserve_inputs_and_support_tiny_images(self):
        rng = np.random.default_rng(11)
        for image in (diagram(), rng.integers(0, 256, (21, 37, 3), np.uint8),
                      np.full((1, 1, 3), 255, np.uint8), np.zeros((1, 2, 3), np.uint8)):
            original = image.copy()
            for name, method in ablations.ABLATION_HASH_FUNCTIONS.items():
                with self.subTest(name=name, shape=image.shape):
                    bits = method(image)
                    self.assertEqual(bits.shape, (len(method.branches) * method.branch_bits,))
                    self.assertEqual(bits.dtype, np.bool_)
                    np.testing.assert_array_equal(bits, method(image))
                    np.testing.assert_array_equal(image, original)
                    if np.all(image == 255):
                        self.assertFalse(bits.any())

    def test_concurrent_variants_match_serial_without_mutating_baseline_settings(self):
        settings = {name: value for name, value in vars(baseline).items() if name.isupper()}
        methods = list(ablations.ABLATION_HASH_FUNCTIONS.values())
        image = diagram()
        expected = [method(image) for method in methods]
        with ThreadPoolExecutor(max_workers=4) as executor:
            actual = list(executor.map(lambda method: method(image), methods * 2))
        for index, bits in enumerate(actual):
            np.testing.assert_array_equal(bits, expected[index % len(methods)])
        self.assertEqual(settings, {name: value for name, value in vars(baseline).items() if name.isupper()})


if __name__ == "__main__":
    unittest.main()
