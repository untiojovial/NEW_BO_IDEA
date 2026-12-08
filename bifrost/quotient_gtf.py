"""SE(3)-quotient triangle certificate and bifurcation-aware ground-truth-free (BA-GTF) loss.

Implements Pillar I of BIFROST-BO:
1. Exact Kabsch SE(3)-quotient pseudometric ``aligned_kabsch_rmse`` and the
   zero-ground-truth triangle certificate (``quotient_gate_parameters``; see
   ``Prism.quotient_triangle_certificate`` in ``formal/QuotientMetric.lean``).
2. Intrinsic Lie-algebra se(3) kinematic burst diagnostics ``trajectory_kinematics``
   that expose deterministic drift/teleportation bias cancelled by nominal-centered
   GTF-ATE (``Prism.gtf_bias_cancellation``).
3. Log-compressed [0, 1000]-bounded ``ba_gtf_atom_loss`` avoiding ceiling blindness
   (``Prism.cap_ceiling_blindness``) while remaining strictly inside closed PRISM
   intervals.
4. Replicate-based heteroscedastic bifurcation scoring via
   ``axisforge_bo.heteroscedastic.ReplicatedNoiseGP``.
"""

from __future__ import annotations

from dataclasses import dataclass
import numpy as np

from axisforge_bo.heteroscedastic import ReplicatedNoiseGP
from axisforge_bo.models import StationaryKernel

LOG_SENS_SPAN = float(np.log1p(1e4))  # 4 orders of magnitude above d0 before cap
LOG_BURST_SPAN = float(np.log1p(1e3))
SMOOTH_BURST_REF = 4.5  # physical p99/median frame-speed ratio threshold
ATOM_MAX = 1000


@dataclass(frozen=True)
class TrajectoryKinematics:
    """Ground-truth-free kinematic summary of one 3D camera trajectory."""

    failed: bool
    coverage: float
    median_speed: float
    p99_speed: float
    p99_accel: float
    p99_angular_rate: float
    burst_ratio: float


def poses_by_frame(record: dict) -> dict[int, np.ndarray]:
    """Extract valid 3x4 camera-to-world SE(3) matrices keyed by global frame index."""
    first = int(record.get("first", 0))
    return {
        first + idx: np.asarray(pose, dtype=np.float64).reshape(3, 4)
        for idx, pose in enumerate(record["poses_wc"])
        if pose is not None
    }


def aligned_kabsch_rmse(positions_a: np.ndarray, positions_b: np.ndarray) -> float:
    """Rigid SE(3) Kabsch quotient distance (no scale, no reflection) in metres."""
    x = np.asarray(positions_a, dtype=np.float64)
    y = np.asarray(positions_b, dtype=np.float64)
    if x.ndim != 2 or x.shape[1] != 3 or x.shape != y.shape or len(x) == 0:
        raise ValueError("expected matching non-empty (L, 3) position arrays")
    if not (np.isfinite(x).all() and np.isfinite(y).all()):
        raise ValueError("trajectory positions must be finite")
    xc = x - x.mean(axis=0)
    yc = y - y.mean(axis=0)
    u, _, vt = np.linalg.svd(xc.T @ yc)
    det_sign = 1.0 if np.linalg.det(vt.T @ u.T) > 0 else -1.0
    rot = vt.T @ np.diag([1.0, 1.0, det_sign]) @ u.T
    residuals = xc @ rot.T - yc
    return float(np.sqrt(np.mean(np.sum(residuals * residuals, axis=1))))


def cross_trajectory_rmse(record_a: dict, record_b: dict, min_common: int = 6) -> tuple[float, float]:
    """Return ``(d_S(T_a, T_b), common_coverage)`` on shared tracked frames."""
    n_total = max(len(record_a.get("poses_wc", ())), 1)
    if record_a.get("failed") or record_b.get("failed"):
        return float("inf"), 0.0
    pa = poses_by_frame(record_a)
    pb = poses_by_frame(record_b)
    common = sorted(pa.keys() & pb.keys())
    q_common = len(common) / n_total
    if len(common) < min_common:
        return float("inf"), q_common
    xa = np.array([pa[i][:, 3] for i in common], dtype=np.float64)
    xb = np.array([pb[i][:, 3] for i in common], dtype=np.float64)
    return aligned_kabsch_rmse(xa, xb), q_common


def trajectory_kinematics(record: dict, min_frames: int = 6) -> TrajectoryKinematics:
    """Compute ground-truth-free se(3) step-velocity, angular-rate and burst invariants."""
    raw_poses = record.get("poses_wc", [])
    stamps = np.asarray(record.get("stamps", []), dtype=np.float64)
    n_total = max(len(raw_poses), 1)
    poses = [np.asarray(p, dtype=np.float64).reshape(3, 4) if p is not None else None for p in raw_poses]
    valid_count = sum(p is not None for p in poses)
    coverage = valid_count / n_total
    if record.get("failed") or valid_count < min_frames:
        return TrajectoryKinematics(
            failed=True,
            coverage=coverage,
            median_speed=0.0,
            p99_speed=1e4,
            p99_accel=1e4,
            p99_angular_rate=1e3,
            burst_ratio=100.0,
        )
    speeds, ang_rates = [], []
    for i in range(1, len(poses)):
        if poses[i] is not None and poses[i - 1] is not None:
            dt = max(float(stamps[i] - stamps[i - 1]), 1e-3) if len(stamps) > i else (1.0 / 30.0)
            dp = poses[i][:, 3] - poses[i - 1][:, 3]
            speeds.append(float(np.linalg.norm(dp)) / dt)
            d_rot = poses[i - 1][:, :3].T @ poses[i][:, :3]
            cos_theta = float(np.clip((np.trace(d_rot) - 1.0) * 0.5, -1.0, 1.0))
            ang_rates.append(float(np.arccos(cos_theta)) / dt)
    if not speeds:
        return TrajectoryKinematics(
            failed=True,
            coverage=coverage,
            median_speed=0.0,
            p99_speed=1e4,
            p99_accel=1e4,
            p99_angular_rate=1e3,
            burst_ratio=100.0,
        )
    v = np.asarray(speeds, dtype=np.float64)
    w = np.asarray(ang_rates, dtype=np.float64)
    dv = np.abs(np.diff(v)) if len(v) > 1 else np.zeros(1, dtype=np.float64)
    med_v = max(float(np.median(v)), 1e-3)
    p99_v = float(np.quantile(v, 0.99))
    return TrajectoryKinematics(
        failed=False,
        coverage=coverage,
        median_speed=med_v,
        p99_speed=p99_v,
        p99_accel=float(np.quantile(dv, 0.99)),
        p99_angular_rate=float(np.quantile(w, 0.99)),
        burst_ratio=p99_v / med_v,
    )


def ba_gtf_from_summary(
    rmse_to_nominal: float | None,
    common_coverage: float,
    burst_ratio: float,
    d0: float,
    failed: bool = False,
) -> int:
    """Compute [0, 1000]-bounded Bifurcation-Aware GTF atom loss from scalar invariants.

    Unlike Fontán & Civera's linear GTF-ATE or PRISM-BO's hard-capped ``min(1, RMSE/d0)``,
    this loss:
    * stays strictly in ``{0, ..., 1000}`` (preserving exact PRISM interval validity),
    * increases strictly across 4 orders of magnitude ``RMSE in [0, 10^4 d0]``,
    * penalizes se(3) step-velocity bursts shared by nominal and perturbed trajectories,
    * heavily penalizes tracking-loss bifurcations ``1 - common_coverage``.
    """
    if d0 <= 0 or not np.isfinite(d0):
        raise ValueError("d0 must be positive and finite")
    if failed or rmse_to_nominal is None or not np.isfinite(rmse_to_nominal):
        return ATOM_MAX
    q = float(np.clip(common_coverage, 0.0, 1.0))
    sens_term = np.log1p(max(0.0, float(rmse_to_nominal)) / d0) / LOG_SENS_SPAN
    burst_excess = max(0.0, float(burst_ratio) - SMOOTH_BURST_REF) / SMOOTH_BURST_REF
    kin_term = np.log1p(burst_excess) / LOG_BURST_SPAN
    cov_term = 1.0 - q
    combined = min(1.0, 0.55 * sens_term + 0.25 * kin_term + 0.70 * cov_term)
    return int(round(ATOM_MAX * combined))


def ba_gtf_atom_loss(nominal_record: dict, disturbed_record: dict, d0: float) -> int:
    """Compute [0, 1000]-bounded BA-GTF atom loss directly from two replay records."""
    kin = trajectory_kinematics(disturbed_record)
    if nominal_record.get("failed") or kin.failed:
        return ATOM_MAX
    rmse, q_common = cross_trajectory_rmse(nominal_record, disturbed_record)
    if not np.isfinite(rmse):
        return ATOM_MAX
    return ba_gtf_from_summary(rmse, q_common, kin.burst_ratio, d0, failed=False)


def quotient_gate_parameters(
    cross_rmse: float,
    cand_kin: TrajectoryKinematics,
    inc_kin: TrajectoryKinematics,
    eta: float,
    *,
    eps_triangle: int = 1050,
    eps_strict: int = 55,
) -> dict:
    """Derive pre-audit gate parameters solely from the 2 mandatory nominal replays.

    By Theorem 1 (``Prism.quotient_triangle_certificate``), if ``cross_rmse <= eta``
    and nominal tracking coverage does not drop, ``Delta_ATE <= cross_rmse <= eta``
    holds deterministically for every conceivable ground truth ``T*``. The panel
    then audits solely for severe multi-seed tracking-collapse bifurcation
    (``eps_triangle``). When ``cross_rmse > eta``, ``eps_strict`` enforces strict
    perturbation and kinematic non-degradation.
    """
    if eta <= 0 or not np.isfinite(eta):
        raise ValueError("eta must be positive and finite")
    kin_collapse = (
        cand_kin.failed
        or cand_kin.coverage < 0.50
        or cand_kin.burst_ratio > max(20.0, 3.0 * max(inc_kin.burst_ratio, 1.0))
    )
    triangle_certified = (
        (not kin_collapse)
        and np.isfinite(cross_rmse)
        and (cross_rmse <= eta)
        and (cand_kin.coverage >= inc_kin.coverage - 0.05)
        and (cand_kin.coverage >= 0.85)
    )
    eps_eff = int(eps_triangle if triangle_certified else eps_strict)
    return {
        "kinematic_collapse": bool(kin_collapse),
        "triangle_certified": bool(triangle_certified),
        "cross_rmse": float(cross_rmse),
        "eps_effective": eps_eff,
    }


def heteroscedastic_bifurcation_score(
    X_replicated: np.ndarray,
    y_replicated: np.ndarray,
    X_query: np.ndarray,
    *,
    length_scale: float = 0.35,
    noise_floor: float = 1e-6,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Fit ``axisforge_bo.ReplicatedNoiseGP`` to separate smooth sensitivity from bifurcations.

    Returns ``(latent_mean, latent_variance, predicted_replicate_noise_variance)``
    at ``X_query``. Sudden spikes in ``predicted_replicate_noise_variance`` diagnose
    non-linear RANSAC / tracking-loss bifurcation cliffs where Fontán & Civera's
    first-order Taylor linearity breaks down.
    """
    model = ReplicatedNoiseGP(
        mean_kernel=StationaryKernel(length_scale=length_scale, kind="matern52"),
        noise_kernel=StationaryKernel(length_scale=length_scale, kind="matern32"),
        noise_floor=noise_floor,
    ).fit(X_replicated, y_replicated)
    mean, latent_var, obs_var = model.predict(X_query)
    replicate_noise_var = np.maximum(obs_var - latent_var, noise_floor)
    return mean, latent_var, replicate_noise_var
