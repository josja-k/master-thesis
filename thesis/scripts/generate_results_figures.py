"""Render a benchmark image and its detail masks with the main implementation."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys

import cv2
import numpy as np
from PIL import Image, ImageOps

from update_results_table import REPO_ROOT, RESULTS_ROOT, THESIS_ROOT


DEFAULT_RUN = RESULTS_ROOT.parent / "noblur-ablation-validation" / "02_math_validation"
DEFAULT_IMAGE = REPO_ROOT / "datasets" / "maths_split" / "validation" / "image_00858.png"
ASSETS = THESIS_ROOT / "contents" / "results" / "assets"
TRANSFORM = "original"


def panel_grid(rows):
    """Lay out equal-sized panels, centering a single panel over a pair."""
    gap = 12
    width, height = rows[0][0].size
    width += 2
    height += 2
    columns = max(map(len, rows))
    canvas = Image.new("RGB", (columns * (width + gap) - gap, len(rows) * (height + gap) - gap), "white")
    for y, row in enumerate(rows):
        row_width = len(row) * (width + gap) - gap
        left = (canvas.width - row_width) // 2
        for x, panel in enumerate(row):
            framed = ImageOps.expand(panel.convert("RGB"), border=1, fill="#d0d0d0")
            canvas.paste(framed, (left + x * (width + gap), y * (height + gap)))
    return canvas


def render(run, image_path, output, transform=TRANSFORM):
    manifest = json.loads((run / "run_manifest.json").read_text(encoding="utf-8"))
    if (manifest["status"], manifest["dataset"]) != ("complete", "math"):
        raise ValueError("Expected a complete maths run.")
    definitions = manifest["algorithm_definitions"]
    for method, blur in (("math_hash", False), ("math_hash_blur", True)):
        normalization = definitions[method]["normalization"]
        if (normalization not in {"unaligned", "full_frame"}
                or definitions[method]["extraction_blur"] is not blur):
            raise ValueError(f"Unexpected preprocessing for {method}.")
    if transform not in manifest["config"]["transformations"]:
        raise ValueError(f"{transform} is missing from the benchmark run.")

    with (run / "images.csv").open(encoding="utf-8", newline="") as stream:
        expected = next((row["sha256"] for row in csv.DictReader(stream) if row["image_id"] == image_path.name), None)
    data = image_path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"{image_path} does not match the archived image inventory.")

    sys.path.insert(0, str(REPO_ROOT / "benchmark"))
    from hashes import math_hash as baseline
    from hashes.math_hash_ablations import MathHashAblation, _extract_branches, normalize_unaligned
    from main import generate_transformed_images

    original = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    if original is None:
        raise ValueError(f"Cannot decode {image_path}.")
    suite = manifest["config"]["transform_suite"]
    query = next(image for name, image in generate_transformed_images(original, suite) if name == transform)

    def details_mask(image, *, blur):
        gray = baseline._limit_input_dimension(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY))
        normalized = normalize_unaligned(gray, baseline.threshold_foreground(gray))
        config = MathHashAblation(foreground_alignment=False, extraction_blur=blur)
        mask = _extract_branches(normalized, config)["details"]
        # Display foreground as black ink on the page.
        return Image.fromarray(255 - mask)

    images = (original,) if transform == "original" else (original, query)
    panels = [Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB)) for image in images]
    masks = [(details_mask(image, blur=True), details_mask(image, blur=False)) for image in images]
    stem = f"{image_path.stem}-{transform}"
    output.mkdir(parents=True, exist_ok=True)
    panel_grid([panels]).save(output / f"{stem}-example.png")
    panel_grid(masks).save(output / f"{stem}-details-masks.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, default=DEFAULT_RUN)
    parser.add_argument("--image", type=Path, default=DEFAULT_IMAGE)
    parser.add_argument("--transform", default=TRANSFORM)
    parser.add_argument("--output", type=Path, default=ASSETS)
    args = parser.parse_args()
    render(args.run.resolve(), args.image, args.output, args.transform)


if __name__ == "__main__":
    main()
