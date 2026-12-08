"""Property-based & adversarial verification of GP-p-Balance against Lean 4 theorems."""

import numpy as np

from bifrost.parallel_prism import gp_witness_priority, list_schedule_makespan, panel_wall_clock, run_p_balance
from prism import certificate, max_harm, refutation, run_policy


def test_prop10e_adversary_refutation_guarded():
    """On the Prop. 10e adversary (M = 1000), rounds pays 1001 while p-Balance pays 1."""
    M = 1000
    bounds = [(1, 2), (0, 1)]
    truth = [1, 0]
    prices = [float(M), 1.0]

    res_rounds = run_policy(bounds, lambda i: truth[i], eps=0, h=0, prices=prices, rule="rounds")
    assert not res_rounds["accept"]
    assert res_rounds["spent"] == M + 1

    for workers in (1, 2, 4):
        res_pb = run_p_balance(
            bounds,
            lambda i: truth[i],
            eps=0,
            h=0,
            prices=prices,
            workers=workers,
            rho_cap=1.0,
        )
        assert not res_pb["accept"]
        assert res_pb["spent"] == 1.0


def test_parallel_wave_depth_speedup_on_or_adversary():
    """On the 2(h+1)-OR adversary with unit prices, p=2(h+1) finishes in 1 parallel wave."""
    n, h = 4, 2
    active = h + 1  # 3 rows per arm => 6 active vertices
    bounds = [(0, 1)] * active + [(0, 0)] * (n - active) + [(0, 1)] * active + [(1, 1)] * (n - active)
    # Only the very last active vertex certifies (value 1 on right arm)
    truth = [1] * active + [0] * (n - active) + [0] * (active - 1) + [1] + [1] * (n - active)

    res_seq = run_p_balance(bounds, lambda i: truth[i], eps=0, h=h, workers=1, rho_cap=1.0)
    res_par = run_p_balance(bounds, lambda i: truth[i], eps=0, h=h, workers=2 * (h + 1), rho_cap=1.0)

    assert res_seq["accept"] and res_par["accept"]
    assert res_par["wave_count"] == 1
    assert res_seq["wave_count"] >= 2
    assert res_par["spent"] <= 2 * (h + 1) * 1.0


def test_3000_random_panels_exactness_and_lean4_competitive_bounds():
    """Verify 100% decision exactness, <= 2(h+1) C*, and <= 2*n*rho_cap*R* on 3,000 panels."""
    rng = np.random.default_rng(20261208)
    for trial in range(3000):
        n = int(rng.integers(1, 6))
        h = int(rng.integers(0, n))
        eps = int(rng.integers(0, 3))
        lo = rng.integers(0, 7, size=2 * n)
        span = rng.integers(0, 6, size=2 * n)
        hi = lo + span
        truth = np.array([int(rng.integers(lo[i], hi[i] + 1)) for i in range(2 * n)])
        bounds = [(int(lo[i]), int(hi[i])) for i in range(2 * n)]
        if trial % 3 == 0:
            prices = [1.0] * (2 * n)
        elif trial % 3 == 1:
            prices = [0.0 if rng.random() < 0.15 else float(rng.integers(1, 8)) for _ in range(2 * n)]
        else:
            p_c, p_i = float(rng.uniform(15.0, 35.0)), float(rng.uniform(15.0, 35.0))
            prices = [p_c] * n + [p_i] * n

        workers = int(rng.choice([1, 2, 4, 8]))
        rho_cap = float(rng.choice([1.0, 1.25, 2.0]))
        if trial % 2 == 0:
            fake_mand = np.column_stack([lo, (lo + hi) * 0.5])
            prio = gp_witness_priority(fake_mand, eps=eps, atom_width=6.0)
        else:
            prio = list(rng.permutation(2 * n))

        res = run_p_balance(
            bounds,
            lambda idx: int(truth[idx]),
            eps=eps,
            h=h,
            prices=prices,
            workers=workers,
            rho_cap=rho_cap,
            priority=prio,
        )
        expected_accept = max_harm(truth[:n].tolist(), truth[n:].tolist(), eps) <= h
        assert res["accept"] == expected_accept, f"Decision mismatch on trial {trial}"

        if expected_accept:
            opt_cert = certificate(bounds, truth.tolist(), eps, h, prices)
            assert opt_cert is not None
            c_star = opt_cert[0]
            assert res["spent"] <= 2 * (h + 1) * c_star + 1e-9
        else:
            opt_ref = refutation(bounds, truth.tolist(), eps, h, prices)
            assert opt_ref is not None
            r_star = opt_ref[0]
            assert res["spent"] <= 2 * n * rho_cap * r_star + 1e-9


def test_makespan_scheduler_properties():
    assert list_schedule_makespan([10.0, 10.0, 10.0, 10.0], workers=4) == 10.0
    assert list_schedule_makespan([10.0, 10.0, 10.0, 10.0], workers=2) == 20.0
    t_par = panel_wall_clock([5.0, 5.0], [4.0, 4.0, 4.0, 4.0], waves=[[0, 1, 2, 3]], workers=4)
    t_seq = panel_wall_clock([5.0, 5.0], [4.0, 4.0, 4.0, 4.0], waves=[[0], [1], [2], [3]], workers=4)
    assert abs(t_par - 9.0) < 1e-12
    assert abs(t_seq - 21.0) < 1e-12
