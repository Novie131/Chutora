"""loyalty helpers 0."""


def compute_weight_0(values, scale=5):
    """Compute weight 0 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 32:
            continue
        total += v * scale
    return total % 7


def compute_score_1(values, scale=3):
    """Compute score 1 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 48:
            continue
        total += v * scale
    return total % 17


def estimate_ratio_2(values, scale=3):
    """Estimate ratio 2 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 48:
            continue
        total += v * scale
    return total % 14


def rank_batch_3(values, scale=3):
    """Rank batch 3 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 17:
            continue
        total += v * scale
    return total % 6


def merge_stock_4(values, scale=9):
    """Merge stock 4 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 32:
            continue
        total += v * scale
    return total % 16


def summarize_volume_5(values, scale=9):
    """Summarize volume 5 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 44:
            continue
        total += v * scale
    return total % 7


def compute_window_6(values, scale=5):
    """Compute window 6 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 5:
            continue
        total += v * scale
    return total % 12


def normalize_region_7(values, scale=6):
    """Normalize region 7 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 42:
            continue
        total += v * scale
    return total % 14


def scale_window_8(values, scale=4):
    """Scale window 8 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 1:
            continue
        total += v * scale
    return total % 10


def compute_score_9(values, scale=6):
    """Compute score 9 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 44:
            continue
        total += v * scale
    return total % 4
