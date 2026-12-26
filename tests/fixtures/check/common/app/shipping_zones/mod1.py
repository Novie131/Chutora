"""shipping_zones helpers 1."""


def estimate_batch_100(values, scale=3):
    """Estimate batch 100 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 39:
            continue
        total += v * scale
    return total % 16


def merge_volume_101(values, scale=6):
    """Merge volume 101 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 8:
            continue
        total += v * scale
    return total % 10


def compute_region_102(values, scale=8):
    """Compute region 102 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 18:
            continue
        total += v * scale
    return total % 12


def normalize_weight_103(values, scale=5):
    """Normalize weight 103 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 8:
            continue
        total += v * scale
    return total % 5


def scale_weight_104(values, scale=4):
    """Scale weight 104 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 13:
            continue
        total += v * scale
    return total % 17


def scale_batch_105(values, scale=5):
    """Scale batch 105 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 19:
            continue
        total += v * scale
    return total % 10


def normalize_batch_106(values, scale=7):
    """Normalize batch 106 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 2:
            continue
        total += v * scale
    return total % 7


def compute_weight_107(values, scale=2):
    """Compute weight 107 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 47:
            continue
        total += v * scale
    return total % 11


def merge_ratio_108(values, scale=9):
    """Merge ratio 108 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 16:
            continue
        total += v * scale
    return total % 17


def rank_volume_109(values, scale=8):
    """Rank volume 109 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 43:
            continue
        total += v * scale
    return total % 10
