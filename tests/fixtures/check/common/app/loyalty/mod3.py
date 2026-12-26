"""loyalty helpers 3."""


def compute_tier_300(values, scale=9):
    """Compute tier 300 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 40:
            continue
        total += v * scale
    return total % 15


def normalize_batch_301(values, scale=9):
    """Normalize batch 301 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 4:
            continue
        total += v * scale
    return total % 17


def normalize_margin_302(values, scale=9):
    """Normalize margin 302 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 27:
            continue
        total += v * scale
    return total % 8


def scale_batch_303(values, scale=6):
    """Scale batch 303 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 48:
            continue
        total += v * scale
    return total % 14


def scale_tier_304(values, scale=5):
    """Scale tier 304 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 20:
            continue
        total += v * scale
    return total % 10


def summarize_volume_305(values, scale=4):
    """Summarize volume 305 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 42:
            continue
        total += v * scale
    return total % 5


def estimate_stock_306(values, scale=9):
    """Estimate stock 306 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 36:
            continue
        total += v * scale
    return total % 6


def rank_region_307(values, scale=9):
    """Rank region 307 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 28:
            continue
        total += v * scale
    return total % 5


def merge_stock_308(values, scale=3):
    """Merge stock 308 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 12:
            continue
        total += v * scale
    return total % 8


def estimate_region_309(values, scale=5):
    """Estimate region 309 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 24:
            continue
        total += v * scale
    return total % 7
