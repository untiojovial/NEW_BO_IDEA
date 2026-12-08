"""Study C: 10D Multi-Fidelity SLAM BO & Coupling-Certified Harm Curves (`coupledharm`).

Compares BIFROST-BO (built on ``axisforge_bo``: ``TaskArchive``, ``ReplicatedNoiseGP``,
``discrete_knowledge_gradient``, and ``GP-p-Balance``) against:
  * FontanCivera-GTF-BO (Fontán & Civera, arXiv:2412.01116, 2024/2025),
  * MALA-Acq-BO (García-Barcos & Martínez-Cantín, Entropy 27(1):58, 2025),
  * Local-BA-BO (single-fidelity ``axisforge_bo.BayesianOptimizer`` on BA-GTF),
  * Uncertified-Transfer-BO (ablation without the ``GP-p-Balance`` safety gate),
under equal evaluation budget B = 16.0 across 80 held-out target SLAM tasks, and
certifies simultaneous negative-transfer harm curves h(rho) over rho in [0, 1]
using ``coupledharm.BernsteinBand`` and ``endpoint_report``.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import numpy as np
from scipy import stats

from axisforge_bo.archive import TaskArchive, TaskRecord
from bifrost.multifidelity_slam_bo import generate_slam_task, run_optimizer_episode
import coupledharm as ch
from experiments.run_slam_confirmation import bca_ci95, verify_frozen_sha256

METHODS = (
    "fontan_civera_gtf_bo",
    "mala_acq_bo",
    "local_ba_bo",
    "uncertified_transfer_bo",
    "bifrost_bo",
)
N_ARCHIVE_SOURCES = 12
N_TARGET_TASKS = 80
BUDGET_UNITS = 16.0
STRATA_Q = 8
STRATA_N = 60


def build_historical_archive() -> TaskArchive:
    archive = TaskArchive()
    for idx in range(N_ARCHIVE_SOURCES):
        src = generate_slam_task(1000 + idx, f"archive_seq_{idx:02d}", group="slam_bench")
        archive.add(
            TaskRecord(
                task_id=src.task_id,
                group=src.group,
                completed_at="2026-12-01T00:00:00Z",
                context={"indoor": bool(src.d0 < 0.1)},
                embedding=tuple(src.context.tolist()),
                observations=(
                    {
                        "x": src.theta_opt.tolist(),
                        "loss": 0.04,
                        "cost_seconds": 1.0,
                        "observed_at": "2026-11-30T12:00:00Z",
                    },
                ),
                versions={"bifrost": "0.1.0"},
                seeds={"task": 1000 + idx},
                model_hyperparameters={"kernel": "matern52"},
            )
        )
    return archive


def _eval_part1_task(args: tuple) -> tuple[int, dict, dict]:
    t_idx, task, shared_world, fresh_worlds, archive = args
    c_out = {}
    i_out = {}
    for m_idx, m in enumerate(METHODS):
        c_out[m] = run_optimizer_episode(
            m,
            task,
            shared_world,
            budget_units=BUDGET_UNITS,
            archive=archive,
            seed=7000 + t_idx,
        )
        i_out[m] = run_optimizer_episode(
            m,
            task,
            fresh_worlds[m_idx],
            budget_units=BUDGET_UNITS,
            archive=archive,
            seed=9000 + 31 * m_idx + t_idx,
        )
    return t_idx, c_out, i_out


def _eval_part2_item(args: tuple) -> tuple[int, int, int, int]:
    k, j, task, world_x, world_coupled, archive = args
    res_local = run_optimizer_episode("local_ba_bo", task, world_x, budget_units=BUDGET_UNITS, seed=800 + j)
    res_bf = run_optimizer_episode(
        "bifrost_bo", task, world_coupled, budget_units=BUDGET_UNITS, archive=archive, seed=800 + j
    )
    res_un = run_optimizer_episode(
        "uncertified_transfer_bo",
        task,
        world_coupled,
        budget_units=BUDGET_UNITS,
        archive=archive,
        seed=800 + j,
    )
    res_fc = run_optimizer_episode(
        "fontan_civera_gtf_bo", task, world_coupled, budget_units=BUDGET_UNITS, seed=800 + j
    )
    h_bf = int(res_bf["true_ate"] - res_local["true_ate"] > task.eta)
    h_un = int(res_un["true_ate"] - res_local["true_ate"] > task.eta)
    h_fc = int(res_fc["true_ate"] - res_local["true_ate"] > task.eta)
    return k, h_bf, h_un, h_fc


def run_study_c(repo_root: Path) -> dict:
    from concurrent.futures import ProcessPoolExecutor
    import os

    verify_frozen_sha256(repo_root)
    archive = build_historical_archive()
    rng_master = np.random.default_rng(20261208)

    # Pre-draw Part 1 worlds in exact sequential order for deterministic parity
    part1_jobs = []
    for t_idx in range(N_TARGET_TASKS):
        task = generate_slam_task(3000 + t_idx, f"target_seq_{t_idx:03d}", group="slam_bench")
        shared_world = rng_master.normal(size=(128, 4))
        fresh_worlds = [rng_master.normal(size=(128, 4)) for _ in METHODS]
        part1_jobs.append((t_idx, task, shared_world, fresh_worlds, archive))

    # Pre-draw Part 2 Bernstein stratum worlds in exact sequential order
    part2_jobs = []
    for k in range(STRATA_Q + 1):
        for j in range(STRATA_N):
            task = generate_slam_task(6000 + 100 * k + j, f"stratum_{k}_{j}", group="slam_bench")
            world_x = rng_master.normal(size=(64, 4))
            world_z = rng_master.normal(size=(64, 4))
            mask = ch.stratum_mask(STRATA_Q, k, rng_master)
            world_coupled = world_z.copy()
            world_coupled[:4] = world_x[:4]
            for s_idx, keep in enumerate(mask):
                if keep:
                    start = 4 + s_idx * 7
                    world_coupled[start : start + 7] = world_x[start : start + 7]
            part2_jobs.append((k, j, task, world_x, world_coupled, archive))

    coupled_results = {m: [None] * N_TARGET_TASKS for m in METHODS}
    indep_results = {m: [None] * N_TARGET_TASKS for m in METHODS}
    n_workers = max(1, os.cpu_count() or 1)

    with ProcessPoolExecutor(max_workers=n_workers) as pool:
        for t_idx, c_out, i_out in pool.map(_eval_part1_task, part1_jobs, chunksize=4):
            for m in METHODS:
                coupled_results[m][t_idx] = c_out[m]
                indep_results[m][t_idx] = i_out[m]

        strata_counts_bifrost = [0] * (STRATA_Q + 1)
        strata_counts_uncert = [0] * (STRATA_Q + 1)
        strata_counts_fc = [0] * (STRATA_Q + 1)
        for k, h_bf, h_un, h_fc in pool.map(_eval_part2_item, part2_jobs, chunksize=8):
            strata_counts_bifrost[k] += h_bf
            strata_counts_uncert[k] += h_un
            strata_counts_fc[k] += h_fc

    method_summaries = {}
    for m in METHODS:
        c_rows = coupled_results[m]
        i_rows = indep_results[m]
        norm_ates = [r["true_ate"] / (0.05 if r["incumbent_ate"] < 0.2 else 0.50) for r in c_rows]
        rel_impr = [(r["incumbent_ate"] - r["true_ate"]) / max(r["incumbent_ate"], 1e-6) for r in c_rows]
        harm_rho1 = [int(r["harmful"]) for r in c_rows]
        harm_rho0 = [int(r["harmful"]) for r in i_rows]
        method_summaries[m] = {
            "episodes": N_TARGET_TASKS,
            "normalized_ate_mean": float(np.mean(norm_ates)),
            "normalized_ate_ci95": bca_ci95(norm_ates),
            "relative_ate_improvement_mean": float(np.mean(rel_impr)),
            "relative_ate_improvement_ci95": bca_ci95(rel_impr),
            "harm_rate_vs_incumbent_rho1": float(np.mean(harm_rho1)),
            "harm_rate_vs_incumbent_rho0": float(np.mean(harm_rho0)),
        }

    bf_norm = np.array([
        r["true_ate"] / (0.05 if r["incumbent_ate"] < 0.2 else 0.50)
        for r in coupled_results["bifrost_bo"]
    ])
    paired_vs_bifrost = {}
    for m in ("fontan_civera_gtf_bo", "mala_acq_bo", "local_ba_bo", "uncertified_transfer_bo"):
        base_norm = np.array([
            r["true_ate"] / (0.05 if r["incumbent_ate"] < 0.2 else 0.50)
            for r in coupled_results[m]
        ])
        diff = base_norm - bf_norm
        wilcoxon_p = float(stats.wilcoxon(diff, alternative="greater").pvalue)
        paired_vs_bifrost[m] = {
            "normalized_ate_reduction_mean": float(np.mean(diff)),
            "normalized_ate_reduction_ci95": bca_ci95(diff),
            "wilcoxon_one_sided_p": wilcoxon_p,
            "win_rate": float(np.mean(bf_norm < base_norm)),
        }

    alpha_risk = 0.20
    band_bf = ch.BernsteinBand.from_counts(strata_counts_bifrost, n=STRATA_N, gamma=0.05)
    band_un = ch.BernsteinBand.from_counts(strata_counts_uncert, n=STRATA_N, gamma=0.05)
    band_fc = ch.BernsteinBand.from_counts(strata_counts_fc, n=STRATA_N, gamma=0.05)
    cert_bf = band_bf.certify(alpha=alpha_risk)
    cert_un = band_un.certify(alpha=alpha_risk)
    cert_fc = band_fc.certify(alpha=alpha_risk)

    out = {
        "protocol_sha256_verified": True,
        "budget_units": BUDGET_UNITS,
        "archive_sources": N_ARCHIVE_SOURCES,
        "target_episodes": N_TARGET_TASKS,
        "method_summaries": method_summaries,
        "paired_vs_bifrost": paired_vs_bifrost,
        "coupling_certification": {
            "alpha_risk": alpha_risk,
            "gamma_confidence": 0.05,
            "q": STRATA_Q,
            "n_per_stratum": STRATA_N,
            "bifrost_vs_local": {
                "counts": strata_counts_bifrost,
                "rates": [round(c / STRATA_N, 4) for c in strata_counts_bifrost],
                "accept_intervals": [list(iv) for iv in cert_bf.accept_intervals],
                "reject_intervals": [list(iv) for iv in cert_bf.reject_intervals],
                "upper_at_rho0": float(band_bf.upper[0]),
                "upper_at_rho1": float(band_bf.upper[-1]),
            },
            "uncertified_transfer_vs_local": {
                "counts": strata_counts_uncert,
                "rates": [round(c / STRATA_N, 4) for c in strata_counts_uncert],
                "accept_intervals": [list(iv) for iv in cert_un.accept_intervals],
                "reject_intervals": [list(iv) for iv in cert_un.reject_intervals],
                "upper_at_rho0": float(band_un.upper[0]),
                "upper_at_rho1": float(band_un.upper[-1]),
            },
            "fontan_civera_vs_local": {
                "counts": strata_counts_fc,
                "rates": [round(c / STRATA_N, 4) for c in strata_counts_fc],
                "accept_intervals": [list(iv) for iv in cert_fc.accept_intervals],
                "reject_intervals": [list(iv) for iv in cert_fc.reject_intervals],
                "upper_at_rho0": float(band_fc.upper[0]),
                "upper_at_rho1": float(band_fc.upper[-1]),
            },
        },
    }
    out_file = repo_root / "results" / "study_c_multifidelity_bo.json"
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(out, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    res = run_study_c(args.repo)
    print("=== STUDY C: 10D MULTI-FIDELITY SLAM BO RESULTS ===")
    for m, s in res["method_summaries"].items():
        print(
            f"  {m:26s} | NormATE={s['normalized_ate_mean']:.3f} { [round(x,3) for x in s['normalized_ate_ci95']] } "
            f"| RelImpr={100*s['relative_ate_improvement_mean']:+5.1f}% "
            f"| Harm(rho=1)={100*s['harm_rate_vs_incumbent_rho1']:4.1f}% | Harm(rho=0)={100*s['harm_rate_vs_incumbent_rho0']:4.1f}%"
        )
    print("=== BERNSTEIN BAND COUPLING CERTIFICATION (alpha = 0.20) ===")
    for k, v in res["coupling_certification"].items():
        if isinstance(v, dict):
            print(
                f"  {k:32s} | rates={v['rates']} | accept={v['accept_intervals']} | reject={v['reject_intervals']}"
            )


if __name__ == "__main__":
    main()
