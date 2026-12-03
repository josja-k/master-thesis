import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import imagehash
import numpy as np
import pdqhash
from PIL import Image


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hashes.ahash import ahash
from hashes.dhash import dhash
from hashes.pdq import pdq
from hashes.pdq_aligned import pdq_aligned
from hashes.pdq_vishash_aligned import pdq_vishash_aligned
from hashes import math_hash
from hashes.phash import phash
from hashes.vishash import vishash
from vendor.vishash.vishash import ImageSignature


class LibraryHashTests(unittest.TestCase):
    def setUp(self):
        # Asymmetric color content detects accidental BGR/RGB channel swaps.
        rng = np.random.default_rng(42)
        self.rgb = rng.integers(0, 256, (96, 128, 3), dtype=np.uint8)
        self.rgb[:48, :64] = (255, 0, 0)
        self.rgb[48:, 64:] = (0, 0, 255)
        self.bgr = self.rgb[..., ::-1].copy()

    def test_imagehash_methods_match_library_at_default_and_custom_sizes(self):
        for function, library_function in (
            (ahash, imagehash.average_hash),
            (dhash, imagehash.dhash),
            (phash, imagehash.phash),
        ):
            for size in (8, 16):
                with self.subTest(method=function.__name__, size=size):
                    original = self.bgr.copy()
                    result = function(self.bgr) if size == 8 else function(self.bgr, hash_size=size)
                    expected = library_function(Image.fromarray(self.rgb), hash_size=size)
                    self.assertEqual(result.shape, (size * size,))
                    self.assertEqual(result.dtype, np.bool_)
                    np.testing.assert_array_equal(result, expected.hash.ravel())
                    np.testing.assert_array_equal(self.bgr, original)

    def test_pdq_matches_library_and_returns_only_256_bits(self):
        original = self.bgr.copy()
        expected, _quality = pdqhash.compute(self.rgb)
        result = pdq(self.bgr)
        self.assertEqual(result.shape, (256,))
        self.assertEqual(result.dtype, np.bool_)
        np.testing.assert_array_equal(result, expected)
        np.testing.assert_array_equal(self.bgr, original)

    def test_all_methods_are_deterministic_for_blank_and_cropped_images(self):
        # Crops from main.py can be non-contiguous views.
        images = (np.full((64, 80, 3), 255, dtype=np.uint8), self.bgr[:, 8:-8])
        for function in (ahash, dhash, phash, pdq, pdq_aligned, pdq_vishash_aligned, vishash):
            for image in images:
                with self.subTest(method=function.__name__, shape=image.shape):
                    first = function(image)
                    second = function(image)
                    np.testing.assert_array_equal(first, second)
                    self.assertEqual(np.count_nonzero(first != second), 0)

    def test_pdq_aligned_matches_pdq_on_mathhash_aligned_images(self):
        # A smaller limit exercises the same downscaling used for large inputs.
        with patch.object(math_hash, 'MAX_INPUT_DIMENSION', 64):
            for image in (self.bgr, self.bgr[:, 8:-8], np.full_like(self.bgr, 255)):
                with self.subTest(shape=image.shape):
                    original = image.copy()
                    grey = math_hash._limit_input_dimension(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY))
                    aligned = math_hash.align_and_normalize(grey, math_hash.threshold_foreground(grey))
                    expected, _quality = pdqhash.compute(cv2.cvtColor(aligned, cv2.COLOR_GRAY2RGB))
                    result = pdq_aligned(image)
                    self.assertEqual(result.shape, (256,))
                    self.assertEqual(result.dtype, np.bool_)
                    np.testing.assert_array_equal(result, expected)
                    np.testing.assert_array_equal(image, original)

    def test_pdq_aligned_ignores_added_white_margins(self):
        image = np.full((80, 100, 3), 255, dtype=np.uint8)
        cv2.rectangle(image, (12, 17), (65, 59), (0, 0, 0), 3)
        cv2.line(image, (20, 25), (55, 43), (60, 60, 60), 2)
        padded = cv2.copyMakeBorder(image, 31, 9, 17, 42, cv2.BORDER_CONSTANT, value=(255, 255, 255))
        np.testing.assert_array_equal(pdq_aligned(image), pdq_aligned(padded))

    def test_pdq_vishash_aligned_matches_upstream_crop_then_pdq(self):
        diagram = np.full((113, 167, 3), 255, dtype=np.uint8)
        cv2.rectangle(diagram, (42, 28), (113, 79), (20, 60, 120), 3)
        cv2.line(diagram, (53, 40), (98, 61), (210, 40, 15), 2)
        images = (self.bgr, self.bgr[:, 8:-8], diagram,
                  np.full_like(self.bgr, 255), np.zeros((1, 1, 3), dtype=np.uint8),
                  np.full((1, 19, 3), 128, dtype=np.uint8))
        for image in images:
            with self.subTest(shape=image.shape):
                original = image.copy()
                rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
                signature = ImageSignature()
                signature.preprocess_image(rgb)
                (top, bottom), (left, right) = signature.crop_image()
                if image is diagram:
                    self.assertGreater(top, 0)
                    self.assertGreater(left, 0)
                    self.assertLess(bottom, image.shape[0])
                    self.assertLess(right, image.shape[1])
                expected, _quality = pdqhash.compute(rgb[top:bottom, left:right])
                result = pdq_vishash_aligned(image)
                self.assertEqual(result.shape, (256,))
                self.assertEqual(result.dtype, np.bool_)
                np.testing.assert_array_equal(result, expected)
                np.testing.assert_array_equal(image, original)

    def test_vishash_preserves_upstream_signed_levels_and_input(self):
        original = self.bgr.copy()
        result = vishash(self.bgr)
        expected = ImageSignature().generate_signature(self.rgb)
        self.assertEqual(result.shape, (144,))
        np.testing.assert_array_equal(result, expected)
        self.assertTrue(np.any(result < 0))
        self.assertTrue(np.any(result > 1))
        np.testing.assert_array_equal(self.bgr, original)

    def test_vishash_uses_fresh_state_for_different_image_sizes(self):
        expected = vishash(self.bgr)
        vishash(cv2.resize(self.bgr, (48, 32)))
        np.testing.assert_array_equal(vishash(self.bgr), expected)


if __name__ == "__main__":
    unittest.main()
