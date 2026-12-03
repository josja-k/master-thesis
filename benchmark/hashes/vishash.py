import cv2

from vendor.vishash.vishash import ImageSignature


def vishash(img):
    """Return VisHash's 144 signed levels from an OpenCV BGR image."""
    image = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    return ImageSignature().generate_signature(image).ravel()
