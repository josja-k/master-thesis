import cv2

from hashes.pdq import pdq
from vendor.vishash.vishash import ImageSignature


def pdq_vishash_aligned(img):
    """Return 256 PDQ bits from a VisHash-cropped OpenCV BGR image."""
    signature = ImageSignature()
    signature.preprocess_image(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    (top, bottom), (left, right) = signature.crop_image()
    return pdq(img[top:bottom, left:right])
