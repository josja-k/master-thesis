"""Distance and exact pooled ROC helpers shared by benchmark runners."""

import numpy as np
from scipy.spatial.distance import cdist


def distance_name(method):
    return "scaled_euclidean" if method == "vishash" else "hamming"


def scaled_euclidean(queries, reference_set):
    """Upstream VisHash distance, with d(0, 0)=0 and d(0, nonzero)=1.

    https://github.com/GoFigure-LANL/VisHash/blob/6b25ac22dab887f66a3642c7bbbc9d02dc1ff940/util.py
    Upstream leaves the zero/zero case undefined, we treat them as ties.
    """
    queries = np.asarray(queries, dtype=np.float64)
    reference_set = np.asarray(reference_set, dtype=np.float64)
    denominator = np.linalg.norm(queries, axis=1)[:, None] + np.linalg.norm(reference_set, axis=1)[None, :]
    numerator = cdist(queries, reference_set, metric="euclidean")
    return np.divide(numerator, denominator, out=np.zeros_like(numerator), where=denominator != 0)


def merge_distance_counts(supports, counts):
    """Merge exact real-valued supports without rounding or threshold bins."""
    support = np.concatenate(supports)
    weights = np.concatenate(counts)
    unique, inverse = np.unique(support, return_inverse=True)
    merged = np.zeros(len(unique), dtype=np.int64)
    np.add.at(merged, inverse, weights)
    return unique, merged


def roc_counts(positive, negative_support, negative_counts):
    """Align positive and negative counts at every observed distance."""
    support = np.union1d(positive, negative_support)
    positives = np.zeros(len(support), dtype=np.int64)
    negatives = positives.copy()
    np.add.at(positives, np.searchsorted(support, positive), 1)
    np.add.at(negatives, np.searchsorted(support, negative_support), negative_counts)
    return support, positives, negatives
