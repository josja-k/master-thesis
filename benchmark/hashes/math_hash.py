"""Shared MathHash pipeline with configurations for its variants and ablations."""
from dataclasses import dataclass
from functools import lru_cache

import cv2
import numpy as np

USE_OTSU_THRESHOLD = True
SMALL_COMPONENT_AREA_THRESHOLD = 4
DETAILS_THRESHOLD = 205
FOREGROUND_THRESHOLD = 190
FOREGROUND_PERCENTILES = (0.5, 99.5)
BBOX_MARGIN = 0.03
CANVAS_SIZE = 256
MAX_INPUT_DIMENSION = 4096
MASK_OTSU_FALLBACK = True
GAUSSIAN_KERNEL = (5, 5)
STRUCTURE_CANNY_LOW, STRUCTURE_CANNY_HIGH = 50, 150

# AROP values
AROP_BORDER = 16
DETAILS_HASH_BITS = 216
STRUCTURE_HASH_BITS = 216
AROP_POWER = 0.75 # A power below 1 makes the descriptor more robust against blurring.
M = 8 # Angular partitions
N = 4 # Radial partitions
O = 8 # Orientation bins

def threshold_foreground(greyscale):
    return cv2.threshold(
        greyscale,
        FOREGROUND_THRESHOLD,
        255,
        cv2.THRESH_BINARY_INV + (cv2.THRESH_OTSU if USE_OTSU_THRESHOLD else 0),
    )[1]


def _coordinate_percentiles(counts):
    cumulative = np.cumsum(counts)
    quantiles = np.asarray(FOREGROUND_PERCENTILES, dtype=np.float64) / 100.0
    if not np.all((quantiles >= 0.0) & (quantiles <= 1.0)):
        raise ValueError("Percentiles must be in the range [0, 100]")
    ranks = quantiles * (cumulative[-1] - 1)
    lower_ranks = ranks.astype(np.int64)
    lower, upper = np.searchsorted(
        cumulative, [lower_ranks, lower_ranks + 1], side="right",
    )
    return lower + (upper - lower) * (ranks - lower_ranks)


def align_and_normalize(greyscale, mask):
    x_counts = np.count_nonzero(mask, axis=0)
    if not x_counts.any():
        return np.full((CANVAS_SIZE, CANVAS_SIZE), 255, dtype=greyscale.dtype)

    y_counts = np.count_nonzero(mask, axis=1)
    x_low, x_high = _coordinate_percentiles(x_counts)
    y_low, y_high = _coordinate_percentiles(y_counts)
    left = int(np.floor(x_low))
    right = int(np.ceil(x_high))
    top = int(np.floor(y_low))
    bottom = int(np.ceil(y_high))

    height, width = greyscale.shape
    margin_x = max(1, int(np.ceil((right - left + 1) * BBOX_MARGIN)))
    margin_y = max(1, int(np.ceil((bottom - top + 1) * BBOX_MARGIN)))
    left = max(0, left - margin_x)
    right = min(width - 1, right + margin_x)
    top = max(0, top - margin_y)
    bottom = min(height - 1, bottom + margin_y)
    crop = greyscale[top:bottom + 1, left:right + 1]
    crop = cv2.copyTo(
        crop, mask[top:bottom + 1, left:right + 1],
        np.full_like(crop, 255, order="C"),
    )

    return _fit_canvas(crop)


def _fit_canvas(greyscale):
    crop_height, crop_width = greyscale.shape
    scale = min(CANVAS_SIZE / crop_width, CANVAS_SIZE / crop_height)
    resized_width = max(1, int(round(crop_width * scale)))
    resized_height = max(1, int(round(crop_height * scale)))
    interpolation = cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
    resized = cv2.resize(
        greyscale,
        (resized_width, resized_height),
        interpolation=interpolation,
    )

    canvas = np.full(
        (CANVAS_SIZE, CANVAS_SIZE),
        255,
        dtype=greyscale.dtype,
    )
    offset_x = (CANVAS_SIZE - resized_width) // 2
    offset_y = (CANVAS_SIZE - resized_height) // 2
    canvas[offset_y:offset_y + resized_height, offset_x:offset_x + resized_width] = resized
    return canvas


def normalize_unaligned(greyscale, mask):
    """Whiten the background and fit the entire image onto the usual canvas."""
    foreground = cv2.copyTo(greyscale, mask, np.full_like(greyscale, 255, order="C"))
    return _fit_canvas(foreground)


def _clean_extraction_mask(mask):
    _, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    keep = stats[:, cv2.CC_STAT_AREA] >= SMALL_COMPONENT_AREA_THRESHOLD
    keep[0] = False
    return keep[labels].astype(np.uint8) * 255


def _extract_branches(normalized, config):
    grey = cv2.GaussianBlur(normalized, GAUSSIAN_KERNEL, 0) if config.extraction_blur else normalized
    branches = {}
    if "details" in config.branches:
        details = (grey < DETAILS_THRESHOLD).astype(np.uint8) * 255
        if config.component_filter:
            details = _clean_extraction_mask(details)
        if not details.any() and MASK_OTSU_FALLBACK:
            _, details = cv2.threshold(grey, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
            if config.component_filter:
                details = _clean_extraction_mask(details)
        branches["details"] = details
    if "structure" in config.branches:
        branches["structure"] = cv2.Canny(grey, STRUCTURE_CANNY_LOW, STRUCTURE_CANNY_HIGH)
    return branches


def extract_details_and_structure(img):
    branches = _extract_branches(img, MathHashConfig())
    return branches["details"], branches["structure"]


@lru_cache(maxsize=4)
def _spatial_bins(height, width, angular_partitions, radial_partitions):
    y, x = np.indices((height, width))
    centre_x, centre_y = (width - 1) / 2.0, (height - 1) / 2.0
    offset_x, offset_y = x - centre_x, y - centre_y
    angle = np.arctan2(offset_y, offset_x) % (2.0 * np.pi)
    radius = np.hypot(offset_x, offset_y)
    max_radius = min(height, width) / 2.0 - AROP_BORDER
    angle_bins = np.minimum(
        (angle * angular_partitions / (2.0 * np.pi)).astype(np.int32),
        angular_partitions - 1,
    )
    radius_bins = np.minimum(
        (radius * radial_partitions / max_radius).astype(np.int32),
        radial_partitions - 1,
    )
    angle_bins.setflags(write=False)
    radius_bins.setflags(write=False)
    return angle_bins, radius_bins


def arop_features(img, orientation_bins=None, *, power=None, tensor_smoothing=True):
    """Count orientations at the requested resolution before applying the power."""
    if orientation_bins is None:
        orientation_bins = O
    feature = np.zeros((M, N, orientation_bins), dtype=np.float32)

    y, x = np.nonzero(img > 0)
    if not y.size:
        return feature.ravel()

    y += AROP_BORDER
    x += AROP_BORDER

    img = cv2.copyMakeBorder(
        img,
        AROP_BORDER, AROP_BORDER, AROP_BORDER, AROP_BORDER,
        cv2.BORDER_CONSTANT, value=0,
    )
    
    height, width = img.shape
    
    smoothed = cv2.GaussianBlur(img, (0, 0), 1.0)
    gradient_x = cv2.Sobel(smoothed, cv2.CV_32F, 1, 0, ksize=3)
    gradient_y = cv2.Sobel(smoothed, cv2.CV_32F, 0, 1, ksize=3)
    tensor_xx = gradient_x * gradient_x
    tensor_yy = gradient_y * gradient_y
    tensor_xy = gradient_x * gradient_y
    if tensor_smoothing:
        tensor_xx = cv2.GaussianBlur(tensor_xx, (0, 0), 1.0)
        tensor_yy = cv2.GaussianBlur(tensor_yy, (0, 0), 1.0)
        tensor_xy = cv2.GaussianBlur(tensor_xy, (0, 0), 1.0)
   
    orientation = 0.5 * np.arctan2(
        2.0 * tensor_xy[y, x],
        tensor_xx[y, x] - tensor_yy[y, x],
    )
    orientation %= np.pi

    angle_map, radius_map = _spatial_bins(height, width, M, N)
    angle_bins = angle_map[y, x]
    radius_bins = radius_map[y, x]
    orientation_indices = np.minimum(
        (orientation * orientation_bins / np.pi).astype(np.int32),
        orientation_bins - 1,
    )
    flat_bins = (angle_bins * N + radius_bins) * orientation_bins + orientation_indices
    feature = np.bincount(flat_bins, minlength=M * N * orientation_bins).astype(np.float32)
    return feature ** (AROP_POWER if power is None else power)


@lru_cache(maxsize=4)
def _haar_basis(shape):
    axes = []
    for size in shape:
        if size & (size - 1):
            raise ValueError("Haar axes must have power-of-two sizes")
        rows = [np.ones(size) / np.sqrt(size)]
        blocks = 1
        while blocks < size:
            width = size // blocks
            for block in range(blocks):
                row = np.zeros(size)
                start = block * width
                row[start:start + width // 2] = 1.0 / np.sqrt(width)
                row[start + width // 2:start + width] = -1.0 / np.sqrt(width)
                rows.append(row)
            blocks *= 2
        axes.append(np.stack(rows))
    basis = np.stack([
        np.einsum("i,j,k->ijk", axes[0][a], axes[1][r], axes[2][o]).ravel()
        for a, r, o in np.ndindex(shape)
    ]).astype(np.float32)
    basis.setflags(write=False)
    return basis


@lru_cache(maxsize=4)
def _contrast_basis(shape, num_bits):
    if num_bits < 1 or num_bits > np.prod(shape) - 1:
        raise ValueError("Bit budget must fit the unpooled descriptor")
    contrasts = [
        (index, coordinates)
        for index, coordinates in enumerate(np.ndindex(shape))
        if index != 0
    ]
    contrasts.sort(key=lambda item: (
        sum(int(axis).bit_length() for axis in item[1]), item[1],
    ))
    indices = [index for index, _ in contrasts[:num_bits]]
    basis = _haar_basis(shape)[indices]
    basis.setflags(write=False)
    return basis


def haar_bits(feature, num_bits=216, descriptor_shape=None):
    shape = (M, N, O) if descriptor_shape is None else descriptor_shape
    feature = np.asarray(feature, dtype=np.float32).reshape(np.prod(shape))
    centered = feature - feature.mean()
    return centered @ _contrast_basis(shape, num_bits).T > 1e-6 * np.linalg.norm(centered)


def _limit_input_dimension(img):
    height, width = img.shape
    longest = max(height, width)
    if MAX_INPUT_DIMENSION is not None and longest > MAX_INPUT_DIMENSION:
        scale = MAX_INPUT_DIMENSION / longest
        img = cv2.resize(
            img,
            (max(1, int(round(width * scale))), max(1, int(round(height * scale)))),
            interpolation=cv2.INTER_AREA,
        )
    return img


@lru_cache(maxsize=4)
def _dct_basis(shape, num_bits):
    if not 1 <= num_bits <= np.prod(shape) - 1:
        raise ValueError("Bit budget must fit the non-DC descriptor")
    axes = []
    for size in shape:
        frequency = np.arange(size)[:, None]
        positions = np.arange(size)[None, :]
        axis = np.cos(np.pi * (positions + 0.5) * frequency / size) * np.sqrt(2.0 / size)
        axis[0] /= np.sqrt(2.0)
        axes.append(axis)
    modes = sorted(np.ndindex(shape), key=lambda mode: (
        sum((mode[axis] / shape[axis]) ** 2 for axis in range(3)), mode,
    ))[1:num_bits + 1]
    basis = np.stack([
        np.einsum("i,j,k->ijk", axes[0][a], axes[1][r], axes[2][o]).ravel()
        for a, r, o in modes
    ]).astype(np.float32)
    basis.setflags(write=False)
    return basis


def dct_bits(feature, num_bits=DETAILS_HASH_BITS):
    shape = (M, N, O)
    feature = np.asarray(feature, dtype=np.float32).reshape(np.prod(shape))
    centered = feature - feature.mean()
    return centered @ _dct_basis(shape, num_bits).T > 1e-6 * np.linalg.norm(centered)


@dataclass(frozen=True)
class MathHashConfig:
    """Configuration for the MathHash pipeline."""
    foreground_alignment: bool = True
    adaptive_foreground: bool = True
    extraction_blur: bool = True
    component_filter: bool = True
    tensor_smoothing: bool = True
    power: float = AROP_POWER
    branches: tuple[str, ...] = ("structure", "details")
    branch_bits: int = DETAILS_HASH_BITS
    encoder: str = "haar"

    def __call__(self, image):
        return math_hash(image, self)


def math_hash(img, config=None):
    """Run the shared pipeline, preserving the aligned entry point by default."""
    if config is None:
        config = MathHashConfig(power=AROP_POWER)
    grey = _limit_input_dimension(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
    if config.adaptive_foreground:
        mask = threshold_foreground(grey)
    else:
        _, mask = cv2.threshold(grey, FOREGROUND_THRESHOLD, 255, cv2.THRESH_BINARY_INV)
    normalize = align_and_normalize if config.foreground_alignment else normalize_unaligned
    extracted = _extract_branches(normalize(grey, mask), config)
    encoder = haar_bits if config.encoder == "haar" else dct_bits
    return np.concatenate([
        encoder(arop_features(extracted[branch], power=config.power, tensor_smoothing=config.tensor_smoothing),
                config.branch_bits)
        for branch in config.branches
    ])
