from functools import partial

import cv2
import numpy as np


def _uint8(values):
    return np.clip(np.rint(values), 0, 255).astype(np.uint8)


def gamma_adjust(image, gamma):
    # This convention uses output = input ** gamma: gamma < 1 brightens.
    table = _uint8(255 * (np.arange(256, dtype=np.float32) / 255) ** gamma)
    return cv2.LUT(image, table)


def illumination_gradient(image, amplitude=40, diagonal=False):
    """Add an exposure ramp from -amplitude to +amplitude."""
    ramp = np.linspace(-amplitude, amplitude, image.shape[1], dtype=np.float32)
    field = ramp[None, :]
    if diagonal:
        vertical = np.linspace(-amplitude, amplitude, image.shape[0], dtype=np.float32)
        field = (field + vertical[:, None]) / 2
    return _uint8(image.astype(np.float32) + field[:, :, None])


def vignette(image, strength=0.4):
    """Darken corners by strength, with coordinates relative to the canvas."""
    height, width = image.shape[:2]
    x = np.linspace(-1, 1, width, dtype=np.float32)
    y = np.linspace(-1, 1, height, dtype=np.float32)
    radius_squared = (y[:, None] ** 2 + x[None, :] ** 2) / 2
    gain = 1 - strength * radius_squared
    return _uint8(image.astype(np.float32) * gain[:, :, None])


def gaussian_noise(image, sigma):
    # Local RNG: reproducible across runs and worker counts. The same base
    # field at each severity makes comparisons between severities paired.
    rng = np.random.default_rng(42)
    noise = rng.standard_normal(image.shape, dtype=np.float32)
    return _uint8(image.astype(np.float32) + sigma * noise)


def unsharp_mask(image, amount=1.5):
    blurred = cv2.GaussianBlur(image, (0, 0), 1.5)
    return cv2.addWeighted(image, 1 + amount, blurred, -amount, 0)


def corner_overlay(image):
    """Opaque badge covering 15% of width by 10% of height at bottom right."""
    result = image.copy()
    height, width = image.shape[:2]
    badge_width, badge_height = max(1, round(width * 0.15)), max(1, round(height * 0.10))
    margin_x, margin_y = round(width * 0.02), round(height * 0.02)
    right, bottom = width - margin_x, height - margin_y
    left, top = right - badge_width, bottom - badge_height
    result[top:bottom, left:right] = 255
    # A simple dark inset makes the badge independent of font availability.
    inset_x, inset_y = max(1, badge_width // 5), max(1, badge_height // 4)
    result[top + inset_y:bottom - inset_y, left + inset_x:right - inset_x] = 32
    return result


def small_rotation(image, degrees=2):
    height, width = image.shape[:2]
    matrix = cv2.getRotationMatrix2D(((width - 1) / 2, (height - 1) / 2), degrees, 1)
    # Replication avoids an artificial high-contrast triangular border.
    return cv2.warpAffine(image, matrix, (width, height), flags=cv2.INTER_LINEAR,
                          borderMode=cv2.BORDER_REPLICATE)


def logo_overlay(image):
    """Opaque corner logo spanning 20% of width and 12% of height."""
    stamp = np.full((100, 320, 3), 255, dtype=np.uint8)
    cv2.polylines(stamp, [np.array([[45, 12], [82, 50], [45, 88], [8, 50]])],
                  True, (0, 0, 0), 7, cv2.LINE_AA)
    cv2.putText(stamp, "LOGO", (96, 70), cv2.FONT_HERSHEY_SIMPLEX,
                1.8, (0, 0, 0), 5, cv2.LINE_AA)
    height, width = image.shape[:2]
    target_width, target_height = max(1, round(width * 0.20)), max(1, round(height * 0.12))
    right, bottom = width - round(width * 0.02), height - round(height * 0.02)
    result = image.copy()
    result[bottom - target_height:bottom, right - target_width:right] = cv2.resize(
        stamp, (target_width, target_height), interpolation=cv2.INTER_AREA)
    return result


def watermark_overlay(image):
    """Central black SAMPLE text at 35% opacity, 65% width by 18% height."""
    mask = np.zeros((100, 320), dtype=np.uint8)
    cv2.putText(mask, "SAMPLE", (8, 75), cv2.FONT_HERSHEY_SIMPLEX,
                2.5, 255, 7, cv2.LINE_AA)
    height, width = image.shape[:2]
    target_width, target_height = max(1, round(width * 0.65)), max(1, round(height * 0.18))
    left, top = (width - target_width) // 2, (height - target_height) // 2
    alpha = 0.35 * cv2.resize(mask, (target_width, target_height),
                               interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    result = image.copy()
    region = result[top:top + target_height, left:left + target_width]
    region[:] = _uint8(region.astype(np.float32) * (1 - alpha[:, :, None]))
    return result


OVERLAY_TRANSFORMS = {
    "logo_overlay_20p": logo_overlay,
    "watermark_center_35": watermark_overlay,
}


PHOTO_STRESS_TRANSFORMS = {
    "contrast_0_5": lambda image: cv2.addWeighted(image, 0.5, image, 0, 64),
    "gamma_0_6": partial(gamma_adjust, gamma=0.6),
    "gamma_1_6": partial(gamma_adjust, gamma=1.6),
    "illumination_gradient_40": illumination_gradient,
    "illumination_gradient_80": partial(illumination_gradient, amplitude=80),
    "diagonal_illumination_80": partial(illumination_gradient, amplitude=80, diagonal=True),
    "vignette_0_4": vignette,
    "vignette_0_7": partial(vignette, strength=0.7),
    "gaussian_noise_10": partial(gaussian_noise, sigma=10),
    "gaussian_noise_20": partial(gaussian_noise, sigma=20),
    "unsharp_mask_1_5": unsharp_mask,
    "corner_overlay_15p": corner_overlay,
    "rotation_2deg": small_rotation,
    **OVERLAY_TRANSFORMS,
}
