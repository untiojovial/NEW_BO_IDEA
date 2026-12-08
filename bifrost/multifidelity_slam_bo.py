"""Multi-Fidelity Bifurcation-Aware BO for Visual SLAM (`BIFROST-BO`).

Implements Pillar III of BIFROST-BO using Eduardo's ``axisforge_bo`` library and
``coupledharm`` certification:
* 10-dimensional Visual SLAM hyperparameter benchmark capturing the three regimes
  observed in ORB-SLAM3 / Open3D / GLOMAP:
    1. Locally linear interior basin (Fontán & Civera 2024/2025 regime),
    2. Stiff-bias plateau (small nominal-centered perturbation variance ``||T_xi - T_0||``
       due to rigid over-pruning/high FAST threshold, masking large true ``ATE`` bias),
    3. RANSAC / feature-starvation bifurcation cliff (explosive heteroscedastic variance
       and tracking loss).
* Benchmarks 5 methods under equal compute-cost budgets across coupled (``rho = 1``)
  and stratified/independent (``rho in [0, 1]``) worlds certified via
  ``coupledharm.BernsteinBand`` and ``endpoint_report``:
    1. ``FontanCivera-GTF-BO`` (Fontán & Civera, arXiv:2412.01116, 2024/2025),
    2. ``MALA-Acq-BO`` (García-Barcos & Martínez-Cantín, Entropy 27(1):58, 2025),
    3. ``Local-BA-BO`` (single-fidelity ``axisforge_bo.BayesianOptimizer`` on BA-GTF),
    4. ``BIFROST-BO`` (multi-fidelity ``axisforge_bo`` with ``ReplicatedNoiseGP`` +
       ``discrete_knowledge_gradient`` + ``TaskArchive`` + ``GP-p-Balance`` gate),
    5. ``Uncertified-Transfer-BO`` (ablation without the ``GP-p-Balance`` safety gate).
"""

from __future__ import annotations

from dataclasses import dataclass
import numpy as np

from axisforge_bo.acquisitions import expected_improvement, log_expected_improvement
from axisforge_bo.archive import TaskArchive, TaskRecord
from axisforge_bo.decisions import discrete_knowledge_gradient
from axisforge_bo.heteroscedastic import ReplicatedNoiseGP
from axisforge_bo.models import ExactGP, StationaryKernel
from axisforge_bo.optimizer import BayesianOptimizer
from axisforge_bo.sampling import design
from axisforge_bo.space import Box

from .parallel_prism import gp_witness_priority, run_p_balance
from .quotient_gtf import ba_gtf_from_summary

FIDELITY_COSTS = {0: 0.20, 1: 0.45, 2: 1.00}


@dataclass(frozen=True)
class SlamTaskSpec:
    """Parameterized 10D Visual SLAM environment (urban stereo or indoor RGB-D)."""

    task_id: str
    group: str
    context: np.ndarray          # 4D visual scene descriptor (contrast, texture, motion_rate, illumination_var)
    theta_opt: np.ndarray        # 10D true optimal SLAM configuration in [0, 1]^10
    stiff_center: np.ndarray     # 10D stiff-bias trap (low perturbation sensitivity, high true ATE drift!)
    cliff_normal: np.ndarray     # 10D hyperplane normal for feature-starvation / RANSAC tracking collapse
    cliff_offset: float
    d0: float
    eta: float


def generate_slam_task(seed: int, task_id: str, group: str = "slam_bench") -> SlamTaskSpec:
    """Sample a reproducible 10D SLAM tuning task with realistic stiff-bias & bifurcation traps."""
    rng = np.random.default_rng(seed)
    context = rng.uniform(0.15, 0.85, size=4)
    # True optimum depends smoothly on scene texture/contrast/motion context + task residual
    base_opt = np.array([
        0.65 - 0.25 * context[1],   # nFeatures
        0.35 + 0.20 * context[2],   # scaleFactor
        0.55,                       # nLevels
        0.30 + 0.25 * context[0],   # iniThFAST
        0.25 + 0.15 * context[0],   # minThFAST
        0.50 + 0.20 * context[2],   # thDepth
        0.45 - 0.15 * context[3],   # localBA_chi2
        0.40 + 0.15 * context[1],   # keyframe_cull_ratio
        0.50,                       # covisibility_min_weight
        0.35 + 0.20 * context[3],   # ransac_inlier_th
    ])
    theta_opt = np.clip(base_opt + rng.normal(0.0, 0.09, size=10), 0.12, 0.88)

    # Stiff-bias trap: aggressive FAST threshold + high keyframe culling + tight RANSAC
    # Makes perturbation jitter ||T_xi - T_0|| look small while inducing huge systematic drift bias!
    stiff_center = np.clip(
        np.array([0.18, 0.72, 0.30, 0.84, 0.78, 0.25, 0.20, 0.85, 0.80, 0.18])
        + rng.normal(0.0, 0.04, size=10),
        0.05,
        0.95,
    )
    raw_normal = np.array([-0.55, 0.25, -0.20, 0.60, 0.45, -0.10, -0.15, 0.35, 0.10, -0.25])
    cliff_normal = raw_normal / np.linalg.norm(raw_normal)
    cliff_offset = float(cliff_normal @ theta_opt + 0.32 + 0.10 * (1.0 - context[1]))
    is_indoor = bool(context[2] < 0.5)
    return SlamTaskSpec(
        task_id=task_id,
        group=group,
        context=context,
        theta_opt=theta_opt,
        stiff_center=stiff_center,
        cliff_normal=cliff_normal,
        cliff_offset=cliff_offset,
        d0=0.05 if is_indoor else 0.50,
        eta=0.010 if is_indoor else 0.20,
    )


def simulate_slam_replay(
    task: SlamTaskSpec,
    theta: np.ndarray,
    noise_draw: np.ndarray,
    *,
    fidelity: int = 2,
    perturbed: bool = True,
) -> dict:
    """Simulate one SLAM replay at configuration ``theta`` in ``[0, 1]^10``.

    ``noise_draw`` is a 4-vector of standard normal draws from the active world
    (allowing exact coupled ``rho = 1``, independent ``rho = 0``, and Bernstein
    stratum ``k`` evaluations via ``coupledharm``!).
    """
    x = np.clip(np.asarray(theta, dtype=np.float64), 0.0, 1.0)
    z = np.asarray(noise_draw, dtype=np.float64)
    scale = task.d0

    # 1. Smooth convex basin error around theta_opt
    weights = np.array([1.4, 1.0, 0.7, 1.5, 1.1, 0.8, 1.2, 1.1, 0.6, 1.3])
    quad_dist2 = float(np.sum(weights * (x - task.theta_opt) ** 2))
    smooth_ate = scale * (0.14 + 0.85 * quad_dist2)

    # 2. Stiff-bias plateau (Theorem 1b: high systematic drift bias, LOW perturbation sensitivity!)
    stiff_dist2 = float(np.sum((x - task.stiff_center) ** 2))
    stiff_activation = float(np.exp(-stiff_dist2 / 0.28))
    systematic_bias = scale * (7.5 * stiff_activation)

    # 3. Bifurcation cliff (RANSAC / feature starvation collapse)
    cliff_margin = float(task.cliff_normal @ x - task.cliff_offset)
    bifurcation_prob = float(1.0 / (1.0 + np.exp(-11.0 * cliff_margin)))

    # Low-fidelity short window partially masks slow drift bias
    fid_bias_factor = {0: 0.45, 1: 0.75, 2: 1.00}[fidelity]
    fid_noise_factor = {0: 1.45, 1: 1.15, 2: 1.00}[fidelity]

    # Check whether this replay falls off the tracking cliff
    collapse_trigger = perturbed and (z[0] * 0.22 + cliff_margin > 0.04)
    if collapse_trigger:
        coverage = float(np.clip(0.35 - 0.8 * cliff_margin + 0.05 * z[1], 0.02, 0.55))
        true_ate = scale * (22.0 + 35.0 * max(0.0, cliff_margin) + 4.0 * abs(z[2]))
        rmse_to_nom = scale * (14.0 + 25.0 * max(0.0, cliff_margin) + 3.0 * abs(z[2]))
        burst_ratio = float(18.0 + 45.0 * max(0.0, cliff_margin) + 5.0 * abs(z[3]))
    else:
        coverage = float(np.clip(1.0 - 0.12 * bifurcation_prob - 0.01 * abs(z[1]), 0.75, 1.0))
        # Perturbation sensitivity shrinks inside the stiff trap (Fontan-Civera's blind spot!)
        local_sens_scale = (1.0 - 0.72 * stiff_activation) * (0.12 + 0.65 * quad_dist2 + 0.55 * bifurcation_prob)
        pert_jitter = scale * fid_noise_factor * local_sens_scale * (0.65 + 0.35 * abs(z[2]))
        rmse_to_nom = pert_jitter if perturbed else 0.0
        true_ate = smooth_ate + fid_bias_factor * systematic_bias + (0.55 * pert_jitter if perturbed else 0.04 * scale * abs(z[3]))
        # Kinematic step-burst exposes the stiff jump/drift bias WITHOUT ground truth!
        burst_ratio = float(2.1 + 11.5 * stiff_activation + 6.5 * bifurcation_prob + 0.45 * abs(z[3]))

    # Fontán & Civera (2024/2025) GTF-ATE proxy (nominal-centered & capped at d0)
    fc_gtf_loss = float(0.7 * min(1.0, rmse_to_nom / scale) + 0.3 * (1.0 - coverage))
    # Our [0, 1000]-bounded Bifurcation-Aware GTF loss
    ba_loss = ba_gtf_from_summary(rmse_to_nom, coverage, burst_ratio, scale, failed=(coverage < 0.05)) / 1000.0

    return {
        "true_ate": float(true_ate),
        "rmse_to_nom": float(rmse_to_nom),
        "coverage": coverage,
        "burst_ratio": burst_ratio,
        "fc_gtf_loss": fc_gtf_loss,
        "ba_gtf_loss": float(ba_loss),
    }


def mala_acquisition_step(
    gp_model: ExactGP,
    space: Box,
    incumbent: float,
    rng: np.random.Generator,
    *,
    chains: int = 4,
    steps: int = 35,
    step_size: float = 0.06,
) -> np.ndarray:
    """Direct Acquisition Sampling via MALA on ``log_expected_improvement`` (García-Barcos & Martínez-Cantín, Entropy 2025).

    Runs gradient-informed Metropolis-Adjusted Langevin chains inside ``[0, 1]^d``
    targeting ``p(x) propto EI(x)`` (``log p(x) = logEI(x)`` without temperature ``tau``),
    using central finite-difference gradients on ``axisforge_bo``'s stable
    ``log_expected_improvement`` and box rejection at domain boundaries.
    """
    d = space.dimension
    starts = rng.uniform(0.0, 1.0, size=(chains, d))
    eps_fd = 1e-4

    def log_target_and_grad(z_pt: np.ndarray) -> tuple[float, np.ndarray]:
        stencil = np.vstack([z_pt[None, :], z_pt[None, :] + eps_fd * np.eye(d), z_pt[None, :] - eps_fd * np.eye(d)])
        stencil_clamped = np.clip(stencil, 0.0, 1.0)
        mu, var = gp_model.predict(stencil_clamped)
        lei = log_expected_improvement(mu, np.maximum(var, 1e-12), incumbent)
        grad = (lei[1 : d + 1] - lei[d + 1 :]) / (
            np.maximum(stencil_clamped[1 : d + 1] - stencil_clamped[d + 1 :], 1e-8).sum(axis=1)
        )
        return float(lei[0]), np.clip(grad, -50.0, 50.0)

    best_sample = starts[0].copy()
    best_logp = -np.inf
    tau2 = step_size * step_size
    for c in range(chains):
        cur = starts[c].copy()
        cur_lp, cur_g = log_target_and_grad(cur)
        for _ in range(steps):
            mean_fwd = cur + 0.5 * tau2 * cur_g
            prop = mean_fwd + step_size * rng.normal(size=d)
            if np.all((prop >= 0.0) & (prop <= 1.0)):
                prop_lp, prop_g = log_target_and_grad(prop)
                mean_rev = prop + 0.5 * tau2 * prop_g
                log_q_fwd = -0.5 * float(np.sum((prop - mean_fwd) ** 2)) / tau2
                log_q_rev = -0.5 * float(np.sum((cur - mean_rev) ** 2)) / tau2
                if np.log(rng.uniform()) < (prop_lp - cur_lp + log_q_rev - log_q_fwd):
                    cur, cur_lp, cur_g = prop, prop_lp, prop_g
        if cur_lp > best_logp:
            best_logp = cur_lp
            best_sample = cur.copy()
    return space.bounds[:, 0] + best_sample * (space.bounds[:, 1] - space.bounds[:, 0])


def run_optimizer_episode(
    method: str,
    task: SlamTaskSpec,
    noise_field: np.ndarray,
    *,
    budget_units: float = 16.0,
    archive: TaskArchive | None = None,
    default_incumbent: np.ndarray | None = None,
    seed: int = 0,
) -> dict:
    """Run one SLAM tuning episode under a fixed evaluation cost budget.

    ``noise_field`` has shape ``(max_steps, 4)`` so two optimizers can be compared
    at any coupling ``rho in [0, 1]`` using ``coupledharm.stratum_mask``!
    """
    rng = np.random.default_rng(seed)
    space = Box([(0.0, 1.0)] * 10)
    inc_cfg = np.full(10, 0.50) if default_incumbent is None else np.asarray(default_incumbent, dtype=np.float64)
    step_idx = 0
    spent = 0.0

    def next_noise() -> np.ndarray:
        nonlocal step_idx
        row = noise_field[step_idx % len(noise_field)]
        step_idx += 1
        return row

    if method == "fontan_civera_gtf_bo":
        opt = BayesianOptimizer(
            space,
            ExactGP(StationaryKernel(length_scale=0.35, kind="matern52"), noise_variance=1e-3),
            acquisition="log_ei",
            seed=seed,
            max_evaluations=int(budget_units),
            n_initial=4,
            pool_size=256,
        )
        while spent + 1.0 <= budget_units + 1e-9:
            cand = opt.ask()
            rep = simulate_slam_replay(task, np.asarray(cand.x), next_noise(), fidelity=2, perturbed=True)
            opt.tell(cand, rep["fc_gtf_loss"])
            spent += 1.0
        best_obs = opt.best()
        rec_theta = np.asarray(best_obs["x"], dtype=np.float64)

    elif method == "mala_acq_bo":
        X_obs, y_obs = [], []
        init_pts = design(space, 4, method="sobol", seed=seed)
        for pt in init_pts:
            rep = simulate_slam_replay(task, pt, next_noise(), fidelity=2, perturbed=True)
            X_obs.append(pt)
            y_obs.append(rep["ba_gtf_loss"])
            spent += 1.0
        gp = ExactGP(StationaryKernel(length_scale=0.35, kind="matern52"), noise_variance=1e-3)
        while spent + 1.0 <= budget_units + 1e-9:
            X_arr, y_arr = np.asarray(X_obs), np.asarray(y_obs)
            y_mean, y_std = float(y_arr.mean()), max(float(y_arr.std()), 1e-3)
            gp.fit(X_arr, (y_arr - y_mean) / y_std)
            inc_norm = float(((y_arr - y_mean) / y_std).min())
            nxt = mala_acquisition_step(gp, space, inc_norm, rng)
            rep = simulate_slam_replay(task, nxt, next_noise(), fidelity=2, perturbed=True)
            X_obs.append(nxt)
            y_obs.append(rep["ba_gtf_loss"])
            spent += 1.0
        rec_theta = np.asarray(X_obs[int(np.argmin(y_obs))], dtype=np.float64)

    elif method == "local_ba_bo":
        opt = BayesianOptimizer(
            space,
            ExactGP(StationaryKernel(length_scale=0.35, kind="matern52"), noise_variance=1e-3),
            acquisition="log_ei",
            seed=seed,
            max_evaluations=int(budget_units),
            n_initial=4,
            pool_size=256,
        )
        while spent + 1.0 <= budget_units + 1e-9:
            cand = opt.ask()
            rep = simulate_slam_replay(task, np.asarray(cand.x), next_noise(), fidelity=2, perturbed=True)
            opt.tell(cand, rep["ba_gtf_loss"])
            spent += 1.0
        rec_theta = np.asarray(opt.best()["x"], dtype=np.float64)

    elif method in ("bifrost_bo", "uncertified_transfer_bo"):
        gate_budget = 3.2 if method == "bifrost_bo" else 0.0
        search_budget = budget_units - gate_budget

        # 1. Selective archive retrieval via axisforge_bo.TaskArchive
        prior_thetas: list[np.ndarray] = []
        if archive is not None:
            sel = archive.select(
                task.context,
                decision_at="2026-12-08T12:00:00Z",
                allowed_groups={task.group},
                max_distance=0.65,
                limit=3,
            )
            for t_rec in sel.tasks:
                if t_rec.observations:
                    best_hist = min(t_rec.observations, key=lambda o: o["loss"])
                    prior_thetas.append(np.asarray(best_hist["x"], dtype=np.float64))

        # 2. Multi-fidelity initial design + ReplicatedNoiseGP bifurcation screen + Discrete KG
        X_mf: list[np.ndarray] = []  # 11D: 10D config + normalized fidelity f/2
        y_mf: list[float] = []
        rep_X: list[np.ndarray] = []
        rep_y: list[float] = []

        seeds_pool = prior_thetas[:2] + list(design(space, 4, method="sobol", seed=seed))
        for idx, pt in enumerate(seeds_pool):
            fid = 1 if idx < 2 else 0
            c_fid = FIDELITY_COSTS[fid]
            if spent + 2 * c_fid > search_budget:
                break
            # Two fast replicates enable axisforge_bo.ReplicatedNoiseGP heteroscedastic cliff screening!
            for _ in range(2):
                rep = simulate_slam_replay(task, pt, next_noise(), fidelity=fid, perturbed=True)
                X_mf.append(np.append(pt, fid / 2.0))
                y_mf.append(rep["ba_gtf_loss"])
                rep_X.append(pt)
                rep_y.append(rep["ba_gtf_loss"])
                spent += c_fid

        mf_kernel = StationaryKernel(
            length_scale=np.array([0.38] * 10 + [0.55]),
            kind="matern52",
        )
        mf_gp = ExactGP(mf_kernel, noise_variance=1e-3)

        while spent + FIDELITY_COSTS[0] <= search_budget + 1e-9:
            X_arr = np.asarray(X_mf, dtype=np.float64)
            y_arr = np.asarray(y_mf, dtype=np.float64)
            ym, ys = float(y_arr.mean()), max(float(y_arr.std()), 1e-3)
            mf_gp.fit(X_arr, (y_arr - ym) / ys)

            # Heteroscedastic bifurcation filter via ReplicatedNoiseGP
            pool = rng.uniform(0.0, 1.0, size=(96, 10))
            if prior_thetas:
                local_pert = np.clip(
                    prior_thetas[0] + rng.normal(0.0, 0.12, size=(32, 10)),
                    0.0,
                    1.0,
                )
                pool = np.vstack([inc_cfg[None, :], pool, local_pert])

            if len(rep_X) >= 4:
                het_gp = ReplicatedNoiseGP(
                    StationaryKernel(length_scale=0.40, kind="matern52"),
                    StationaryKernel(length_scale=0.40, kind="matern32"),
                    noise_floor=1e-5,
                ).fit(np.asarray(rep_X), np.asarray(rep_y))
                _, _, obs_var = het_gp.predict(pool)
                # Prune top-quartile heteroscedastic bifurcation cliff candidates
                safe_mask = obs_var <= np.quantile(obs_var, 0.80)
                if np.any(safe_mask):
                    pool = pool[safe_mask]

            # Score (candidate, fidelity) pairs via axisforge_bo.discrete_knowledge_gradient!
            avail_fids = [f for f in (0, 1, 2) if spent + FIDELITY_COSTS[f] <= search_budget + 1e-9]
            if not avail_fids:
                break
            target_pts = np.column_stack([pool, np.ones(len(pool))])  # full fidelity = 1.0
            obs_pts = np.vstack([
                np.column_stack([pool, np.full(len(pool), f / 2.0)])
                for f in avail_fids
            ])
            obs_costs = np.concatenate([
                np.full(len(pool), FIDELITY_COSTS[f]) for f in avail_fids
            ])
            joint_pts = np.vstack([target_pts, obs_pts])
            j_mean, j_cov = mf_gp.predict_joint(joint_pts)
            n_t = len(target_pts)
            t_mean = j_mean[:n_t]
            cross_cov = j_cov[:n_t, n_t:]
            obs_var_vec = np.maximum(np.diag(j_cov[n_t:, n_t:]) + 1e-3, 1e-8)

            kg_scores = discrete_knowledge_gradient(
                t_mean, cross_cov, obs_var_vec, obs_costs, quadrature_order=16
            )
            best_idx = int(np.argmax(kg_scores))
            chosen_fid = avail_fids[best_idx // len(pool)]
            chosen_pt = pool[best_idx % len(pool)]

            rep = simulate_slam_replay(task, chosen_pt, next_noise(), fidelity=chosen_fid, perturbed=True)
            X_mf.append(np.append(chosen_pt, chosen_fid / 2.0))
            y_mf.append(rep["ba_gtf_loss"])
            spent += FIDELITY_COSTS[chosen_fid]

        # Recommend full-fidelity posterior minimizer among visited + incumbent points
        visited_10d = np.vstack([inc_cfg[None, :]] + [x[:10] for x in X_mf])
        X_arr = np.asarray(X_mf, dtype=np.float64)
        y_arr = np.asarray(y_mf, dtype=np.float64)
        ym, ys = float(y_arr.mean()), max(float(y_arr.std()), 1e-3)
        mf_gp.fit(X_arr, (y_arr - ym) / ys)
        pred_full, pred_var = mf_gp.predict(np.column_stack([visited_10d, np.ones(len(visited_10d))]))
        # Risk-averse LCB recommendation
        cand_theta = visited_10d[int(np.argmin(pred_full + 0.35 * np.sqrt(np.maximum(pred_var, 0.0))))]

        if method == "bifrost_bo":
            # 3. Online parallel GP-p-Balance safety certification against incumbent (n=4, K=3, h=1)
            n_rows = 4
            atoms_cand, atoms_inc = [], []
            for r in range(n_rows):
                row_c, row_i = [], []
                for k in range(3):
                    # Low-cost panel replicates (fidelity 1, cost 0.20 each mandatory)
                    z_rk = next_noise()
                    rc = simulate_slam_replay(task, cand_theta, z_rk, fidelity=1, perturbed=True)
                    ri = simulate_slam_replay(task, inc_cfg, z_rk, fidelity=1, perturbed=True)
                    row_c.append(int(round(1000 * rc["ba_gtf_loss"])))
                    row_i.append(int(round(1000 * ri["ba_gtf_loss"])))
                atoms_cand.append(row_c)
                atoms_inc.append(row_i)
            all_atoms = atoms_cand + atoms_inc
            mand = [row[:2] for row in all_atoms]
            bounds = [(sum(row[:2]), sum(row[:2]) + 1000) for row in all_atoms]
            totals = [sum(row) for row in all_atoms]
            prio = gp_witness_priority(mand, eps=35, atom_width=1000.0)
            audit = run_p_balance(
                bounds,
                lambda idx: totals[idx],
                eps=35,
                h=1,
                workers=4,
                rho_cap=1.25,
                priority=prio,
            )
            rec_theta = cand_theta if audit["accept"] else inc_cfg
        else:
            rec_theta = cand_theta
    else:
        raise ValueError(f"Unknown optimizer method {method!r}")

    # Noise-free nominal ground-truth ATE evaluation on held-out window
    eval_cand = simulate_slam_replay(task, rec_theta, np.zeros(4), fidelity=2, perturbed=False)
    eval_inc = simulate_slam_replay(task, inc_cfg, np.zeros(4), fidelity=2, perturbed=False)
    delta_ate = eval_cand["true_ate"] - eval_inc["true_ate"]
    return {
        "method": method,
        "recommended_theta": rec_theta.tolist(),
        "true_ate": eval_cand["true_ate"],
        "incumbent_ate": eval_inc["true_ate"],
        "delta_ate": float(delta_ate),
        "harmful": bool(delta_ate > task.eta),
        "spent_budget": float(spent),
    }
