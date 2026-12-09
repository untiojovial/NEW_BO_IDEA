"""Unit tests for SE(3) forward--backward cycle consistency (``bifrost.cycle_consistency``)."""

from __future__ import annotations

import numpy as np

from bifrost.cycle_consistency import cycle_consistency_gate, forward_backward_cycle_metrics


def _make_record(positions: np.ndarray, *, first: int = 300, reverse_traversal: bool = False) -> dict:
    pts = positions[::-1] if reverse_traversal else positions
    poses = []
    for p in pts:
        mat = np.eye(3, 4, dtype=np.float64)
        mat[:3, 3] = p
        poses.append(mat.reshape(-1).tolist())
    return {"first": first, "poses_wc": poses, "failed": False}


def test_exact_reversible_trajectory_has_zero_cycle_error() -> None:
    t = np.linspace(0.0, 2.0 * np.pi, 60)
    true_traj = np.column_stack([np.cos(t), np.sin(t), 0.2 * t])
    # Backward run in a different arbitrary SE(3) world frame still has zero cycle error!
    angle = 0.7
    R = np.array(
        [
            [np.cos(angle), -np.sin(angle), 0.0],
            [np.sin(angle), np.cos(angle), 0.0],
            [0.0, 0.0, 1.0],
        ]
    )
    shifted_rev = (true_traj[::-1] @ R.T) + np.array([3.5, -1.2, 0.8])
    fwd_rec = _make_record(true_traj, reverse_traversal=False)
    bwd_rec = _make_record(shifted_rev, reverse_traversal=False)

    cm = forward_backward_cycle_metrics(fwd_rec, bwd_rec)
    assert not cm.failed
    assert cm.hysteresis_rmse < 1e-10
    assert cm.loop_translation_error < 1e-10
    assert cm.loop_rotation_deg < 1e-7


def test_smooth_unlooped_drift_caught_by_cycle_gate() -> None:
    """Smooth constant-bias drift (zero burst spike, full coverage) triggers cycle veto."""
    n_frames = 100
    s = np.linspace(0.0, 1.0, n_frames)
    # True trajectory is an open arc (so nonlinear curvature + directional drift create hysteresis)
    true_traj = np.column_stack([2.0 * np.cos(1.4 * s), 2.0 * np.sin(1.4 * s), 0.3 * s])

    # Incumbent: negligible drift
    inc_fwd = _make_record(true_traj)
    inc_bwd = _make_record(true_traj[::-1])

    # Candidate: smooth quadratic/directional scale-skew drift accumulated per step
    step_bias = np.column_stack([0.08 * (s**2), -0.06 * (s**1.5), 0.04 * (s**2)])
    cand_fwd_pts = true_traj + step_bias
    # When integrating backward from frame N-1 to 0, bias accumulates in backward time (1 - s)
    s_rev = np.linspace(0.0, 1.0, n_frames)
    bwd_bias = np.column_stack([0.08 * (s_rev**2), -0.06 * (s_rev**1.5), 0.04 * (s_rev**2)])
    cand_bwd_pts = true_traj[::-1] + bwd_bias

    cand_fwd = _make_record(cand_fwd_pts)
    cand_bwd = _make_record(cand_bwd_pts)

    cm_inc = forward_backward_cycle_metrics(inc_fwd, inc_bwd)
    cm_cand = forward_backward_cycle_metrics(cand_fwd, cand_bwd)
    assert cm_inc.hysteresis_rmse < 1e-10
    assert cm_cand.hysteresis_rmse > 0.015
    assert cm_cand.loop_translation_error > 0.05

    gate = cycle_consistency_gate(
        cm_cand,
        cm_inc,
        cross_nominal_rmse=0.06,
        eta=0.005,
    )
    assert gate["cycle_veto"] is True
    assert gate["reason"] == "excess_cycle_drift"
