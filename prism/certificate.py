"""Minimum-cost certificates that the worst-case harm count is at most ``h``.

``bounds`` lists the closed intervals of the ``2n`` vertices (transferred rows
first). ``dest`` lists the values against which eliminability is judged: the
true values for the retrospective cost C*(x, h) of Theorem 2, or
``favourable(bounds)`` for the prospective bound C_pos of Corollary 3.
``prices`` defaults to one credit per vertex.
"""

from fractions import Fraction
from math import inf

from .harm import diagonal_harm, max_harm


def favourable(bounds):
    """Most favourable realisation: low transferred losses, high local losses."""
    n = len(bounds) // 2
    return [lo for lo, _ in bounds[:n]] + [hi for _, hi in bounds[n:]]


def unfavourable(bounds):
    n = len(bounds) // 2
    return [hi for _, hi in bounds[:n]] + [lo for lo, _ in bounds[n:]]


def _shifted(bounds, dest, eps):
    n = len(bounds) // 2
    if len(bounds) != 2 * n or len(dest) != 2 * n:
        raise ValueError("Expected 2n bounds and 2n destination values")
    for (lo, hi), v in zip(bounds, dest):
        if not lo <= v <= hi:
            raise ValueError("Destination value outside its interval")
    worst = [hi - eps for _, hi in bounds[:n]] + [lo for lo, _ in bounds[n:]]
    target = [v - eps for v in dest[:n]] + list(dest[n:])
    return n, worst, target


def _prices(prices, size):
    prices = [1] * size if prices is None else list(prices)
    if len(prices) != size or any(c < 0 for c in prices):
        raise ValueError("Need one non-negative price per vertex")
    return prices


def certificate(bounds, dest, eps=0, h=0, prices=None):
    """Cheapest certificate, by direct enumeration of the cuts (Theorem 2).

    Returns ``(cost, chosen, t)`` with ``chosen`` the vertices to reveal, sorted
    by (price, index), or ``None`` when no set of revelations can certify.
    Ties are broken by (cost, chosen, t), which reproduces ``pilot.cuts.witness``
    for unit prices. O(n^2 log n).
    """
    n, worst, target = _shifted(bounds, dest, eps)
    prices = _prices(prices, 2 * n)

    def counted(i, v, t):
        return v > t if i < n else v < t

    best = None
    for t in [-inf, *sorted(set(worst) | set(target))]:
        active = [i for i in range(2 * n) if counted(i, worst[i], t)]
        removable = sorted(
            (prices[i], i) for i in active if not counted(i, target[i], t)
        )
        k = max(0, len(active) - h)
        if k > len(removable):
            continue
        chosen = tuple(i for _, i in removable[:k])
        key = (sum(prices[i] for i in chosen), chosen, t)
        if best is None or key < best:
            best = key
    return best


class _Fenwick:
    """Counts and sums of prices by rank, with a k-cheapest-sum query."""

    def __init__(self, values):
        self.values = sorted(set(values))
        self.rank = {v: r + 1 for r, v in enumerate(self.values)}
        self.size = len(self.values)
        self.count = [0] * (self.size + 1)
        self.total = [0] * (self.size + 1)
        self.items = 0

    def add(self, price, sign):
        self.items += sign
        r = self.rank[price]
        while r <= self.size:
            self.count[r] += sign
            self.total[r] += sign * price
            r += r & -r

    def cheapest(self, k):
        if k <= 0:
            return 0
        if k > self.items:
            return inf
        pos, acc = 0, 0
        step = 1 << self.size.bit_length()
        while step:
            nxt = pos + step
            if nxt <= self.size and self.count[nxt] < k:
                k -= self.count[nxt]
                acc += self.total[nxt]
                pos = nxt
            step >>= 1
        return acc + k * self.values[pos]


def sweep_cost(bounds, dest, eps=0, h=0, prices=None):
    """Value of Theorem 2 in O(n log n) by a single sweep over the cuts.

    Transferred rows enter or leave the counted set and the removable set at
    ``t = value`` itself; local rows change just after ``t = value``. Returns the
    cost only (``inf`` when impossible); ``certificate`` recovers the set.
    """
    n, worst, target = _shifted(bounds, dest, eps)
    prices = _prices(prices, 2 * n)
    tree = _Fenwick(prices)
    at, after = {}, {}
    for i in range(n):  # counted on (-inf, worst); removable on [target, worst)
        at.setdefault(worst[i], []).append(("m", -1, i))
        if target[i] < worst[i]:
            at.setdefault(target[i], []).append(("e", 1, i))
            at[worst[i]].append(("e", -1, i))
    for i in range(n, 2 * n):  # counted on (worst, inf); removable on (worst, target]
        after.setdefault(worst[i], []).append(("m", 1, i))
        if worst[i] < target[i]:
            after[worst[i]].append(("e", 1, i))
            after.setdefault(target[i], []).append(("e", -1, i))
    m = n
    best = tree.cheapest(m - h)
    for t in sorted(at.keys() | after.keys()):
        for kind, sign, i in at.get(t, ()):
            if kind == "m":
                m += sign
            else:
                tree.add(prices[i], sign)
        best = min(best, tree.cheapest(m - h))
        for kind, sign, i in after.get(t, ()):
            if kind == "m":
                m += sign
            else:
                tree.add(prices[i], sign)
    return best


def stratified_cost(strata, total_h):
    """Cheapest joint certificate across disjoint strata (equation (4)).

    ``strata`` is a list of ``(bounds, dest, eps, prices)``. The free coupling
    acts inside each stratum, so harm counts add up and the budget ``total_h``
    is split by dynamic programming over per-stratum costs C_g(h_g).
    """
    best = [0] + [0] * total_h  # best[h]: cheapest cost so far tolerating h harms
    for bounds, dest, eps, prices in strata:
        n = len(bounds) // 2
        table = []
        for k in range(min(n, total_h) + 1):
            w = certificate(bounds, dest, eps, k, prices)
            table.append(inf if w is None else w[0])
        best = [
            min(best[h - k] + table[k] for k in range(min(n, total_h, h) + 1))
            for h in range(total_h + 1)
        ]
    return best[total_h]


def gamma_certificate_cost(bounds, dest, eps, gamma, budget, prices=None):
    """Cheapest revelation set with (1-gamma) D + gamma M <= budget.

    D is the diagonal (physical-pairing) harm count and M the free-coupling
    count, both at the unfavourable endpoints of unrevealed vertices. For a
    fixed cut the pairs (i, n+i) contribute independently, so a dynamic
    programme over pairs with state (D, cut count) is exact. O(n^4).
    """
    n, worst, target = _shifted(bounds, dest, eps)
    prices = _prices(prices, 2 * n)
    best = inf
    options = []
    for i in range(n):
        j = n + i
        per = []
        for take_row in (False, True):
            for take_col in (False, True):
                r = target[i] if take_row else worst[i]
                c = target[j] if take_col else worst[j]
                cost = (prices[i] if take_row else 0) + (prices[j] if take_col else 0)
                per.append((r, c, cost))
        options.append(per)
    for t in [-inf, *sorted(set(worst) | set(target))]:
        table = {(0, 0): 0}
        for per in options:
            nxt = {}
            for (d, m), cost in table.items():
                for r, c, extra in per:
                    key = (d + (r > c), m + (r > t) + (c < t))
                    value = cost + extra
                    if value < nxt.get(key, inf):
                        nxt[key] = value
            table = nxt
        for (d, m), cost in table.items():
            if (1 - gamma) * d + gamma * m <= budget:
                best = min(best, cost)
    return best


def _pair_choice(bounds, values, eps, i, j, prices):
    """Cheapest revelation inside {i, j} that makes the pair harmful for sure.

    The other endpoint stays at its favourable value. Returns ``(cost, subset)``
    with ties broken towards fewer vertices, so a revealed vertex (a point
    interval) is never chosen; ``(inf, None)`` when no choice works.
    """
    lo_i, _ = bounds[i]
    _, hi_j = bounds[j]
    x_i, x_j = values[i] - eps, values[j]
    options = [
        (0, (), lo_i - eps > hi_j),
        (prices[i], (i,), x_i > hi_j),
        (prices[j], (j,), lo_i - eps > x_j),
        (prices[i] + prices[j], (i, j), x_i > x_j),
    ]
    feasible = [(c, len(s), s) for c, s, ok in options if ok]
    if not feasible:
        return inf, None
    c, _, s = min(feasible)
    return c, s


def pair_refutation_cost(bounds, values, eps, i, j, prices):
    """Cheapest revelation within {i, j} that makes the pair harmful for sure."""
    return _pair_choice(bounds, values, eps, i, j, prices)[0]


def _min_cost_matching(cost, need):
    """Minimum-cost matching with ``need`` edges by successive shortest paths.

    ``cost`` is an n x n matrix with ``inf`` for missing edges. Returns
    the matched pairs, or ``None`` when no such matching exists.
    """
    n = len(cost)
    if need > n:
        return None
    match_row, match_col = [None] * n, [None] * n
    for _ in range(need):
        dist = [inf] * n  # best cost to reach column j by an alternating path
        prev = [None] * n
        for i in range(n):
            if match_row[i] is None:
                for j in range(n):
                    if cost[i][j] < dist[j]:
                        dist[j], prev[j] = cost[i][j], (i, None)
        for _ in range(n):  # Bellman-Ford over the residual graph
            changed = False
            for j in range(n):
                i = match_col[j]
                if i is None or dist[j] == inf:
                    continue
                # Leave column j through its matched row i (undoing cost[i][j]).
                for k in range(n):
                    if k != j and cost[i][k] < inf:
                        d = dist[j] - cost[i][j] + cost[i][k]
                        if d < dist[k]:
                            dist[k], prev[k] = d, (i, j)
                            changed = True
            if not changed:
                break
        free = [j for j in range(n) if match_col[j] is None and dist[j] < inf]
        if not free:
            return None
        j = min(free, key=lambda c: (dist[c], c))
        while j is not None:  # flip the alternating path ending at column j
            i, back = prev[j]
            match_row[i], match_col[j] = j, i
            j = back
    return [(i, j) for i, j in enumerate(match_row) if j is not None]


def refutation_cost(bounds, values, eps=0, h=0, prices=None):
    """Cheapest proof that no completion can certify (Proposition 13).

    A set refutes when, with every other vertex at its favourable endpoint, the
    free-coupling harm still exceeds ``h``. This equals a minimum-cost matching
    of size h+1 whose edge (i, j) costs the cheapest revelation inside the pair
    that makes it harmful; computed by successive shortest augmenting paths.
    """
    witness = _minimum_refutation(bounds, values, eps, h, prices)
    return inf if witness is None else witness[0]


def refutation(bounds, values, eps=0, h=0, prices=None):
    """Cheapest refutation and its vertices: ``(cost, vertices)`` or ``None``.

    The set behind ``refutation_cost``: revealing ``vertices`` at ``values``,
    with every other pending vertex at its favourable endpoint, leaves more than
    ``h`` harmful pairs under free coupling.
    """
    return _minimum_refutation(bounds, values, eps, h, prices)


def cheapest_witness(bounds, eps=0, h=0, prices=None):
    """Cheapest possible refutation witness by original price (Proposition 10f).

    A witness is a set W of pending vertices such that W at its unfavourable
    endpoints, every other pending vertex at its favourable one and revealed
    vertices at their values already force more than ``h`` harmful pairs. The
    cheapest one has at most 2(h+1) vertices: it is the Proposition 13 matching
    evaluated on the unfavourable completion. Returns ``(cost, vertices)`` or
    ``None`` when no witness exists (the panel certifies whatever happens).
    """
    return _minimum_refutation(bounds, unfavourable(bounds), eps, h, prices)


def _matching_price(price):
    # Alternating paths subtract costs. Rounding can turn a zero-cost cycle
    # negative and leave cyclic predecessors. Keep the integer path cheap.
    if isinstance(price, int) or price == inf:
        return price
    if hasattr(price, "as_integer_ratio"):
        return Fraction(*price.as_integer_ratio())
    return Fraction(price)


def _minimum_refutation(bounds, values, eps, h, prices):
    n = len(bounds) // 2
    prices = _prices(prices, 2 * n)
    weights = [_matching_price(price) for price in prices]
    choices = [[_pair_choice(bounds, values, eps, i, n + j, weights) for j in range(n)]
               for i in range(n)]
    pairs = _min_cost_matching([[cost for cost, _ in row] for row in choices], h + 1)
    if pairs is None:
        return None
    vertices = tuple(sorted(v for i, j in pairs for v in choices[i][j][1]))
    return sum(prices[v] for v in vertices), vertices


def worst_case_counts(bounds, revealed, values, eps=0):
    """Diagonal and free harm counts after revealing ``revealed``."""
    n = len(bounds) // 2
    point = [
        values[i] if i in revealed else (bounds[i][1] if i < n else bounds[i][0])
        for i in range(2 * n)
    ]
    a, b = point[:n], point[n:]
    return diagonal_harm(a, b, eps), max_harm(a, b, eps)
