"""Exhaustive reference implementations, used only to test the fast ones."""

from itertools import combinations, permutations
from math import inf


def max_harm_perm(a, b, eps=0):
    return max(sum(x - eps > y for x, y in zip(a, p)) for p in permutations(b))


def _point(bounds, revealed, values):
    n = len(bounds) // 2
    return [
        values[i] if i in revealed else (bounds[i][1] if i < n else bounds[i][0])
        for i in range(2 * n)
    ]


def subsets_by_cost(size, prices):
    sets = [s for k in range(size + 1) for s in combinations(range(size), k)]
    return sorted(sets, key=lambda s: sum(prices[i] for i in s))


def certificate_cost(bounds, values, eps=0, h=0, prices=None):
    """Cheapest set whose revelation bounds the worst free-coupling harm by h."""
    size = len(bounds)
    prices = [1] * size if prices is None else prices
    n = size // 2
    for s in subsets_by_cost(size, prices):
        p = _point(bounds, set(s), values)
        if max_harm_perm(p[:n], p[n:], eps) <= h:
            return sum(prices[i] for i in s)
    return inf


def refutation_cost(bounds, values, eps=0, h=0, prices=None):
    """Cheapest set whose revelation rules out certification for every completion."""
    size = len(bounds)
    prices = [1] * size if prices is None else prices
    n = size // 2
    for s in subsets_by_cost(size, prices):
        chosen = set(s)
        p = [
            values[i] if i in chosen else (bounds[i][0] if i < n else bounds[i][1])
            for i in range(size)
        ]
        if max_harm_perm(p[:n], p[n:], eps) > h:
            return sum(prices[i] for i in s)
    return inf


def gamma_cost(bounds, values, eps, gamma, budget, prices=None):
    size = len(bounds)
    prices = [1] * size if prices is None else prices
    n = size // 2
    for s in subsets_by_cost(size, prices):
        p = _point(bounds, set(s), values)
        a, b = p[:n], p[n:]
        d = sum(x - eps > y for x, y in zip(a, b))
        if (1 - gamma) * d + gamma * max_harm_perm(a, b, eps) <= budget:
            return sum(prices[i] for i in s)
    return inf


def stratified_cost(strata, total_h):
    """Joint enumeration over all vertices of all strata."""
    flat = []
    for g, (bounds, values, eps, prices) in enumerate(strata):
        prices = [1] * len(bounds) if prices is None else prices
        flat += [(g, i, prices[i]) for i in range(len(bounds))]
    best = inf
    for k in range(len(flat) + 1):
        for s in combinations(range(len(flat)), k):
            cost = sum(flat[x][2] for x in s)
            if cost >= best:
                continue
            harm = 0
            for g, (bounds, values, eps, _) in enumerate(strata):
                chosen = {flat[x][1] for x in s if flat[x][0] == g}
                p = _point(bounds, chosen, values)
                n = len(bounds) // 2
                harm += max_harm_perm(p[:n], p[n:], eps)
            if harm <= total_h:
                best = cost
    return best
