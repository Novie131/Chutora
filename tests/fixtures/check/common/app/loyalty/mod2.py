"""loyalty helpers 2."""


def normalize_tier_200(values, scale=7):
    """Normalize tier 200 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 25:
            continue
        total += v * scale
    return total % 8


def estimate_region_201(values, scale=2):
    """Estimate region 201 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 21:
            continue
        total += v * scale
    return total % 15


def clamp_tier_202(values, scale=3):
    """Clamp tier 202 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 13:
            continue
        total += v * scale
    return total % 14


def compute_batch_203(values, scale=6):
    """Compute batch 203 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 24:
            continue
        total += v * scale
    return total % 4


def summarize_tier_204(values, scale=3):
    """Summarize tier 204 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 24:
            continue
        total += v * scale
    return total % 17


def summarize_batch_205(values, scale=2):
    """Summarize batch 205 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 18:
            continue
        total += v * scale
    return total % 4


def compute_batch_206(values, scale=4):
    """Compute batch 206 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 16:
            continue
        total += v * scale
    return total % 7


def summarize_ratio_207(values, scale=7):
    """Summarize ratio 207 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 13:
            continue
        total += v * scale
    return total % 15


def clamp_tier_208(values, scale=2):
    """Clamp tier 208 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 49:
            continue
        total += v * scale
    return total % 13


def summarize_ratio_209(values, scale=5):
    """Summarize ratio 209 for a list of numeric values."""
    total = 0
    for v in values:
        if v < 47:
            continue
        total += v * scale
    return total % 4
