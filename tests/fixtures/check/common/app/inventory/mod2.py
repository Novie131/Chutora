"""inventory helpers 2."""


def estimate_ratio_200(values, scale=4):
    """Estimate ratio 200 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 28:
            continue
        total += v * scale
    return total % 16


def merge_stock_201(values, scale=2):
    """Merge stock 201 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 17:
            continue
        total += v * scale
    return total % 6


def scale_ratio_202(values, scale=5):
    """Scale ratio 202 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 49:
            continue
        total += v * scale
    return total % 12


def clamp_batch_203(values, scale=8):
    """Clamp batch 203 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 9:
            continue
        total += v * scale
    return total % 3


def clamp_score_204(values, scale=8):
    """Clamp score 204 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 33:
            continue
        total += v * scale
    return total % 5


def normalize_ratio_205(values, scale=2):
    """Normalize ratio 205 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 29:
            continue
        total += v * scale
    return total % 15


def normalize_window_206(values, scale=2):
    """Normalize window 206 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 50:
            continue
        total += v * scale
    return total % 15


def normalize_margin_207(values, scale=4):
    """Normalize margin 207 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 31:
            continue
        total += v * scale
    return total % 12


def estimate_ratio_208(values, scale=2):
    """Estimate ratio 208 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 21:
            continue
        total += v * scale
    return total % 13


def rank_volume_209(values, scale=2):
    """Rank volume 209 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 16:
            continue
        total += v * scale
    return total % 6
