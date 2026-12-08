"""Endpoint report: what to publish when comparing a transfer method B with a local optimiser A.

Inputs are paired by base world i (same data, same prefix, same reference noise):
  cost_a          A's cost on the reference world
  cost_b_indep    B's cost on an independent world (rho = 0)
  cost_b_shared   B's cost on the same world as A (rho = 1)
  cost_a_indep    optional: A's cost on an independent world (placebo at rho = 0)
  overlap         optional: fraction of B's queries also made by A in the same world
Lower cost is better; harm is cost_b - cost_a > delta.
"""
import numpy as np

from .bands import cp_bounds


def _poi(d):
    d = np.asarray(d)
    return float(np.mean(d < 0) + 0.5 * np.mean(d == 0))


def endpoint_report(cost_a, cost_b_indep, cost_b_shared, delta, alpha=0.10, gamma=0.05, cost_a_indep=None,
                    overlap=None):
    cost_a = np.asarray(cost_a, float)
    out = dict(n=len(cost_a), delta=delta, alpha=alpha, gamma=gamma)
    tail = gamma / 4                      # two endpoints x two sides, simultaneous at level gamma
    for name, cb in (("independent", cost_b_indep), ("shared", cost_b_shared)):
        d = np.asarray(cb, float) - cost_a
        x = int(np.sum(d > delta))
        lo, hi = cp_bounds(x, len(d), tail)
        decision = "accept" if hi <= alpha else ("reject" if lo > alpha else "abstain")
        out[name] = dict(harm=x / len(d), harm_lower=float(lo), harm_upper=float(hi), decision=decision,
                         mean_difference=float(d.mean()), probability_of_improvement=_poi(d))
    a, b = out["independent"]["decision"], out["shared"]["decision"]
    out["certified_flip"] = {a, b} == {"accept", "reject"}
    out["coupling_sensitive"] = out["certified_flip"] or abs(out["independent"]["harm"] - out["shared"]["harm"]) > alpha / 2
    if cost_a_indep is not None:
        d = np.asarray(cost_a_indep, float) - cost_a
        x = int(np.sum(d > delta))
        lo, hi = cp_bounds(x, len(d), gamma / 2)
        out["placebo_independent"] = dict(harm=x / len(d), harm_lower=float(lo), harm_upper=float(hi),
                                          exceeds_alpha=bool(lo > alpha))
    if overlap is not None:
        out["overlap_median"] = float(np.median(overlap))
    out["advice"] = _advice(out)
    return out


def _advice(r):
    notes = []
    if r["certified_flip"]:
        notes.append("The transfer decision depends on the coupling: report both endpoints and certify the threshold "
                     "with a Bernstein band before claiming (no) negative transfer.")
    if r.get("placebo_independent", {}).get("exceeds_alpha"):
        notes.append("A compared with itself on an independent world already exceeds alpha: harm measured with "
                     "independent worlds is dominated by evaluation noise.")
    if r.get("overlap_median", 0) >= 0.9:
        notes.append("B shadows A (median overlap >= 0.9): expect coupling-dependent harm.")
    if not notes:
        notes.append("No certified coupling dependence at the endpoints.")
    return notes
