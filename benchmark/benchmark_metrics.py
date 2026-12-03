"""MRR and Recall@5 aggregation."""

from collections import defaultdict
from statistics import mean


TRANSFORM_CATEGORIES = {
    "Geometric": (
        "5p_right_crop", "10p_right_crop", "5p_left_pad", "10p_left_pad",
        "5p_right_shift", "10p_right_shift", "5p_crop_around", "10p_crop_around",
        "5p_pad_around", "10p_pad_around", "rotation_2deg",
    ),
    "Photometric": (
        "brightness_increase", "contrast_increase", "contrast_0_5",
        "gamma_0_6", "gamma_1_6", "illumination_gradient_40",
        "illumination_gradient_80", "diagonal_illumination_80",
        "full_colour_inversion",
        "vignette_0_4", "vignette_0_7",
    ),
    "Filtering and distortion": (
        "gaussian_blur", "jpeg_50", "jpeg_30", "gaussian_noise_10",
        "gaussian_noise_20", "unsharp_mask_1_5", "line_dilation_1px",
        "line_erosion_1px", "salt_pepper_1p", "salt_pepper_3p",
    ),
    "Resolution changes": ("downscaled_2x", "downscaled_4x"),
    "Overlays": ("corner_overlay_15p", "logo_overlay_20p", "watermark_center_35"),
    "Original": ("original",),
}
TRANSFORM_CATEGORY = {
    transform: category
    for category, transforms in TRANSFORM_CATEGORIES.items()
    for transform in transforms
}


def summarize_mrr(ranks_by_transform):
    """Aggregate overall and category-weighted MRR and Recall@5.

    Each transformation's score averages its queries. Each category averages its
    transformations, then each weighted score averages the non-original categories
    present. Absent categories are omitted.
    Unknown transformations fail so that new cases cannot silently lose weight.
    """
    methods = {}
    for (method, transform), ranks in ranks_by_transform.items():
        category = TRANSFORM_CATEGORY[transform]
        ranks = list(ranks)
        if any(rank < 1 for rank in ranks):
            raise ValueError(f"Ranks must be positive for {method}, {transform}")
        reciprocal_ranks = [1 / rank for rank in ranks]
        if not reciprocal_ranks:
            raise ValueError(f"No ranks for {method}, {transform}")
        values = methods.setdefault(method, {"queries": [], "categories": defaultdict(list),
                                             "recall_queries": [], "recall_categories": defaultdict(list)})
        values["recall_queries"].extend(rank <= 5 for rank in ranks)
        values["recall_categories"][category].append(mean(rank <= 5 for rank in ranks))
        values["queries"].extend(reciprocal_ranks)
        values["categories"][category].append(mean(reciprocal_ranks))

    summaries = {}
    for method, values in methods.items():
        categories = {
            category: mean(values["categories"][category])
            for category in TRANSFORM_CATEGORIES if category in values["categories"]
        }
        recall_categories = {category: mean(scores) for category, scores in values["recall_categories"].items()}
        weighted_recall = [value for category, value in recall_categories.items() if category != "Original"]
        weighted_categories = [value for category, value in categories.items() if category != "Original"]
        summaries[method] = {
            "MRR": mean(values["queries"]),
            "weighted MRR": mean(weighted_categories) if weighted_categories else float("nan"),
            "MRR by category": categories,
            "Recall@5": mean(values["recall_queries"]),
            "weighted Recall@5": mean(weighted_recall) if weighted_recall else float("nan"),
            "Recall@5 by category": recall_categories,
        }
    return summaries


def format_mrr_summary(summaries):
    lines = [
        "Aggregate MRR",
        "Overall MRR averages all queries, including original.",
        "Weighted MRR and weighted Recall@5 exclude Original, average transformations within each category, then give each present category equal weight.",
        "Categories: " + "; ".join(TRANSFORM_CATEGORIES),
    ]
    for method, values in summaries.items():
        lines.append(
            f"{method}, overall: MRR {values['MRR']:.8f}, "
            f"weighted MRR {values['weighted MRR']:.8f}, "
            f"Recall@5 {values['Recall@5']:.8f}, weighted Recall@5 {values['weighted Recall@5']:.8f}"
        )
    return "\n".join(lines)
