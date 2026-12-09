"""Forward--backward SE(3) cycle consistency for open-loop RGB-D / visual odometry.

Addresses Limitation 1 of BIFROST-BO (smooth constant-velocity open-loop drift
when ``d_S(T_{cand,0}, T_{inc,0}) > eta`` without frame-to-frame burst spikes or
coverage loss) using only two extra nominal replays (backward frame traversal on
the audited window) and zero ground truth.

Corresponds to the Lean 4 proofs in ``formal/CycleConsistency.lean``:
  * ``Prism.cycle_hysteresis_lower_bound``
  * ``Prism.cycle_detects_smooth_drift``
"""

from __future__ import annotations

from dataclasses import dataclass
import numpy as np

from .quotient_gtf import aligned_kabsch_rmse


@dataclass(frozen=True)
class CycleMetrics:
    """Zero-ground-truth forward--backward SE(3) cycle-consistency observables."""

    hysteresis_rmse: float
    loop_translation_error: float
    loop_rotation_deg: float
    common_coverage: float
    failed: bool


def _pose44(flat12: list[float]) -> np.ndarray:
    mat = np.eye(4, dtype=np.float64)
    mat[:3, :4] = np.asarray(flat12, dtype=np.float64).reshape(3, 4)
    return mat


def _invert_se3(T: np.ndarray) -> np.ndarray:
    R = T[:3, :3]
    t = T[:3, 3]
    inv = np.eye(4, dtype=np.float64)
    inv[:3, :3] = R.T
    inv[:3, 3] = -(R.T @ t)
    return inv


def forward_backward_cycle_metrics(
    forward_record: dict,
    backward_record: dict,
) -> CycleMetrics:
    """Compute zero-GT forward--backward SE(3) hysteresis and loop-closure drift.

    Parameters
    ----------
    forward_record:
        Replay record over global frame indices ``[first, first + W)`` traversed
        forward (``i = 0, ..., W - 1`` corresponds to ``first + i``).
    backward_record:
        Replay record over the *same* window traversed backward
        (``j = 0, ..., W - 1`` corresponds to global frame ``first + W - 1 - j``),
        or already keyed by ``global_indices`` if present.
    """
    fwd_raw = forward_record.get("poses_wc") or []
    bwd_raw = backward_record.get("poses_wc") or []
    w_len = len(fwd_raw)
    if (
        forward_record.get("failed")
        or backward_record.get("failed")
        or w_len < 6
        or len(bwd_raw) != w_len
    ):
        return CycleMetrics(
            hysteresis_rmse=float("inf"),
            loop_translation_error=float("inf"),
            loop_rotation_deg=180.0,
            common_coverage=0.0,
            failed=True,
        )

    first = int(forward_record.get("first", 0))
    fwd_poses: dict[int, np.ndarray] = {}
    for i, row in enumerate(fwd_raw):
        if row is not None:
            T = _pose44(row)
            if np.isfinite(T).all():
                fwd_poses[first + i] = T

    bwd_indices = backward_record.get("global_indices")
    bwd_poses: dict[int, np.ndarray] = {}
    for j, row in enumerate(bwd_raw):
        if row is not None:
            T = _pose44(row)
            if np.isfinite(T).all():
                gid = int(bwd_indices[j]) if bwd_indices is not None else (first + w_len - 1 - j)
                bwd_poses[gid] = T

    common = sorted(fwd_poses.keys() & bwd_poses.keys())
    cov = len(common) / float(w_len)
    if len(common) < 6:
        return CycleMetrics(
            hysteresis_rmse=float("inf"),
            loop_translation_error=float("inf"),
            loop_rotation_deg=180.0,
            common_coverage=cov,
            failed=True,
        )

    pts_fwd = np.array([fwd_poses[g][:3, 3] for g in common], dtype=np.float64)
    pts_bwd = np.array([bwd_poses[g][:3, 3] for g in common], dtype=np.float64)
    hyst_rmse = aligned_kabsch_rmse(pts_fwd, pts_bwd)

    # Net relative transform G_{a->b} composed with G_{b->a} on maximal common span [a, b]
    g_a, g_b = common[0], common[-1]
    G_ab = _invert_se3(fwd_poses[g_a]) @ fwd_poses[g_b]
    G_ba = _invert_se3(bwd_poses[g_b]) @ bwd_poses[g_a]
    G_loop = G_ba @ G_ab
    trans_err = float(np.linalg.norm(G_loop[:3, 3]))
    cos_ang = float(np.clip(0.5 * (np.trace(G_loop[:3, :3]) - 1.0), -1.0, 1.0))
    rot_deg = float(np.degrees(np.arccos(cos_ang)))

    return CycleMetrics(
        hysteresis_rmse=hyst_rmse,
        loop_translation_error=trans_err,
        loop_rotation_deg=rot_deg,
        common_coverage=cov,
        failed=False,
    )


def cycle_consistency_gate(
    cand_cycle: CycleMetrics,
    inc_cycle: CycleMetrics,
    *,
    cross_nominal_rmse: float,
    eta: float,
    excess_hysteresis_limit: float | None = None,
    excess_loop_limit: float | None = None,
) -> dict:
    """Zero-ground-truth forward--backward cycle veto when ``d_S(T_{cand,0}, T_{inc,0}) > eta``.

    Whenever ``cross_nominal_rmse <= eta``, Theorem 2 (``Prism.quotient_triangle_certificate``)
    already guarantees audited-window geometric safety unconditionally, so the cycle
    veto never overrides a triangle-certified pair. When ``cross_nominal_rmse > eta``,
    if the candidate fails backward tracking or exhibits excess forward--backward
    path hysteresis or round-trip translation closure error exceeding the tolerances,
    the deployment is vetoed without needing ground truth.
    """
    h_lim = eta if excess_hysteresis_limit is None else float(excess_hysteresis_limit)
    l_lim = (2.0 * eta) if excess_loop_limit is None else float(excess_loop_limit)

    if cross_nominal_rmse <= eta:
        return {
            "cycle_veto": False,
            "reason": "triangle_certified_exempt",
            "delta_hysteresis": 0.0,
            "delta_loop_translation": 0.0,
        }

    if cand_cycle.failed or cand_cycle.common_coverage < max(0.80, inc_cycle.common_coverage - 0.05):
        return {
            "cycle_veto": True,
            "reason": "backward_tracking_collapse",
            "delta_hysteresis": float("inf"),
            "delta_loop_translation": float("inf"),
        }

    inc_h = inc_cycle.hysteresis_rmse if not inc_cycle.failed else 0.0
    inc_l = inc_cycle.loop_translation_error if not inc_cycle.failed else 0.0
    d_hyst = float(cand_cycle.hysteresis_rmse - inc_h)
    d_loop = float(cand_cycle.loop_translation_error - inc_l)

    veto = (d_hyst > h_lim) or (d_loop > l_lim)
    return {
        "cycle_veto": bool(veto),
        "reason": "excess_cycle_drift" if veto else "cycle_consistent",
        "delta_hysteresis": d_hyst,
        "delta_loop_translation": d_loop,
    }
