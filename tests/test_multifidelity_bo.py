"""Tests for Pillar III: 10D Multi-Fidelity SLAM BO and coupledharm integration."""

import numpy as np

from axisforge_bo.archive import TaskArchive, TaskRecord
from bifrost.multifidelity_slam_bo import generate_slam_task, run_optimizer_episode
import coupledharm as ch


def test_bifrost_bo_beats_fontan_civera_on_stiff_bias_and_certifies_coupling():
    archive = TaskArchive()
    src_task = generate_slam_task(100, "src_0", group="slam_bench")
    archive.add(
        TaskRecord(
            task_id="src_0",
            group="slam_bench",
            completed_at="2026-12-01T00:00:00Z",
            context={"scene": "urban"},
            embedding=tuple(src_task.context.tolist()),
            observations=({"x": src_task.theta_opt.tolist(), "loss": 0.05, "cost_seconds": 1.0},),
            versions={"bifrost": "0.1.0"},
            seeds={"init": 100},
            model_hyperparameters={"kernel": "matern52"},
        )
    )

    fc_harms, bf_harms = 0, 0
    fc_ates, bf_ates = [], []
    for s in range(12):
        task = generate_slam_task(200 + s, f"target_{s}", group="slam_bench")
        noise = np.random.default_rng(500 + s).normal(size=(96, 4))
        res_fc = run_optimizer_episode("fontan_civera_gtf_bo", task, noise, budget_units=12.0, seed=s)
        res_bf = run_optimizer_episode("bifrost_bo", task, noise, budget_units=12.0, archive=archive, seed=s)
        fc_harms += int(res_fc["harmful"])
        bf_harms += int(res_bf["harmful"])
        fc_ates.append(res_fc["true_ate"])
        bf_ates.append(res_bf["true_ate"])

    assert bf_harms <= fc_harms
    assert float(np.mean(bf_ates)) < float(np.mean(fc_ates))

    # Verify coupledharm BernsteinBand works cleanly on stratified harm counts
    band = ch.BernsteinBand.from_counts([1, 1, 0, 0, 0], n=25, gamma=0.05).certify(alpha=0.25)
    assert len(band.accept_intervals) >= 1
