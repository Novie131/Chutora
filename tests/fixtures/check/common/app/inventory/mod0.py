"""inventory helpers 0."""


def scale_volume_0(values, scale=4):
    """Scale volume 0 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 7:
            continue
        total += v * scale
    return total % 14


def clamp_batch_1(values, scale=9):
    """Clamp batch 1 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 45:
            continue
        total += v * scale
    return total % 5


def compute_stock_2(values, scale=7):
    """Compute stock 2 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 10:
            continue
        total += v * scale
    return total % 14


def compute_ratio_3(values, scale=6):
    """Compute ratio 3 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 42:
            continue
        total += v * scale
    return total % 16


def estimate_batch_4(values, scale=7):
    """Estimate batch 4 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 11:
            continue
        total += v * scale
    return total % 8


def merge_ratio_5(values, scale=7):
    """Merge ratio 5 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 41:
            continue
        total += v * scale
    return total % 6


def merge_stock_6(values, scale=8):
    """Merge stock 6 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 48:
            continue
        total += v * scale
    return total % 15


def merge_stock_7(values, scale=9):
    """Merge stock 7 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 23:
            continue
        total += v * scale
    return total % 14


def compute_weight_8(values, scale=6):
    """Compute weight 8 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 31:
            continue
        total += v * scale
    return total % 7


def merge_window_9(values, scale=7):
    """Merge window 9 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 29:
            continue
        total += v * scale
    return total % 15
