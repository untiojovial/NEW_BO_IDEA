"""PRISM: minimum-cost certificates of bounded harm under unknown coupling.

Pure standard-library core, independent of any SLAM backend. Exact for integer
or ``fractions.Fraction`` inputs; with floats, comparisons follow IEEE rounding.

Conventions shared by every module
----------------------------------
* A panel has ``n`` rows per arm. Vertices ``0..n-1`` are the rows of the
  transferred arm (losses ``a``), vertices ``n..2n-1`` the rows of the local
  arm (losses ``b``). Row ``i`` of both arms shares the physical perturbation.
* A pair ``(i, j)`` is harmful when ``a_i - eps > b_j`` (strict). The shift by
  ``eps`` is applied once to the transferred arm, so every comparison is
  between two stored numbers.
* An uncertain vertex has a closed interval ``(lo, hi)``. The unfavourable
  endpoint is ``hi`` for the transferred arm and ``lo`` for the local arm.
"""

from .harm import (
    breaking_gamma,
    diagonal_harm,
    max_harm,
    max_harm_order,
    mixture_harm,
)
from .certificate import (
    certificate,
    favourable,
    gamma_certificate_cost,
    refutation,
    stratified_cost,
    sweep_cost,
)
from .policy import run_policy

__all__ = [
    "breaking_gamma",
    "certificate",
    "diagonal_harm",
    "favourable",
    "gamma_certificate_cost",
    "max_harm",
    "max_harm_order",
    "mixture_harm",
    "refutation",
    "run_policy",
    "stratified_cost",
    "sweep_cost",
]
