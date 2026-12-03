import cv2
import imagehash
from PIL import Image


def ahash(img, hash_size=8):
    """Return ImageHash's average hash as flat bits from an OpenCV BGR image."""
    image = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    return imagehash.average_hash(image, hash_size=hash_size).hash.ravel()
