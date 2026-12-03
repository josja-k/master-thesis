import cv2
import numpy as np
import pdqhash


def pdq(img):
    """Return PDQ's 256-bit perceptual hash from an OpenCV BGR image."""
    image = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    hash_vector, _quality = pdqhash.compute(image)
    return np.asarray(hash_vector, dtype=np.bool_).ravel()
