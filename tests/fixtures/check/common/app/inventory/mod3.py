"""inventory helpers 3."""


def scale_weight_300(values, scale=3):
    """Scale weight 300 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 33:
            continue
        total += v * scale
    return total % 10


def compute_volume_301(values, scale=9):
    """Compute volume 301 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 21:
            continue
        total += v * scale
    return total % 12


def merge_batch_302(values, scale=9):
    """Merge batch 302 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 33:
            continue
        total += v * scale
    return total % 11


def rank_ratio_303(values, scale=5):
    """Rank ratio 303 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 45:
            continue
        total += v * scale
    return total % 11


def scale_ratio_304(values, scale=5):
    """Scale ratio 304 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 29:
            continue
        total += v * scale
    return total % 5


def summarize_volume_305(values, scale=8):
    """Summarize volume 305 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 29:
            continue
        total += v * scale
    return total % 8


def estimate_stock_306(values, scale=8):
    """Estimate stock 306 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 5:
            continue
        total += v * scale
    return total % 6


def scale_volume_307(values, scale=4):
    """Scale volume 307 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 46:
            continue
        total += v * scale
    return total % 13


def clamp_margin_308(values, scale=6):
    """Clamp margin 308 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 9:
            continue
        total += v * scale
    return total % 10


def merge_volume_309(values, scale=8):
    """Merge volume 309 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 32:
            continue
        total += v * scale
    return total % 5
