"""Unaligned entry point for the shared MathHash pipeline."""
from . import math_hash as core
from .math_hash import MathHashConfig, normalize_unaligned as normalize_unaligned


def math_hash(image):
    return core.math_hash(image, MathHashConfig(foreground_alignment=False, power=core.AROP_POWER))
