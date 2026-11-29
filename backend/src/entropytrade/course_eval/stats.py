"""Uncertainty and timing summaries computed only from saved per-case records."""

import math
import random
from collections.abc import Sequence


def wilson(successes: int, total: int, z: float = 1.959963984540054) -> tuple[float, float]:
    """95% Wilson score interval for a binomial proportion."""
    if total == 0:
        return (0.0, 0.0)
    p = successes / total
    denominator = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denominator
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return (max(0.0, centre - half), min(1.0, centre + half))


def paired_bootstrap(
    first: Sequence[bool], second: Sequence[bool], *, resamples: int = 10_000, seed: int = 1990
) -> dict[str, float]:
    """95% percentile interval for pass-rate(first) - pass-rate(second), resampling case pairs."""
    if len(first) != len(second) or not first:
        raise ValueError("paired bootstrap needs equal, non-empty case lists")
    rng = random.Random(seed)  # noqa: S311 - reproducible statistics, not security
    n = len(first)
    pairs = list(zip(first, second, strict=True))
    differences = []
    for _ in range(resamples):
        sample = [pairs[rng.randrange(n)] for _ in range(n)]
        differences.append(sum(a for a, _ in sample) / n - sum(b for _, b in sample) / n)
    differences.sort()
    return {
        "difference": sum(first) / n - sum(second) / n,
        "low": differences[int(0.025 * resamples)],
        "high": differences[int(0.975 * resamples) - 1],
        "resamples": resamples,
        "seed": seed,
    }


def percentile(values: Sequence[float], q: float) -> float:
    """Nearest-rank percentile; with small samples p95 is close to the slowest observation."""
    if not values:
        return float("nan")
    ordered = sorted(values)
    rank = max(1, math.ceil(q / 100 * len(ordered)))
    return ordered[rank - 1]
