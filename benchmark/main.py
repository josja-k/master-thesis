import argparse
import contextlib
import csv
import os
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from functools import partial

import cv2
import numpy as np
from threadpoolctl import threadpool_limits
from tqdm import tqdm

from benchmark_distances import distance_name, scaled_euclidean, merge_distance_counts, roc_counts
from benchmark_metrics import format_mrr_summary, summarize_mrr
from hashes.ahash import ahash
from hashes.dhash import dhash
from hashes.math_hash import M, N, O, math_hash as math_hash_aligned
from hashes.math_hash_unaligned import math_hash
from hashes.phash import phash
from hashes.pdq import pdq
from hashes.pdq_aligned import pdq_aligned
from hashes.pdq_vishash_aligned import pdq_vishash_aligned
from hashes.vishash import vishash
from photo_stress import OVERLAY_TRANSFORMS, PHOTO_STRESS_TRANSFORMS

LIMIT = 800
WORKERS = 8

script_dir = os.path.dirname(os.path.abspath(__file__))
directory = os.path.join(script_dir, "..", "datasets", "maths_split", "test")

HASH_FUNCTIONS = {
    "math_hash": math_hash,
    "math_hash_aligned": math_hash_aligned,
    "ahash": ahash,
    "dhash": dhash,
    "phash": phash,
    "pdq": pdq,
    "PDQ_aligned": pdq_aligned,
    "PDQ_vishash_aligned": pdq_vishash_aligned,
    "vishash": vishash,
}

# Record the meaning of names that also occur in historical benchmark outputs.
HASH_DEFINITIONS = {
    "math_hash": {"hash_bits": 432, "normalization": "unaligned", "foreground_whitening": True},
    "math_hash_256": {"hash_bits": 256, "normalization": "unaligned", "foreground_whitening": True},
    "math_hash_aligned": {"hash_bits": 432, "normalization": "foreground_crop_and_center", "foreground_whitening": True},
    "PDQ_aligned": {"hash_bits": 256, "normalization": "frozen_mathhash_foreground_crop_and_center"},
    "PDQ_vishash_aligned": {"hash_bits": 256, "normalization": "vishash_crop"},
}

def image_sources_from_directory(directory, limit=None):
    filenames = os.listdir(directory)
    if limit is not None and limit < len(filenames):
        filenames = filenames[:limit]
        rng = np.random.default_rng(seed=42)
        rng.shuffle(filenames)
    for filename in filenames:
        if filename.endswith(".png") or filename.endswith(".jpg") or filename.endswith(".jpeg"):
            yield filename, os.path.join(directory, filename)


def load_images_from_directory(directory, limit=None):
    for filename, path in image_sources_from_directory(directory, limit):
        img = cv2.imread(path)
        if img is not None:
            yield filename, img


def bounded_map(executor, function, items, max_pending):
    """Yield results in input order with a bounded number of submitted jobs."""
    if max_pending < 1:
        raise ValueError("max_pending must be greater than zero")
    items = iter(items)
    pending = deque()
    try:
        for _ in range(max_pending):
            try:
                item = next(items)
            except StopIteration:
                break
            pending.append(executor.submit(function, item))

        while pending:
            yield pending.popleft().result()
            try:
                item = next(items)
            except StopIteration:
                continue
            pending.append(executor.submit(function, item))
    finally:
        for future in pending:
            future.cancel()


def hash_original_image(source, hash_functions):
    img_id, path = source
    load_start = time.perf_counter()
    image = cv2.imread(path)
    load_time = time.perf_counter() - load_start
    if image is None:
        return None
    hashes = {}
    for hash_name, hash_function in hash_functions.items():
        start = time.perf_counter()
        image_hash = hash_function(image)
        hashes[hash_name] = image_hash, time.perf_counter() - start
    return img_id, hashes, load_time


def hash_transformed_image(source, hash_functions, original_hashes=None, transform_suite="standard"):
    """Transform and hash one image, returning only hashes and timings."""
    img_id, path = source
    load_start = time.perf_counter()
    image = cv2.imread(path)
    load_time = time.perf_counter() - load_start
    if image is None:
        return None
    results = []
    transformation_time = 0.0
    next_transform_start = time.perf_counter()
    for transform_name, transformed_image in generate_transformed_images(image, transform_suite):
        transformation_time += time.perf_counter() - next_transform_start
        for hash_name, hash_function in hash_functions.items():
            if transform_name == "original" and original_hashes is not None:
                results.append((hash_name, transform_name, original_hashes[img_id][hash_name], 0.0))
                continue
            start = time.perf_counter()
            transformed_hash = hash_function(transformed_image)
            elapsed = time.perf_counter() - start
            results.append((hash_name, transform_name, transformed_hash, elapsed))
        next_transform_start = time.perf_counter()
    return img_id, results, load_time, transformation_time

TRANSFORM_SUITES = ("standard", "photo-stress", "overlays", "all")


def generate_transformed_images(img, transform_suite="standard"):
    """Keep the historical suite available separately from photo stress cases."""
    if transform_suite not in TRANSFORM_SUITES:
        raise ValueError(f"Unknown transformation suite: {transform_suite}")
    if transform_suite in ("standard", "all"):
        yield from generate_standard_images(img)
    else:
        yield "original", img
    if transform_suite in ("photo-stress", "overlays", "all"):
        transforms = OVERLAY_TRANSFORMS if transform_suite == "overlays" else PHOTO_STRESS_TRANSFORMS
        for name, transform in transforms.items():
            yield name, transform(img)


def transformation_names(transform_suite="standard"):
    """Read suite membership without loading a dataset or hashing images."""
    return tuple(name for name, _ in generate_transformed_images(
        np.full((32, 32, 3), 128, dtype=np.uint8), transform_suite,
    ))


def generate_standard_images(img):
    """Yield one transformed image at a time to limit peak memory use."""
    h, w = img.shape[:2]

    def non_zero_int(x):
        return max(1, int(x))

    h_2_5p = non_zero_int(h * 0.025)
    w_2_5p = non_zero_int(w * 0.025)
    h_5p = non_zero_int(h * 0.05)
    w_5p = non_zero_int(w * 0.05)
    w_10p = non_zero_int(w * 0.10)

    padding_colour = [255, 255, 255]

    def jpeg_compress(img, quality):
        # Encode to JPEG, then decode back into an OpenCV image.
        encoded = cv2.imencode(
            ".jpg",
            img,
            [int(cv2.IMWRITE_JPEG_QUALITY), quality]
        )[1]

        return cv2.imdecode(encoded, cv2.IMREAD_COLOR)

    def increase_contrast(img, factor):
        # Scale intensities around the midpoint rather than around black.
        return cv2.addWeighted(img, factor, img, 0, 128 * (1 - factor))

    def adjust_line_thickness(img, thicken):
        # Apply morphology to value so colored strokes keep their hue and saturation.
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        border = np.concatenate((gray[0], gray[-1], gray[:, 0], gray[:, -1]))
        dark_background = np.median(border) < 127.5
        kernel = np.ones((3, 3), dtype=np.uint8)

        # On light backgrounds, dark lines grow under erosion. On dark backgrounds,
        # light lines grow under dilation.
        if dark_background == thicken:
            hsv[:, :, 2] = cv2.dilate(hsv[:, :, 2], kernel, iterations=1)
        else:
            hsv[:, :, 2] = cv2.erode(hsv[:, :, 2], kernel, iterations=1)
        return cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)

    def salt_and_pepper(img, amount):
        result = img.copy()
        pixel_count = h * w
        noise_count = round(pixel_count * amount)
        if noise_count == 0:
            return result

        # A local fixed seed keeps results repeatable across benchmark workers.
        rng = np.random.default_rng(42)
        positions = rng.choice(pixel_count, size=noise_count, replace=False)
        salt_count = noise_count // 2
        if noise_count % 2 and rng.integers(2):
            salt_count += 1
        flat = result.reshape(pixel_count, -1)
        flat[positions[:salt_count]] = 255
        flat[positions[salt_count:]] = 0
        return result

    yield "original", img

    # Resolution
    yield "downscaled_2x", cv2.resize(
        img, (w // 2, h // 2), interpolation=cv2.INTER_AREA
    )
    yield "downscaled_4x", cv2.resize(
        img, (w // 4, h // 4), interpolation=cv2.INTER_AREA
    )

    # One-sided cropping
    yield "5p_right_crop", img[:, :-w_5p]
    yield "10p_right_crop", img[:, :-w_10p]

    # One-sided canvas expansion
    yield "5p_left_pad", cv2.copyMakeBorder(
        img, 0, 0, w_5p, 0, cv2.BORDER_CONSTANT, value=padding_colour
    )
    yield "10p_left_pad", cv2.copyMakeBorder(
        img, 0, 0, w_10p, 0, cv2.BORDER_CONSTANT, value=padding_colour
    )

    # Horizontal translation while preserving image dimensions
    yield "5p_right_shift", cv2.copyMakeBorder(
        img[:, :-w_5p], 0, 0, w_5p, 0, cv2.BORDER_CONSTANT, value=padding_colour
    )
    yield "10p_right_shift", cv2.copyMakeBorder(
        img[:, :-w_10p], 0, 0, w_10p, 0, cv2.BORDER_CONSTANT, value=padding_colour
    )

    # Intensity transformations
    yield "brightness_increase", cv2.convertScaleAbs(img, alpha=1.0, beta=30)
    yield "contrast_increase", increase_contrast(img, 1.5)
    yield "full_colour_inversion", cv2.bitwise_not(img)

    # Blur
    yield "gaussian_blur", cv2.GaussianBlur(img, (5, 5), 0)
    yield "line_dilation_1px", adjust_line_thickness(img, thicken=True)
    yield "line_erosion_1px", adjust_line_thickness(img, thicken=False)
    yield "salt_pepper_1p", salt_and_pepper(img, 0.01)
    yield "salt_pepper_3p", salt_and_pepper(img, 0.03)

    # JPEG compression
    yield "jpeg_50", jpeg_compress(img, 50)
    yield "jpeg_30", jpeg_compress(img, 30)

    # Symmetric cropping
    yield "5p_crop_around", img[h_2_5p:-h_2_5p, w_2_5p:-w_2_5p]
    yield "10p_crop_around", img[h_5p:-h_5p, w_5p:-w_5p]

    # Symmetric canvas expansion
    yield "5p_pad_around", cv2.copyMakeBorder(
        img,
        h_2_5p,
        h_2_5p,
        w_2_5p,
        w_2_5p,
        cv2.BORDER_CONSTANT,
        value=padding_colour,
    )
    yield "10p_pad_around", cv2.copyMakeBorder(
        img,
        h_5p,
        h_5p,
        w_5p,
        w_5p,
        cv2.BORDER_CONSTANT,
        value=padding_colour,
    )


def hamming_distances(query_hash, candidate_hashes):
    """Return the Hamming distance from ``query_hash`` to every candidate."""
    if not len(candidate_hashes):
        return np.empty(0, dtype=np.int32)

    candidate_hashes = np.asarray(candidate_hashes)
    query_hash = np.asarray(query_hash)
    return np.count_nonzero(candidate_hashes != query_hash, axis=1)


def rank_hash(query_hash, candidate_hashes, target_index, method=None):
    """Return the worst tied 1-based rank and distance of the target."""
    distances = (scaled_euclidean(np.asarray(query_hash)[None, :], candidate_hashes)[0]
                 if method == "vishash" else hamming_distances(query_hash, candidate_hashes))
    target_distance = distances[target_index].item()

    # Count ties as the worst position among the tied candidates. For example,
    # distances that rank as 1, 1, 3 become 2, 2, 3.
    rank = int(np.count_nonzero(distances <= target_distance))
    return rank, target_distance, distances


def tpr_at_fpr(positive_distances, negative_distances, target_fpr):
    """Interpolate the pooled ROC curve at a requested false-positive rate."""
    support, negatives = np.unique(negative_distances, return_counts=True)
    _, positives, negatives = roc_counts(positive_distances, support, negatives)
    return tpr_at_fpr_from_histograms(positives, negatives, target_fpr)


def tpr_at_fpr_from_histograms(positive_counts, negative_counts, target_fpr):
    """Interpolate ROC counts aligned on increasing distance thresholds."""
    positive_total = np.sum(positive_counts)
    negative_total = np.sum(negative_counts)
    if not positive_total or not negative_total:
        return float("nan")
    fpr_values = np.r_[0.0, np.cumsum(negative_counts) / negative_total]
    tpr_values = np.r_[0.0, np.cumsum(positive_counts) / positive_total]

    # TPR is monotone, so the last threshold at each FPR has the best TPR.
    unique_fpr, first_indices = np.unique(fpr_values, return_index=True)
    last_indices = np.r_[first_indices[1:] - 1, len(fpr_values) - 1]
    return float(np.interp(target_fpr, unique_fpr, tpr_values[last_indices]))

def run_benchmark(directory, results_path, hash_functions, workers=WORKERS, append=False,
                  transform_suite="standard", limit=LIMIT):
    if workers < 1:
        raise ValueError("workers must be greater than zero")
    if transform_suite not in TRANSFORM_SUITES:
        raise ValueError(f"Unknown transformation suite: {transform_suite}")
    if limit < 1:
        raise ValueError("limit must be greater than zero")
    previous_cv_threads = cv2.getNumThreads()
    try:
        cv2.setNumThreads(1)
        with threadpool_limits(limits=1, user_api="blas"):
            with ThreadPoolExecutor(max_workers=workers) as executor:
                return _run_benchmark(
                    directory, results_path, hash_functions, executor, workers * 2, append, transform_suite, limit,
                )
    finally:
        cv2.setNumThreads(previous_cv_threads)


def _run_benchmark(directory, results_path, hash_functions, executor, max_pending, append=False,
                   transform_suite="standard", limit=LIMIT):
    total_start = time.perf_counter()

    # Keep only the small original hashes between the two passes.
    image_ids = []
    image_indices = {}
    original_hashes = {hash_name: [] for hash_name in hash_functions}
    hash_timings = {
        hash_name: {
            "original_hash": 0.0,
            "transformed_hash": 0.0,
            "ranking": 0.0,
            "csv_write": 0.0,
            "summary_update": 0.0,
        }
        for hash_name in hash_functions
    }
    original_load_time = 0.0
    original_hash_time = 0.0
    original_pass_start = time.perf_counter()
    original_results = bounded_map(
        executor,
        partial(hash_original_image, hash_functions=hash_functions),
        image_sources_from_directory(directory, limit),
        max_pending,
    )
    for result in original_results:
        if result is None:
            continue
        img_id, hashes, load_time = result
        original_load_time += load_time
        image_indices[img_id] = len(image_ids)
        image_ids.append(img_id)
        for hash_name, (image_hash, elapsed) in hashes.items():
            # print(f"Hashing {img_id} with {hash_name}...")
            original_hashes[hash_name].append(image_hash)
            original_hash_time += elapsed
            hash_timings[hash_name]["original_hash"] += elapsed

    hash_matrices = {
        hash_name: np.stack(values)
        for hash_name, values in original_hashes.items()
    }
    del original_hashes
    original_hashes_by_id = {
        img_id: {name: matrix[index] for name, matrix in hash_matrices.items()}
        for index, img_id in enumerate(image_ids)
    }

    print(
        f"Original pass: {time.perf_counter() - original_pass_start:.2f}s "
        f"(loading {original_load_time:.2f}s, hashing {original_hash_time:.2f}s)"
    )

    transformed_load_time = 0.0
    transformation_time = 0.0
    transformed_hash_time = 0.0
    ranking_time = 0.0
    csv_write_time = 0.0
    summary_update_time = 0.0
    second_pass_start = time.perf_counter()
    summary = {}
    write_header = not append or not os.path.exists(results_path) or os.path.getsize(results_path) == 0
    legacy_csv = False
    if not write_header:
        with open(results_path, newline="", encoding="utf-8") as existing:
            fields = next(csv.reader(existing))
        legacy_csv = fields == ["hash_function", "image_id", "transform", "rank", "hamming_distance"]
        if legacy_csv and "vishash" in hash_functions:
            raise ValueError("Use a new results file for scaled-Euclidean VisHash; legacy CSV uses coordinate Hamming")
        if not legacy_csv and fields != ["hash_function", "image_id", "transform", "rank", "hamming_distance", "distance", "distance_metric"]:
            raise ValueError("Cannot append to an incompatible results CSV")
    with open(results_path, "a" if append else "w", newline="", encoding="utf-8") as results_file:
        writer = csv.writer(results_file)
        if write_header:
            writer.writerow(["hash_function", "image_id", "transform", "rank", "hamming_distance", "distance", "distance_metric"])

        transformed_results = bounded_map(
            executor,
            partial(
                hash_transformed_image,
                hash_functions=hash_functions,
                original_hashes=original_hashes_by_id,
                transform_suite=transform_suite,
            ),
            image_sources_from_directory(directory, limit),
            max_pending,
        )
        for result in tqdm(transformed_results):
            if result is None:
                continue
            img_id, hashes, load_time, transform_time = result
            transformed_load_time += load_time
            transformation_time += transform_time
            target_index = image_indices[img_id]
            for hash_name, transform_name, transformed_hash, elapsed in hashes:
                transformed_hash_time += elapsed
                hash_timings[hash_name]["transformed_hash"] += elapsed

                rank_start = time.perf_counter()
                rank, distance, distances = rank_hash(
                    transformed_hash,
                    hash_matrices[hash_name],
                    target_index,
                    method=hash_name,
                )
                elapsed = time.perf_counter() - rank_start
                ranking_time += elapsed
                hash_timings[hash_name]["ranking"] += elapsed

                write_start = time.perf_counter()
                row = [hash_name, img_id, transform_name, rank, "" if hash_name == "vishash" else distance]
                if not legacy_csv:
                    row.extend([distance, distance_name(hash_name)])
                writer.writerow(row)
                elapsed = time.perf_counter() - write_start
                csv_write_time += elapsed
                hash_timings[hash_name]["csv_write"] += elapsed

                summary_start = time.perf_counter()
                key = (hash_name, transform_name)
                values = summary.get(key)
                if values is None:
                    values = summary[key] = {
                        "ranks": [],
                        "positive_distances": [],
                        "negative_support": np.empty(0),
                        "negative_histogram": np.zeros(
                            hash_matrices[hash_name].shape[1] + 1, dtype=np.int64,
                        ),
                    }
                values["ranks"].append(rank)
                values["positive_distances"].append(distance)
                if hash_name == "vishash":
                    support, counts = np.unique(np.delete(distances, target_index), return_counts=True)
                    old_counts = values["negative_histogram"] if len(values["negative_support"]) else np.empty(0, dtype=np.int64)
                    values["negative_support"], values["negative_histogram"] = merge_distance_counts(
                        [values["negative_support"], support], [old_counts, counts])
                else:
                    counts = np.bincount(distances, minlength=len(values["negative_histogram"]))
                    counts[distance] -= 1
                    values["negative_histogram"] += counts
                elapsed = time.perf_counter() - summary_start
                summary_update_time += elapsed
                hash_timings[hash_name]["summary_update"] += elapsed

    second_pass_time = time.perf_counter() - second_pass_start

    print(f"Results saved to {results_path}")
    print(f"Processed {len(image_ids)} images")
    print("Distance metrics: binary hashes use Hamming; VisHash uses scaled Euclidean. Worst tied ranks.")
    print("\nSummary")
    summary_start = time.perf_counter()
    for (hash_name, transform_name), values in summary.items():
        ranks = np.asarray(values["ranks"])
        positive_distances = np.asarray(values["positive_distances"])
        negative_counts = values["negative_histogram"]
        if hash_name == "vishash":
            _, positive_counts, negative_counts = roc_counts(positive_distances, values["negative_support"], negative_counts)
        else:
            positive_counts = np.bincount(positive_distances, minlength=len(negative_counts))
        mrr = np.mean(1.0 / ranks)
        mean_rank = np.mean(ranks)
        median_rank = np.median(ranks)
        recall_at_5 = np.mean(ranks <= 5)
        mean_normalized_distance = np.mean(positive_distances) / hash_matrices[hash_name].shape[1]
        tpr_at_01_fpr = tpr_at_fpr_from_histograms(positive_counts, negative_counts, 0.01)
        tpr_at_001_fpr = tpr_at_fpr_from_histograms(positive_counts, negative_counts, 0.001)
        print(
            f"{hash_name}, {transform_name}: "
            f"MRR {mrr:.4f}, "
            f"mean first-TP rank {mean_rank:.2f}, "
            f"median first-TP rank {median_rank:.2f}, "
            f"Recall@5 {recall_at_5:.4f}, " +
            ("" if hash_name == "vishash" else f"mean normalized Hamming distance {mean_normalized_distance:.4f}, ") +
            f"TPR@FPR=0.01 {tpr_at_01_fpr:.4f}, "
            f"TPR@FPR=0.001 {tpr_at_001_fpr:.4f}"
        )

    mrr_summary = summarize_mrr({key: values["ranks"] for key, values in summary.items()})
    print("\n" + format_mrr_summary(mrr_summary))
    summary_time = time.perf_counter() - summary_start
    print("\nTiming")
    print("Worker loading, transformation, and hashing times are cumulative and overlap.")
    print(
        f"Second pass: {second_pass_time:.2f}s "
        f"(loading {transformed_load_time:.2f}s, "
        f"transforming {transformation_time:.2f}s, "
        f"hashing {transformed_hash_time:.2f}s, "
        f"ranking {ranking_time:.2f}s, "
        f"CSV writing {csv_write_time:.2f}s, "
        f"summary updates {summary_update_time:.2f}s)"
    )
    print(f"Summary calculations: {summary_time:.2f}s")
    print("\nTiming by hash")
    for hash_name, timing in hash_timings.items():
        hash_time = timing["original_hash"] + timing["transformed_hash"]
        time_per_image = hash_time / len(image_ids) if image_ids else 0.0
        hash_specific_time = sum(timing.values())
        print(
            f"{hash_name}: hashing {hash_time:.2f}s "
            f"({time_per_image:.4f}s/image), "
            f"ranking {timing['ranking']:.2f}s, "
            f"CSV writing {timing['csv_write']:.2f}s, "
            f"summary updates {timing['summary_update']:.2f}s, "
            f"hash-specific total {hash_specific_time:.2f}s"
        )
    print(f"Total runtime: {time.perf_counter() - total_start:.2f}s")
    return {"image_ids": image_ids, "hash_matrices": hash_matrices, "summary": summary,
            "mrr_summary": mrr_summary}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Benchmark perceptual image hashes.")
    parser.add_argument("--directory", default=directory, help="Directory containing benchmark images")
    parser.add_argument("--transform-suite", choices=TRANSFORM_SUITES, default="standard",
                        help=f"standard: built-in transformations; photo-stress: original + {len(PHOTO_STRESS_TRANSFORMS)} photo edits; overlays: original + logo and watermark; all: standard + photo-stress")
    parser.add_argument("--workers", type=int, default=WORKERS, help=f"Image workers (default: {WORKERS})")
    parser.add_argument("--limit", type=int, default=LIMIT, help="Maximum source images to benchmark")
    parser.add_argument("--results-output", help="CSV path for per-image results (default: hash_results.csv in the project directory)")
    parser.add_argument("--append", action="store_true", help="Append per-image CSV rows instead of replacing them")
    parser.add_argument("--summary-output", help="Append the summary and timings to this text file")
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers must be greater than zero")
    if args.limit < 1:
        parser.error("--limit must be greater than zero")


    results_path = args.results_output or os.path.join(script_dir, "hash_results.csv")
    print(f"Using {args.workers} image workers; OpenCV and BLAS use one thread each.")
    print(f"MathHash AROP bins: M={M}, N={N}, O={O}.")
    print(f"Transformation suite: {args.transform_suite}")
    if args.summary_output:
        with open(args.summary_output, "a", encoding="utf-8") as summary_file:
            summary_file.write(f"\n\nMathHash experiments, M={M}, N={N}, O={O}, {args.transform_suite}, limit {args.limit} images\n")
            with contextlib.redirect_stdout(summary_file):
                run_benchmark(args.directory, results_path, HASH_FUNCTIONS, args.workers, append=args.append,
                              transform_suite=args.transform_suite, limit=args.limit)
    else:
        run_benchmark(args.directory, results_path, HASH_FUNCTIONS, args.workers, append=args.append,
                      transform_suite=args.transform_suite, limit=args.limit)
