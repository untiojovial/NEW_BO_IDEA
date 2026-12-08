"""Harm counts of a fully observed panel under three coupling models."""

from bisect import bisect_left, bisect_right
from fractions import Fraction
from math import inf


def _check(a, b):
    if len(a) != len(b):
        raise ValueError("Both arms must have the same number of rows")
    return len(a)


def max_harm(a, b, eps=0):
    """Largest number of harmful pairs in a permutation (free coupling).

    Equals the maximum matching of the harm graph. Single-threshold formula
    (discrete Makarov bound, Lemma 1 in docs/teoria.md):
    ``min_t #{i: a_i - eps > t} + #{j: b_j < t}`` over the cuts
    ``{a_i - eps} U {b_j} U {-inf}``. O(n log n).
    """
    n = _check(a, b)
    rows = sorted(x - eps for x in a)
    cols = sorted(b)
    best = n
    for t in [-inf, *rows, *cols]:
        counted = (n - bisect_right(rows, t)) + bisect_left(cols, t)
        best = min(best, counted)
    return best


def max_harm_order(a, b, eps=0):
    """Same quantity through order statistics (Lemma 2 in docs/teoria.md).

    With ``r`` the shifted transferred losses in decreasing order and ``s`` the
    local losses in increasing order, the free coupling reaches ``k`` harmful
    pairs iff ``r[i] > s[k-1-i]`` for every ``i < k``.
    """
    n = _check(a, b)
    r = sorted((x - eps for x in a), reverse=True)
    s = sorted(b)

    def reachable(k):
        return all(r[i] > s[k - 1 - i] for i in range(k))

    lo, hi = 0, n
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if reachable(mid):
            lo = mid
        else:
            hi = mid - 1
    return lo


def diagonal_harm(a, b, eps=0):
    """Harmful pairs under the physical pairing (row i with row i)."""
    _check(a, b)
    return sum(x - eps > y for x, y in zip(a, b))


def mixture_harm(a, b, eps, gamma):
    """Worst harm count when each row keeps at least 1-gamma of its mass paired.

    The family ``P_ii >= (1-gamma)/n`` equals ``(1-gamma) I/n + gamma Q`` with
    ``Q`` doubly stochastic, so the maximum is linear in the two extremes.
    """
    if not 0 <= gamma <= 1:
        raise ValueError("gamma must lie in [0, 1]")
    return (1 - gamma) * diagonal_harm(a, b, eps) + gamma * max_harm(a, b, eps)


def breaking_gamma(a, b, eps, budget):
    """Largest gamma whose worst harm count stays within ``budget``.

    Returns 1 when even the free coupling is admissible and ``None`` when the
    physical pairing alone already exceeds the budget.
    """
    d, nu = diagonal_harm(a, b, eps), max_harm(a, b, eps)
    if nu <= budget:
        return 1
    if d > budget:
        return None
    return (budget - d) / Fraction(nu - d)
