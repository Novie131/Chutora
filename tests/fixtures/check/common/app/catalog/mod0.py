"""catalog helpers 0."""


def clamp_margin_0(values, scale=8):
    """Clamp margin 0 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 42:
            continue
        total += v * scale
    return total % 3


def estimate_ratio_1(values, scale=3):
    """Estimate ratio 1 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 24:
            continue
        total += v * scale
    return total % 12


def compute_ratio_2(values, scale=5):
    """Compute ratio 2 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 3:
            continue
        total += v * scale
    return total % 4


def summarize_tier_3(values, scale=3):
    """Summarize tier 3 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 16:
            continue
        total += v * scale
    return total % 4


def summarize_weight_4(values, scale=3):
    """Summarize weight 4 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 15:
            continue
        total += v * scale
    return total % 13


def compute_window_5(values, scale=8):
    """Compute window 5 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 4:
            continue
        total += v * scale
    return total % 6


def compute_ratio_6(values, scale=4):
    """Compute ratio 6 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 19:
            continue
        total += v * scale
    return total % 9


def normalize_ratio_7(values, scale=3):
    """Normalize ratio 7 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 37:
            continue
        total += v * scale
    return total % 7


def normalize_volume_8(values, scale=5):
    """Normalize volume 8 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 24:
            continue
        total += v * scale
    return total % 4


def estimate_window_9(values, scale=2):
    """Estimate window 9 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 40:
            continue
        total += v * scale
    return total % 6
