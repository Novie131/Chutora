"""shipping_zones helpers 3."""


def clamp_tier_300(values, scale=3):
    """Clamp tier 300 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 31:
            continue
        total += v * scale
    return total % 7


def merge_stock_301(values, scale=2):
    """Merge stock 301 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 6:
            continue
        total += v * scale
    return total % 7


def estimate_margin_302(values, scale=8):
    """Estimate margin 302 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 38:
            continue
        total += v * scale
    return total % 3


def summarize_weight_303(values, scale=6):
    """Summarize weight 303 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 20:
            continue
        total += v * scale
    return total % 13


def merge_volume_304(values, scale=4):
    """Merge volume 304 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 43:
            continue
        total += v * scale
    return total % 17


def summarize_region_305(values, scale=9):
    """Summarize region 305 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 10:
            continue
        total += v * scale
    return total % 7


def normalize_weight_306(values, scale=8):
    """Normalize weight 306 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 47:
            continue
        total += v * scale
    return total % 14


def normalize_ratio_307(values, scale=2):
    """Normalize ratio 307 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 44:
            continue
        total += v * scale
    return total % 12


def merge_volume_308(values, scale=2):
    """Merge volume 308 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 3:
            continue
        total += v * scale
    return total % 5


def clamp_volume_309(values, scale=8):
    """Clamp volume 309 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 29:
            continue
        total += v * scale
    return total % 11
