"""Tests for Pillar I: SE(3)-quotient triangle certificate, BA-GTF loss, and ReplicatedNoiseGP."""

import numpy as np
from scipy.spatial.transform import Rotation

from bifrost.quotient_gtf import (
    ATOM_MAX,
    TrajectoryKinematics,
    aligned_kabsch_rmse,
    ba_gtf_from_summary,
    heteroscedastic_bifurcation_score,
    quotient_gate_parameters,
    trajectory_kinematics,
)


def test_kabsch_quotient_metric_invariance_and_triangle_certificate():
    """Verify SE(3) rigid invariance, quotient triangle inequality, and sharpness."""
    rng = np.random.default_rng(42)
    for _ in range(200):
        L = 40
        t_cand = rng.normal(size=(L, 3)) * 5.0
        t_inc = t_cand + rng.normal(size=(L, 3)) * 0.15
        t_star = t_inc + rng.normal(size=(L, 3)) * 0.30

        # Apply arbitrary SE(3) rigid motions to each trajectory independently
        rot1 = Rotation.random(random_state=rng).as_matrix()
        shift1 = rng.normal(size=3) * 100.0
        t_cand_moved = t_cand @ rot1.T + shift1

        assert aligned_kabsch_rmse(t_cand_moved, t_cand) < 1e-10
        d_cross = aligned_kabsch_rmse(t_cand_moved, t_inc)
        ate_cand = aligned_kabsch_rmse(t_cand_moved, t_star)
        ate_inc = aligned_kabsch_rmse(t_inc, t_star)

        # Theorem 1: |ATE(T_cand, T*) - ATE(T_inc, T*)| <= d_S(T_cand, T_inc)
        assert abs(ate_cand - ate_inc) <= d_cross + 1e-9

        # Sharpness at T* = T_inc
        ate_cand_sharp = aligned_kabsch_rmse(t_cand_moved, t_inc)
        ate_inc_sharp = aligned_kabsch_rmse(t_inc, t_inc)
        assert abs((ate_cand_sharp - ate_inc_sharp) - d_cross) < 1e-10


def test_ba_gtf_bounded_and_strictly_monotonic_beyond_d0():
    """BA-GTF never exceeds [0, 1000] and avoids ceiling blindness above d0."""
    d0 = 0.05
    rmses = [0.005, 0.05, 0.25, 1.0, 10.0, 50.0, 192.0]
    losses = [ba_gtf_from_summary(r, 1.0, 2.0, d0) for r in rmses]
    assert all(0 <= val <= ATOM_MAX for val in losses)
    for a, b in zip(losses, losses[1:]):
        assert a < b, f"Expected strict increase across orders of magnitude, got {losses}"
    assert ba_gtf_from_summary(None, 0.0, 100.0, d0, failed=True) == ATOM_MAX


def test_kinematics_detects_teleportation_burst():
    stamps = np.linspace(0.0, 3.0, 31)
    # Smooth trajectory at 1 m/s
    smooth_poses = [np.hstack([np.eye(3), np.array([[0.1 * i], [0.0], [0.0]])]).reshape(-1).tolist() for i in range(31)]
    kin_smooth = trajectory_kinematics({"poses_wc": smooth_poses, "stamps": stamps.tolist()})
    assert not kin_smooth.failed
    assert kin_smooth.burst_ratio < 2.0

    # Divergent trajectory with sudden 50 m frame jump (stiff/Open3D divergence)
    jumpy_poses = list(smooth_poses)
    for i in range(20, 31):
        jumpy_poses[i] = np.hstack([np.eye(3), np.array([[50.0 + 0.1 * i], [0.0], [0.0]])]).reshape(-1).tolist()
    kin_jump = trajectory_kinematics({"poses_wc": jumpy_poses, "stamps": stamps.tolist()})
    assert kin_jump.burst_ratio > 100.0

    gate = quotient_gate_parameters(0.004, kin_jump, kin_smooth, eta=0.01)
    assert gate["kinematic_collapse"]
    assert not gate["triangle_certified"]


def test_replicated_noise_gp_detects_heteroscedastic_bifurcation():
    rng = np.random.default_rng(7)
    base_pts = np.linspace(0.1, 0.9, 6)[:, None]
    X_rep, y_rep = [], []
    for x in base_pts:
        sigma = 0.01 if x[0] < 0.55 else 0.45  # bifurcation cliff for x > 0.55
        for _ in range(4):
            X_rep.append(x)
            y_rep.append(float(0.2 * x[0] + rng.normal(0.0, sigma)))
    _, _, noise_var = heteroscedastic_bifurcation_score(
        np.asarray(X_rep),
        np.asarray(y_rep),
        np.array([[0.20], [0.85]]),
        length_scale=0.25,
    )
    assert noise_var[1] > 10.0 * noise_var[0]
