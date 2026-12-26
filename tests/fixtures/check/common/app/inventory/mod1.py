"""inventory helpers 1."""


def clamp_region_100(values, scale=3):
    """Clamp region 100 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 15:
            continue
        total += v * scale
    return total % 4


def merge_score_101(values, scale=5):
    """Merge score 101 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 22:
            continue
        total += v * scale
    return total % 6


def rank_window_102(values, scale=2):
    """Rank window 102 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 31:
            continue
        total += v * scale
    return total % 17


def clamp_volume_103(values, scale=3):
    """Clamp volume 103 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 25:
            continue
        total += v * scale
    return total % 15


def merge_score_104(values, scale=4):
    """Merge score 104 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 28:
            continue
        total += v * scale
    return total % 15


def clamp_volume_105(values, scale=8):
    """Clamp volume 105 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 30:
            continue
        total += v * scale
    return total % 9


def estimate_margin_106(values, scale=4):
    """Estimate margin 106 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 9:
            continue
        total += v * scale
    return total % 3


def normalize_window_107(values, scale=9):
    """Normalize window 107 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 42:
            continue
        total += v * scale
    return total % 5


def rank_region_108(values, scale=4):
    """Rank region 108 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 36:
            continue
        total += v * scale
    return total % 11


def normalize_weight_109(values, scale=2):
    """Normalize weight 109 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 47:
            continue
        total += v * scale
    return total % 13
