"""Simultaneous bands for the harm curve h(rho) and certified decisions.

Under per-coordinate refresh with q influential revelations of the challenger B,
    h(rho) = sum_k C(q, k) rho^k (1 - rho)^(q - k) a_k,      a_k in [0, 1],
where a_k is the harm probability when exactly k of B's q chronological revelations keep the reference
world's value (see the manuscript, Lemma 0). Bounding every a_k with one-sided Clopper-Pearson intervals at
tail gamma / (2(q + 1)) bounds the whole curve simultaneously with probability >= 1 - gamma (Proposition 1).
"""
from dataclasses import dataclass, field
from functools import lru_cache
from math import comb
from typing import List, Tuple

import numpy as np
from scipy.stats import beta

SAFETY = 1e-9


def cp_bounds(x, n, tail):
    """One-sided Clopper-Pearson bounds: P(p < lower) <= tail and P(p > upper) <= tail."""
    x, n = np.asarray(x), np.asarray(n)
    lo = np.where(x == 0, 0.0, beta.ppf(tail, np.maximum(x, 1), n - x + 1))
    hi = np.where(x == n, 1.0, beta.ppf(1 - tail, x + 1, np.maximum(n - x, 1)))
    return lo.astype(float), hi.astype(float)


def basis(q, r):
    """Bernstein basis of degree q at the points r: array (len(r), q + 1)."""
    r = np.atleast_1d(np.asarray(r, float))
    return np.stack([comb(q, k) * r ** k * (1 - r) ** (q - k) for k in range(q + 1)], axis=-1)


def _split(q, t):
    eye = np.eye(q + 1)
    rows, left, right = eye, [eye[0]], [eye[-1]]
    while len(rows) > 1:
        rows = (1 - t) * rows[:-1] + t * rows[1:]
        left.append(rows[0])
        right.append(rows[-1])
    return np.array(left), np.array(right[::-1])


@lru_cache(maxsize=None)
def restriction(q, pieces):
    """(pieces, q+1, q+1) stochastic matrices: Bernstein coefficients on [i/P, (i+1)/P] from those on [0, 1]."""
    out = np.empty((pieces, q + 1, q + 1))
    for i in range(pieces):
        a, b = i / pieces, (i + 1) / pieces
        left_b, _ = _split(q, b)
        _, right = _split(q, a / b)
        out[i] = right @ left_b
    out.setflags(write=False)
    return out


def _intervals(mask, pieces):
    out, start = [], None
    for i, m in enumerate(list(mask) + [False]):
        if m and start is None:
            start = i
        if not m and start is not None:
            out.append((start / pieces, i / pieces))
            start = None
    return out


@dataclass
class Certification:
    """Per-piece decisions (+1 accept, -1 reject, 0 abstain) on a uniform partition of [0, 1]."""

    decisions: np.ndarray
    alpha: float
    pieces: int = field(init=False)

    def __post_init__(self):
        self.decisions = np.asarray(self.decisions, int)
        self.pieces = len(self.decisions)

    @property
    def accept_length(self) -> float:
        return float(np.mean(self.decisions == 1))

    @property
    def reject_length(self) -> float:
        return float(np.mean(self.decisions == -1))

    @property
    def length(self) -> float:
        """Decidable length: measure of the certified part of [0, 1]."""
        return self.accept_length + self.reject_length

    @property
    def crossing(self) -> bool:
        return self.accept_length > 0 and self.reject_length > 0

    @property
    def accept_intervals(self) -> List[Tuple[float, float]]:
        return _intervals(self.decisions == 1, self.pieces)

    @property
    def reject_intervals(self) -> List[Tuple[float, float]]:
        return _intervals(self.decisions == -1, self.pieces)

    def threshold(self):
        """Corollary 5: if the band rejects on [0, r1] and accepts on [r2, 1], every crossing of alpha by h lies in
        (r1, r2) with probability >= 1 - gamma. Returns (r1, r2), or None if there is no such certified pattern."""
        rej, acc = self.reject_intervals, self.accept_intervals
        if len(rej) != 1 or len(acc) != 1:
            return None
        (r0, r1), (a0, a1) = rej[0], acc[0]
        if r0 == 0.0 and a1 == 1.0 and r1 <= a0:      # reject near independence, accept near the shared world
            return r1, a0
        if a0 == 0.0 and r1 == 1.0 and a1 <= r0:      # the reverse pattern
            return a1, r0
        return None

    def as_dict(self):
        return dict(length=self.length, accept_length=self.accept_length, reject_length=self.reject_length,
                    crossing=self.crossing, accept_intervals=self.accept_intervals,
                    reject_intervals=self.reject_intervals, threshold=self.threshold())


def certify_polynomial(lower, upper, alpha, pieces=1000):
    """Accept a piece if all de Casteljau-restricted upper coefficients are <= alpha; reject it if all restricted
    lower coefficients are > alpha (Proposition 1)."""
    q = len(upper) - 1
    M = restriction(q, pieces)
    up = (M @ np.asarray(upper, float)).max(1)
    lo = (M @ np.asarray(lower, float)).min(1)
    return Certification(np.where(up <= alpha - SAFETY, 1, np.where(lo > alpha + SAFETY, -1, 0)), alpha)


@dataclass
class BernsteinBand:
    """Coefficient bounds for h(rho) from stratified harm counts (stratum k: exactly k revelations kept)."""

    lower: np.ndarray
    upper: np.ndarray
    gamma: float

    @classmethod
    def from_counts(cls, counts, n, gamma=0.05):
        """counts[k] harmful runs out of n (scalar or per stratum) in stratum k = 0..q."""
        counts = np.asarray(counts)
        if counts.ndim != 1:
            raise ValueError("counts must be one vector of length q + 1")
        lo, hi = cp_bounds(counts, n, gamma / (2 * counts.shape[0]))
        return cls(lo, hi, gamma)

    @property
    def q(self) -> int:
        return len(self.upper) - 1

    def __call__(self, rho):
        """Lower and upper band at the points rho."""
        B = basis(self.q, rho)
        return B @ self.lower, B @ self.upper

    def certify(self, alpha=0.10, pieces=1000) -> Certification:
        return certify_polynomial(self.lower, self.upper, alpha, pieces)
