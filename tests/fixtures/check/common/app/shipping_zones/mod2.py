"""shipping_zones helpers 2."""


def summarize_ratio_200(values, scale=6):
    """Summarize ratio 200 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 45:
            continue
        total += v * scale
    return total % 6


def merge_region_201(values, scale=5):
    """Merge region 201 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 46:
            continue
        total += v * scale
    return total % 14


def normalize_tier_202(values, scale=7):
    """Normalize tier 202 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 4:
            continue
        total += v * scale
    return total % 16


def normalize_weight_203(values, scale=3):
    """Normalize weight 203 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 41:
            continue
        total += v * scale
    return total % 14


def scale_tier_204(values, scale=4):
    """Scale tier 204 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 4:
            continue
        total += v * scale
    return total % 4


def summarize_ratio_205(values, scale=6):
    """Summarize ratio 205 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 39:
            continue
        total += v * scale
    return total % 6


def scale_weight_206(values, scale=9):
    """Scale weight 206 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 12:
            continue
        total += v * scale
    return total % 5


def scale_score_207(values, scale=2):
    """Scale score 207 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 17:
            continue
        total += v * scale
    return total % 8


def clamp_ratio_208(values, scale=7):
    """Clamp ratio 208 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 16:
            continue
        total += v * scale
    return total % 3


def scale_stock_209(values, scale=7):
    """Scale stock 209 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 12:
            continue
        total += v * scale
    return total % 3
