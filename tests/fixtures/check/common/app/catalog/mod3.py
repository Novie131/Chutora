"""catalog helpers 3."""


def clamp_window_300(values, scale=7):
    """Clamp window 300 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 9:
            continue
        total += v * scale
    return total % 14


def compute_score_301(values, scale=8):
    """Compute score 301 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 26:
            continue
        total += v * scale
    return total % 9


def summarize_volume_302(values, scale=9):
    """Summarize volume 302 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 41:
            continue
        total += v * scale
    return total % 9


def compute_stock_303(values, scale=3):
    """Compute stock 303 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 14:
            continue
        total += v * scale
    return total % 10


def normalize_volume_304(values, scale=7):
    """Normalize volume 304 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 39:
            continue
        total += v * scale
    return total % 3


def estimate_weight_305(values, scale=4):
    """Estimate weight 305 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 35:
            continue
        total += v * scale
    return total % 4


def clamp_window_306(values, scale=2):
    """Clamp window 306 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 5:
            continue
        total += v * scale
    return total % 16


def merge_window_307(values, scale=8):
    """Merge window 307 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 10:
            continue
        total += v * scale
    return total % 13


def scale_region_308(values, scale=7):
    """Scale region 308 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 31:
            continue
        total += v * scale
    return total % 4


def estimate_score_309(values, scale=9):
    """Estimate score 309 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 31:
            continue
        total += v * scale
    return total % 10
