"""PDQ applied after MathHash's foreground alignment and normalization."""

import cv2

from hashes import math_hash
from hashes.pdq import pdq


def pdq_aligned(img):
    """Return 256 PDQ bits from a MathHash-aligned OpenCV BGR image."""
    greyscale = math_hash._limit_input_dimension(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
    aligned = math_hash.align_and_normalize(
        greyscale, math_hash.threshold_foreground(greyscale),
    )
    return pdq(cv2.cvtColor(aligned, cv2.COLOR_GRAY2BGR))
