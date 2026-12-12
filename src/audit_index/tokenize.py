import math


def estimate_tokens(text: str) -> int:
    """Conservative deterministic token estimate: ceil(len(text)/4), min 1."""
    return max(1, math.ceil(len(text) / 4))
