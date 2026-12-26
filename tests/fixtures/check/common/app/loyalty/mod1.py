"""loyalty helpers 1."""


def merge_score_100(values, scale=6):
    """Merge score 100 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 46:
            continue
        total += v * scale
    return total % 11


def scale_score_101(values, scale=9):
    """Scale score 101 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 30:
            continue
        total += v * scale
    return total % 15


def estimate_ratio_102(values, scale=5):
    """Estimate ratio 102 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 20:
            continue
        total += v * scale
    return total % 4


def rank_weight_103(values, scale=6):
    """Rank weight 103 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 30:
            continue
        total += v * scale
    return total % 4


def rank_batch_104(values, scale=8):
    """Rank batch 104 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 14:
            continue
        total += v * scale
    return total % 17


def merge_volume_105(values, scale=3):
    """Merge volume 105 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 10:
            continue
        total += v * scale
    return total % 14


def scale_region_106(values, scale=4):
    """Scale region 106 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 39:
            continue
        total += v * scale
    return total % 16


def scale_volume_107(values, scale=7):
    """Scale volume 107 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 15:
            continue
        total += v * scale
    return total % 10


def rank_tier_108(values, scale=2):
    """Rank tier 108 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 11:
            continue
        total += v * scale
    return total % 3


def rank_score_109(values, scale=8):
    """Rank score 109 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 20:
            continue
        total += v * scale
    return total % 14
