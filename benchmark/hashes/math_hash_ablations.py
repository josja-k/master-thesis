"""Named ablations of the shared MathHash pipeline."""
from dataclasses import asdict

from .math_hash import (
    MathHashConfig as MathHashAblation,
    _dct_basis as _dct_basis,
    _extract_branches as _extract_branches,
    arop_features as arop_features,
    dct_bits as dct_bits,
    normalize_unaligned as normalize_unaligned,
)


ABLATION_HASH_FUNCTIONS = {
    "math_hash_details_only": MathHashAblation(branches=("details",)),
    "math_hash_structure_only": MathHashAblation(branches=("structure",)),
    "math_hash_no_alignment": MathHashAblation(foreground_alignment=False),
    "math_hash_no_power": MathHashAblation(power=1.0),
    "math_hash_no_extraction_blur": MathHashAblation(extraction_blur=False),
    "math_hash_no_tensor_smoothing": MathHashAblation(tensor_smoothing=False),
    "math_hash_no_component_filter": MathHashAblation(component_filter=False),
    "math_hash_fixed_foreground": MathHashAblation(adaptive_foreground=False),
    "math_hash_dct": MathHashAblation(encoder="dct"),
    "math_hash_balanced_216": MathHashAblation(branch_bits=108),
}


def ablation_configurations(methods):
    """JSON-safe definitions of the selected variants for the run manifest."""
    configurations = {}
    for name in methods:
        if name in ABLATION_HASH_FUNCTIONS:
            config = ABLATION_HASH_FUNCTIONS[name]
            values = asdict(config)
            values["branches"] = list(config.branches)
            values["hash_bits"] = len(config.branches) * config.branch_bits
            configurations[name] = values
    return configurations
