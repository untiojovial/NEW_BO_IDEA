"""Calibrating the harm margin against geometry (section 10 of docs/teoria.md).

The audit certifies a property of the stability proxy, not of the trajectory
error. On development scenes that have reference trajectories, choose the
loosest margin whose joint risk "authorize and harm the geometry" stays below
``beta`` with probability at least 1 - ``alpha``. Margins are tested in a fixed
order from strict to loose (fixed-sequence testing, as in Learn-then-Test), so
no multiplicity correction is needed and monotonicity is not assumed for
validity. Scenes must be independent units (one per place or session).
"""

from fractions import Fraction
from math import comb


def binomial_cdf(x, m, p):
    """P(Bin(m, p) <= x), exact for Fraction p."""
    p = Fraction(p)
    return sum(comb(m, k) * p**k * (1 - p) ** (m - k) for k in range(0, min(x, m) + 1))


def calibrate_margin(margins, scenes, beta, alpha):
    """Return the loosest certified margin and the per-margin evidence.

    ``margins``: candidate margins ordered from strict to loose.
    ``scenes``: one ``(declined_up_to, harmful)`` pair per independent scene:
    the gate declines at margins <= ``declined_up_to`` (``None`` if it never
    declines) and ``harmful`` says whether the transfer harms the geometry
    (for example, Delta ATE above the physical tolerance).
    The null hypothesis for each margin is ``risk > beta`` with
    ``risk = P(authorized and harmful)``; it is rejected when the exact binomial
    p-value ``P(Bin(m, beta) <= X)`` is at most ``alpha``.
    """
    beta, alpha = Fraction(beta), Fraction(alpha)
    if not 0 < beta < 1 or not 0 < alpha < 1:
        raise ValueError("beta and alpha must lie in (0, 1)")
    if list(margins) != sorted(margins):
        raise ValueError("Margins must be ordered from strict to loose")
    m = len(scenes)
    chosen, evidence = None, []
    for eps in margins:
        harmful_authorizations = sum(
            1 for declined_up_to, harmful in scenes
            if harmful and (declined_up_to is None or eps > declined_up_to)
        )
        p_value = binomial_cdf(harmful_authorizations, m, beta)
        evidence.append(dict(margin=eps, harmful_authorizations=harmful_authorizations,
                             p_value=p_value, rejected=p_value <= alpha))
        if p_value > alpha:
            break
        chosen = eps
    return chosen, evidence


def scenes_needed(beta, alpha):
    """Smallest number of scenes that can certify any margin (zero harmful authorizations)."""
    beta, alpha = Fraction(beta), Fraction(alpha)
    m = 1
    while (1 - beta) ** m > alpha:
        m += 1
    return m


if __name__ == "__main__":
    # python -m prism.calibration: minimum independent scenes to certify any margin.
    for beta in (Fraction(1, 20), Fraction(1, 10), Fraction(3, 20), Fraction(1, 5), Fraction(1, 4)):
        for alpha in (Fraction(1, 20), Fraction(1, 10)):
            print(f"beta={float(beta):.2f} alpha={float(alpha):.2f} scenes_needed={scenes_needed(beta, alpha)}")
