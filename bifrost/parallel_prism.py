"""Parallel batch & GP-learning-augmented primal-dual certification (`GP-p-Balance`).

Implements Pillar II of BIFROST-BO (machine-checked in ``formal/ParallelBalance.lean``):
* ``gp_witness_priority``: fits ``axisforge_bo.models.ExactGP`` on the mandatory
  per-row observations of each arm to rank unrevealed vertices by posterior
  decision-boundary uncertainty.
* ``run_p_balance``: packs up to ``workers`` parallel queries per wave via
  optimistic speculative witnesses (``Prism.optimistic_batch_witness``) guarded
  by ``rho_cap`` (``Prism.p_balance_refute_ratio``), guaranteeing:
    - exact full-panel decision equivalence (zero false shortcuts),
    - ``<= 2(h+1) C*`` total work when authorizing (``Prism.p_balance_authorize``),
    - ``<= 2 * n * rho_cap * R*`` total work when refuting,
    - parallel wave execution across ``p`` workers to save wall-clock makespan.
"""

from __future__ import annotations

from math import inf
import numpy as np
from scipy.special import ndtr

from axisforge_bo.models import ExactGP, StationaryKernel
from prism import certificate, favourable
from prism.certificate import cheapest_witness


def gp_witness_priority(
    mandatory_atoms: list[list[float]] | np.ndarray,
    *,
    eps: float = 0.0,
    atom_width: float = 1000.0,
) -> list[int]:
    """Use ``axisforge_bo.ExactGP`` on mandatory atoms to prioritize pending vertices.

    Fits an ExactGP over normalized row features ``(arm_indicator, mandatory_mean,
    mandatory_std)`` to predict the latent third-atom response and ranks rows by
    their posterior probability of crossing the active comparison threshold.
    By ``Prism.p_balance_authorize``, *any* priority permutation preserves the
    exact ``2(h+1)`` worst-case competitive ratio.
    """
    arr = np.asarray(mandatory_atoms, dtype=np.float64)
    if arr.ndim != 2 or len(arr) % 2 != 0 or arr.shape[1] < 1:
        raise ValueError("mandatory_atoms must have shape (2n, m) with m >= 1")
    n2, m = arr.shape
    n = n2 // 2
    row_means = arr.mean(axis=1)
    row_stds = arr.std(axis=1) if m > 1 else np.full(n2, atom_width * 0.15)
    # Build smooth GP surrogate across observed mandatory atoms using axisforge_bo.ExactGP
    scale = max(float(atom_width), 1.0)
    arm_col = np.concatenate([np.zeros(n), np.ones(n)])
    features = np.column_stack([arm_col, row_means / scale, row_stds / scale])
    gp = ExactGP(
        StationaryKernel(length_scale=np.array([0.5, 0.35, 0.35]), kind="matern52"),
        noise_variance=max(float(np.mean((row_stds / scale) ** 2)), 1e-4),
    ).fit(features, row_means / scale)
    pred_atom_mean, pred_atom_var = gp.predict(features)
    pred_total = arr.sum(axis=1) + np.clip(pred_atom_mean * scale, 0.0, atom_width)
    pred_sd = np.sqrt(np.maximum(pred_atom_var, 1e-6)) * scale + row_stds

    # Boundary proximity against opposing arm's median predicted total
    cand_med = float(np.median(pred_total[:n] - eps))
    inc_med = float(np.median(pred_total[n:]))
    scores = np.empty(n2, dtype=np.float64)
    for i in range(n):
        # Candidate row i certifies when total_i - eps <= cut (~ inc_med)
        z_c = ((pred_total[i] - eps) - inc_med) / max(pred_sd[i], 1e-3)
        # Prefer high uncertainty near boundary + decisive flips
        p_cross_c = ndtr(-abs(z_c))
        scores[i] = float(2.0 * p_cross_c + pred_sd[i] / scale)
    for j in range(n, n2):
        z_l = (cand_med - pred_total[j]) / max(pred_sd[j], 1e-3)
        p_cross_l = ndtr(-abs(z_l))
        scores[j] = float(2.0 * p_cross_l + pred_sd[j] / scale)
    return [int(idx) for idx in np.argsort(-scores, kind="stable")]


def run_p_balance(
    bounds: list[tuple[float, float]],
    reveal,
    *,
    eps: float = 0,
    h: int = 0,
    prices: list[float] | None = None,
    budget: float = inf,
    workers: int = 4,
    rho_cap: float = 1.25,
    priority: list[int] | None = None,
) -> dict:
    """Execute Parallel & GP-Guided Primal-Dual Balance (`p-Balance` / `GP-p-Balance`).

    Parameters
    ----------
    bounds : sequence of (lo, hi)
        Closed uncertainty intervals for the ``2n`` rows.
    reveal : callable
        ``reveal(v)`` returns the true value of vertex ``v`` inside ``bounds[v]``.
    eps : float
        Nonnegative margin subtracted from transferred arm losses.
    h : int
        Tolerated number of harmful pairs under worst-case coupling.
    prices : sequence of float, optional
        Nonnegative query prices (defaults to unit prices).
    budget : float
        Maximum allowed total expenditure.
    workers : int
        Maximum parallel batch size ``p >= 1`` per wave.
    rho_cap : float
        Refutation-cost guard multiplier ``>= 1.0`` bounding speculative witnesses
        relative to the wave's base cheapest witness ``W_1`` (see
        ``Prism.p_balance_refute_ratio``).
    priority : sequence of int, optional
        Permutation of ``0..2n-1`` (e.g. from ``gp_witness_priority``) breaking ties
        among zero-balance vertices.
    """
    if not isinstance(workers, int) or isinstance(workers, bool) or workers < 1:
        raise ValueError("workers must be a positive integer")
    if not np.isfinite(rho_cap) or rho_cap < 1.0:
        raise ValueError("rho_cap must be finite and >= 1.0")
    cur_bounds = [tuple(b) for b in bounds]
    n2 = len(cur_bounds)
    prices_list = [1.0] * n2 if prices is None else [float(p) for p in prices]
    if len(prices_list) != n2 or any(p < 0 or not np.isfinite(p) for p in prices_list):
        raise ValueError("prices must match bounds and be finite nonnegative")
    residual = list(prices_list)
    prio_order = list(range(n2)) if priority is None else list(priority)
    prio_rank = {v: rank for rank, v in enumerate(prio_order)}

    spent = 0.0
    waves: list[list[int]] = []
    trace: list[dict] = []

    while True:
        best = certificate(cur_bounds, favourable(cur_bounds), eps, h, prices_list)
        if best is None:
            return {
                "accept": False,
                "reason": "impossible",
                "spent": spent,
                "waves": waves,
                "wave_count": len(waves),
                "trace": trace,
            }
        opt_cost, chosen, cut = best
        if not chosen:
            return {
                "accept": True,
                "reason": "certified",
                "cut": cut,
                "spent": spent,
                "waves": waves,
                "wave_count": len(waves),
                "trace": trace,
            }
        if opt_cost > budget - spent + 1e-12:
            return {
                "accept": False,
                "reason": "budget",
                "spent": spent,
                "waves": waves,
                "wave_count": len(waves),
                "trace": trace,
            }

        base_found = cheapest_witness(cur_bounds, eps, h, prices_list)
        if base_found is None or not base_found[1]:
            raise RuntimeError("Undecided panel without a possible refutation witness")
        base_witness_cost = sum(prices_list[v] for v in base_found[1])

        queued: list[int] = []
        queued_cost = 0.0
        while len(queued) < workers:
            spec_bounds = list(cur_bounds)
            fav_point = favourable(cur_bounds)
            for q in queued:
                spec_bounds[q] = (fav_point[q], fav_point[q])
            found = cheapest_witness(spec_bounds, eps, h, prices_list)
            if found is None or not found[1]:
                # Queued vertices at favourable endpoints already certify the panel!
                break
            witness = found[1]
            w_cost = sum(prices_list[v] for v in witness)
            if queued and w_cost > rho_cap * base_witness_cost + 1e-9:
                break
            delta = min(residual[v] for v in witness)
            for v in witness:
                residual[v] = max(0.0, residual[v] - delta)
            zeroed = sorted(
                (v for v in witness if residual[v] <= 1e-12 and v not in queued),
                key=lambda v: (prio_rank.get(v, v), v),
            )
            if not zeroed:
                v_min = min(
                    (v for v in witness if v not in queued),
                    key=lambda v: (residual[v], prio_rank.get(v, v), v),
                )
                residual[v_min] = 0.0
                zeroed = [v_min]
            added_any = False
            for v in zeroed:
                if len(queued) >= workers:
                    break
                if spent + queued_cost + prices_list[v] <= budget + 1e-12:
                    queued.append(v)
                    queued_cost += prices_list[v]
                    added_any = True
            if not added_any:
                break

        if not queued:
            return {
                "accept": False,
                "reason": "budget",
                "spent": spent,
                "waves": waves,
                "wave_count": len(waves),
                "trace": trace,
            }

        # Parallel execution of the wave across up to `workers` workers
        for v in queued:
            val = reveal(v)
            lo, hi = cur_bounds[v]
            if not (lo <= val <= hi):
                raise ValueError(f"Revealed value {val} outside interval [{lo}, {hi}]")
            cur_bounds[v] = (val, val)
            spent += prices_list[v]
            useful = (val - eps <= cut) if v < n2 // 2 else (val >= cut)
            trace.append(
                {
                    "vertex": v,
                    "value": val,
                    "wave": len(waves),
                    "optimistic_cost": opt_cost,
                    "cut": cut,
                    "useful": useful,
                }
            )
        waves.append(queued)


def list_schedule_makespan(durations: list[float], workers: int) -> float:
    """Longest-processing-time (LPT) non-preemptive parallel makespan on `workers`."""
    if workers < 1:
        raise ValueError("workers must be >= 1")
    if not durations:
        return 0.0
    loads = [0.0] * workers
    for d in sorted((float(x) for x in durations), reverse=True):
        idx = loads.index(min(loads))
        loads[idx] += d
    return float(max(loads))


def panel_wall_clock(
    mandatory_durations: list[float],
    optional_durations: list[float],
    waves: list[list[int]],
    workers: int,
) -> float:
    """Total wall-clock elapsed time: mandatory batch + sequential parallel waves."""
    base = list_schedule_makespan(mandatory_durations, workers)
    wave_time = sum(
        list_schedule_makespan([optional_durations[v] for v in wave], workers)
        for wave in waves
    )
    return float(base + wave_time)
