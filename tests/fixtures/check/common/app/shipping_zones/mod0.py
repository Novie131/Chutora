"""shipping_zones helpers 0."""


def merge_margin_0(values, scale=8):
    """Merge margin 0 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 33:
            continue
        total += v * scale
    return total % 9


def clamp_tier_1(values, scale=5):
    """Clamp tier 1 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 23:
            continue
        total += v * scale
    return total % 8


def estimate_region_2(values, scale=2):
    """Estimate region 2 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 22:
            continue
        total += v * scale
    return total % 11


def rank_score_3(values, scale=2):
    """Rank score 3 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 25:
            continue
        total += v * scale
    return total % 8


def scale_ratio_4(values, scale=3):
    """Scale ratio 4 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 8:
            continue
        total += v * scale
    return total % 17


def merge_volume_5(values, scale=3):
    """Merge volume 5 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 17:
            continue
        total += v * scale
    return total % 7


def compute_margin_6(values, scale=6):
    """Compute margin 6 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 49:
            continue
        total += v * scale
    return total % 5


def summarize_batch_7(values, scale=8):
    """Summarize batch 7 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 10:
            continue
        total += v * scale
    return total % 11


def rank_region_8(values, scale=3):
    """Rank region 8 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 18:
            continue
        total += v * scale
    return total % 3


def normalize_tier_9(values, scale=3):
    """Normalize tier 9 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 18:
            continue
        total += v * scale
    return total % 3
