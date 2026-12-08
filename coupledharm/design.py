"""Planning the stratified experiment and drawing its masks.

Stratum k of the Bernstein design: B runs on a world in which exactly k of its q chronological revelations
(the first time B observes a coordinate that is not part of the shared prefix) return the reference world's
value, and the others return a fresh independent draw. The kept set is a uniform k-subset of the q slots.
Revelations after the q-th cannot change B's cost (for a budget of T queries after a shared prefix of p queries
with no repeated queries, q = T - p - 1).
"""
import numpy as np


def stratum_mask(q, k, rng):
    """Boolean vector of length q + 1: True where the slot keeps the reference value. The last slot (a revelation
    that cannot change the cost) is set to True by convention."""
    if not 0 <= k <= q:
        raise ValueError("k must be in 0..q")
    mask = np.zeros(q + 1, bool)
    mask[rng.choice(q, k, replace=False)] = True
    mask[q] = True
    return mask


def min_stratum_size(q, alpha=0.10, gamma=0.05):
    """Proposition 4: with equal allocation, the band can accept somewhere only if n_k >= this value."""
    return int(np.ceil(np.log(gamma / (2 * (q + 1))) / np.log(1 - alpha)))


def min_node_size(n_nodes, alpha=0.10, gamma=0.05):
    """The same bound for a direct grid with tail gamma / (2N) per node."""
    return int(np.ceil(np.log(gamma / (2 * n_nodes)) / np.log(1 - alpha)))


def acceptance_ceiling(n_nodes, q, alpha=0.10, endpoints=True):
    """Proposition 2(b): maximum acceptance length of a protected grid with n_nodes nodes."""
    d = 1 - (1 - alpha) ** (1 / q)
    return float(min(1.0, 2 * (n_nodes - (1 if endpoints else 0)) * d))


def plan(q, budget, alpha=0.10, gamma=0.05):
    """Quick feasibility summary for a total budget of B runs per curve."""
    nk = budget // (q + 1)
    need = min_stratum_size(q, alpha, gamma)
    return dict(q=q, budget=budget, per_stratum=nk, min_per_stratum=need, can_accept=nk >= need,
                min_budget=(q + 1) * need)
