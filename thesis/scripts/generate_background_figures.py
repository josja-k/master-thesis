"""Generate the figures for the presentation's background slides.

Writes, to thesis/presentation/figures/background/:
- sine-{original,transformed,axis-labels}.png: the sine figure from the hard-negative set,
  a content-preserving copy made here (shift, lower contrast, JPEG), and the set's
  axis-label edit
- <name>-ahash-{grey,small,bits}.png: aHash stages for a figure and a photograph
and prints the % match per algorithm that the trade-off slides quote, using the
benchmark's own hash and distance functions. Run it with the repo's .venv.
"""
import io
import shutil
import sys
from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

THESIS_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = THESIS_ROOT.parent
sys.path.insert(0, str(REPO_ROOT / 'benchmark'))
from benchmark_distances import scaled_euclidean  # noqa: E402
from hashes.ahash import ahash  # noqa: E402
from hashes.pdq import pdq  # noqa: E402
from hashes.vishash import vishash  # noqa: E402
from run_thesis_benchmarks import REFERENCE  # noqa: E402

ASSETS = THESIS_ROOT / 'contents/results/assets'
FIGURES = THESIS_ROOT / 'presentation/figures'
OUTPUT = FIGURES / 'background'
UPSCALE = 256  # Display size of the 8 × 8 grids, nearest-neighbour so cells stay sharp.
# The thesis's headline MathHash: 432 bits, unaligned, no extraction blur.
ALGORITHMS = {'aHash': ahash, 'PDQ': pdq, 'VisHash': vishash,
              'MathHash': replace(REFERENCE, foreground_alignment=False)}


def near_duplicate(image):
    """A content-preserving edit: shift, lower contrast, JPEG at low quality."""
    image = image.convert('RGB')
    width, height = image.size
    shifted = Image.new('RGB', image.size, 'white')
    shifted.paste(image.resize((int(width * 0.9), int(height * 0.9))), (int(width * 0.08), int(height * 0.06)))
    faded = Image.blend(shifted, Image.new('RGB', image.size, (235, 235, 235)), 0.35)
    buffer = io.BytesIO()
    faded.save(buffer, 'JPEG', quality=15)
    return Image.open(buffer).convert('RGB')


def ahash_stages(image, name):
    """Save the three aHash stages, mirroring imagehash.average_hash."""
    grey = image.convert('L')
    small = grey.resize((8, 8), Image.Resampling.LANCZOS)
    pixels = list(small.tobytes())
    average = sum(pixels) / len(pixels)
    bits = Image.new('L', (8, 8))
    bits.putdata([255 if value > average else 0 for value in pixels])
    grey.save(OUTPUT / f'{name}-ahash-grey.png')
    small.resize((UPSCALE, UPSCALE), Image.Resampling.NEAREST).save(OUTPUT / f'{name}-ahash-small.png')
    ImageOps.expand(bits.resize((UPSCALE, UPSCALE), Image.Resampling.NEAREST), border=2, fill=128) \
        .save(OUTPUT / f'{name}-ahash-bits.png')
    # Contrast of the 8 × 8 image: how much there is to threshold on.
    print(f'{name}: 8x8 grey range {min(pixels)}-{max(pixels)}, mean {average:.0f}')


def print_matches():
    """% match = 1 - normalised distance, with each algorithm's benchmark distance."""
    names = ('original', 'transformed', 'axis-labels')
    images = {name: cv2.imread(str(OUTPUT / f'sine-{name}.png')) for name in names}
    for variant in names[1:]:
        scores = {}
        for name, method in ALGORITHMS.items():
            a, b = method(images['original']), method(images[variant])
            # VisHash's scaled Euclidean distance already lies in [0, 1]; the rest are binary.
            if name == 'VisHash':
                distance = scaled_euclidean([a], [b])[0, 0]
            else:
                distance = np.mean(np.asarray(a).ravel() != np.asarray(b).ravel())
            scores[name] = 1 - distance
        print(f'Original vs {variant}: ' + ', '.join(f'{name} {100 * match:.0f}%' for name, match in scores.items()))


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ASSETS / 'hard-negative-sine-original.png', OUTPUT / 'sine-original.png')
    shutil.copy2(ASSETS / 'hard-negative-sine-axis-labels.png', OUTPUT / 'sine-axis-labels.png')
    near_duplicate(Image.open(ASSETS / 'hard-negative-sine-original.png')).save(OUTPUT / 'sine-transformed.png')
    print_matches()
    ahash_stages(Image.open(FIGURES / 'maths/01-original.png'), 'maths')
    ahash_stages(Image.open(FIGURES / 'photograph/01-original.png'), 'photograph')


if __name__ == '__main__':
    main()
