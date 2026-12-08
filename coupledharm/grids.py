"""Certification from a grid of directly simulated coupling levels.

protected_grid   node intervals extended by |h(r) - h(s)| <= 1 - (1 - |r - s|)^q (Proposition 2). Valid, but its
                 acceptance length is at most 2(N - 1)(1 - (1 - alpha)^(1/q)) with N nodes.
lp_grid          the same node intervals plus the structural constraint that h is a degree-q Bernstein polynomial
                 with coefficients in [0, 1]; dominates protected_grid on the same data (Proposition 3).
"""
import numpy as np
from scipy.optimize import linprog

from .bands import SAFETY, Certification, basis, cp_bounds, restriction


def node_bounds(counts, m, gamma=0.05):
    """Clopper-Pearson node intervals with tail gamma / (2N) per side (simultaneous over the N nodes)."""
    counts = np.asarray(counts)
    return cp_bounds(counts, m, gamma / (2 * counts.shape[0]))


def _union_length(intervals):
    total, end = 0.0, -np.inf
    for a, b in sorted(intervals):
        a, b = max(a, 0.0), min(b, 1.0)
        if b <= a:
            continue
        if a > end:
            total += b - a
            end = b
        elif b > end:
            total += b - end
            end = b
    return total


def protected_grid(nodes, lower, upper, alpha, q):
    """Exact certified accept / reject interval sets and their lengths."""
    acc, rej = [], []
    for s, lo, hi in zip(nodes, lower, upper):
        if hi <= alpha - SAFETY:
            d = 1 - (1 - (alpha - SAFETY - hi)) ** (1 / q)
            acc.append((max(0.0, s - d), min(1.0, s + d)))
        if lo > alpha + SAFETY:
            d = 1 - (1 - (lo - alpha - SAFETY)) ** (1 / q)
            rej.append((max(0.0, s - d), min(1.0, s + d)))
    la, lr = _union_length(acc), _union_length(rej)
    return dict(accept_intervals=acc, reject_intervals=rej, accept_length=la, reject_length=lr, length=la + lr,
                crossing=bool(la > 0 and lr > 0))


def lp_grid(nodes, lower, upper, alpha, q, pieces=200):
    """Per-piece LP certification over Bernstein coefficients a in [0,1]^(q+1) with lower <= B(nodes) a <= upper.
    Returns (Certification, feasible). An infeasible constraint set certifies nothing."""
    Bn = basis(q, nodes)
    A_ub = np.vstack([Bn, -Bn])
    b_ub = np.concatenate([np.asarray(upper, float), -np.asarray(lower, float)])
    bounds = [(0.0, 1.0)] * (q + 1)

    def extreme(c, sign):
        res = linprog(-sign * c, A_ub=A_ub, b_ub=b_ub, bounds=bounds, method="highs")
        return None if res.status == 2 else sign * -res.fun

    if extreme(np.zeros(q + 1), 1.0) is None:
        return Certification(np.zeros(pieces, int), alpha), False
    M = restriction(q, pieces)
    Be = basis(q, np.linspace(0, 1, pieces + 1))
    up_end = np.array([extreme(b, 1.0) for b in Be])
    lo_end = np.array([extreme(b, -1.0) for b in Be])
    out = np.zeros(pieces, int)
    for i in range(pieces):
        if max(up_end[i], up_end[i + 1]) <= alpha - SAFETY and all(extreme(r, 1.0) <= alpha - SAFETY for r in M[i]):
            out[i] = 1
        elif min(lo_end[i], lo_end[i + 1]) > alpha + SAFETY and all(extreme(r, -1.0) > alpha + SAFETY for r in M[i]):
            out[i] = -1
    return Certification(out, alpha), True
