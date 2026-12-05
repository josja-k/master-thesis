"""Render the Otsu thresholding example panels for the background chapter."""
import argparse
from pathlib import Path

import cv2
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from update_results_table import REPO_ROOT, THESIS_ROOT


EXAMPLES = {
    "maths": "maths_split/validation/image_02345.png",
    "photograph": "mirflickr_split/validation/images/im9769.jpg",
}
PANEL_HEIGHT = 600


def foreground(greyscale, threshold):
    """Same convention as MathHash: pixels at or below the threshold are foreground (black)."""
    return np.where(greyscale <= threshold, 0, 255).astype(np.uint8)


def histogram(greyscale, otsu, path):
    fig, ax = plt.subplots(figsize=(3.2, 2.4), dpi=250)
    ax.hist(greyscale.ravel(), bins=256, range=(0, 256), color="0.35", log=True)
    ax.axvline(otsu, color="tab:red", linewidth=1.5, label=f"Otsu $\\theta = {otsu:.0f}$")
    ax.set_xlim(0, 255)
    ax.tick_params(labelsize=8)
    ax.set_xlabel("Greyscale intensity")
    ax.set_ylabel("Pixels (log scale)")
    ax.legend(loc="upper left", fontsize=7, framealpha=0.9)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def resize(image):
    height, width = image.shape[:2]
    return cv2.resize(image, (round(width * PANEL_HEIGHT / height), PANEL_HEIGHT), interpolation=cv2.INTER_AREA)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=REPO_ROOT / "datasets")
    parser.add_argument("--output", type=Path, default=THESIS_ROOT / "contents/assets/otsu")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    for name, relative in EXAMPLES.items():
        colour = cv2.imread(str(args.data_root / relative), cv2.IMREAD_COLOR)
        greyscale = cv2.cvtColor(colour, cv2.COLOR_BGR2GRAY)
        otsu, _ = cv2.threshold(greyscale, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        cv2.imwrite(str(args.output / f"{name}-original.png"), resize(colour))
        cv2.imwrite(str(args.output / f"{name}-otsu.png"), resize(foreground(greyscale, otsu)))
        histogram(greyscale, otsu, args.output / f"{name}-histogram.png")
        print(f"{name}: Otsu threshold {otsu:.0f}")


if __name__ == "__main__":
    main()
