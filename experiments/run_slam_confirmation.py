"""Confirmatory evaluation of Studies A and B under frozen protocol & SHA-256 lock.

Study A: Parallel GP-p-Balance vs sequential cuts, balance, rounds and 512 random
orders on the original 58 sealed PRISM-BO panels (15 dev + 22 test ORB-SLAM3;
10 dev + 11 test Open3D), measuring decision exactness, CPU saving and parallel
wall-clock makespan saving at p in {1, 2, 4, 8} workers.

Study B: Quotient-Metric + Bifurcation-Aware Ground-Truth-Free (QM-BA-GTF)
certification + GP-p-Balance vs Fontán & Civera's GTF-style registered stability
proxy on both dev and blind held-out test sets (audit and evaluation windows).
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from random import Random
import numpy as np
from scipy import stats

from bifrost.parallel_prism import (
    gp_witness_priority,
    list_schedule_makespan,
    panel_wall_clock,
    run_p_balance,
)
from bifrost.quotient_gtf import TrajectoryKinematics, quotient_gate_parameters
from prism import max_harm, run_policy

WORKERS = (1, 2, 4, 8)
BOOT_RESAMPLES = 10000
BOOT_SEED = 20261208
PERMUTATIONS = 512


def verify_frozen_sha256(repo_root: Path) -> None:
    manifest = repo_root / "docs" / "FROZEN_CODE.sha256"
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        expected, rel_path = line.split(None, 1)
        actual = hashlib.sha256((repo_root / rel_path.strip()).read_bytes()).hexdigest()
        if actual != expected:
            raise RuntimeError(f"Frozen protocol hash mismatch for {rel_path}: {actual} != {expected}")


def bca_ci95(values: list[float] | np.ndarray) -> list[float] | None:
    arr = np.asarray(values, dtype=np.float64)
    if len(arr) < 3 or float(np.ptp(arr)) == 0.0:
        val = float(arr.mean()) if len(arr) else 0.0
        return [val, val]
    res = stats.bootstrap(
        (arr,),
        np.mean,
        n_resamples=BOOT_RESAMPLES,
        confidence_level=0.95,
        method="BCa",
        random_state=np.random.default_rng(BOOT_SEED),
    )
    return [float(res.confidence_interval.low), float(res.confidence_interval.high)]


def bca_lower95_one_sided(values: list[float] | np.ndarray) -> float:
    arr = np.asarray(values, dtype=np.float64)
    if len(arr) < 3 or float(np.ptp(arr)) == 0.0:
        return float(arr.mean())
    res = stats.bootstrap(
        (arr,),
        np.mean,
        n_resamples=BOOT_RESAMPLES,
        confidence_level=0.95,
        method="BCa",
        alternative="greater",
        random_state=np.random.default_rng(BOOT_SEED),
    )
    return float(res.confidence_interval.low)


def clopper_pearson_upper95(harmful_auth: int, total_auth: int) -> float | None:
    if total_auth == 0:
        return None
    if harmful_auth >= total_auth:
        return 1.0
    return float(stats.beta.ppf(0.95, harmful_auth + 1, total_auth - harmful_auth))


def evaluate_panel_policies(
    atoms: list[list[int]],
    prices: list[float],
    atom_seconds: list[list[float]],
    nominal_seconds: dict,
    eps: int,
    h: int = 2,
    rho_cap: float = 1.25,
    force_decline_zero_optional: bool = False,
) -> dict:
    """Run sequential cuts, balance, rounds, 512 random orders and parallel GP-p-Balance."""
    n = len(atoms) // 2
    mandatory_durs = list(nominal_seconds.values()) + [s[k] for s in atom_seconds for k in range(2)]
    opt_durs = [s[2] for s in atom_seconds]
    full_durs = mandatory_durs + opt_durs
    full_cpu = float(sum(full_durs))
    mand_cpu = float(sum(mandatory_durs))

    if force_decline_zero_optional:
        # Nominal pre-gate already identified catastrophic kinematic/tracking collapse
        lat_zero = {
            str(p): float(1.0 - list_schedule_makespan(mandatory_durs, p) / list_schedule_makespan(full_durs, p))
            for p in WORKERS
        }
        cpu_zero = float((full_cpu - mand_cpu) / full_cpu)
        return {
            "accept": False,
            "cuts": {"bought": [], "cpu_saving": cpu_zero, "latency": lat_zero},
            "balance": {"bought": [], "cpu_saving": cpu_zero, "latency": lat_zero},
            "random_mean_cpu_saving": cpu_zero,
            "gp_p_balance": {
                str(p): {"waves": [], "wave_count": 0, "cpu_saving": cpu_zero, "latency_saving": lat_zero[str(p)]}
                for p in WORKERS
            },
        }

    bounds = [(sum(row[:2]), sum(row[:2]) + 1000) for row in atoms]
    totals = [sum(row) for row in atoms]
    full_accept = bool(max_harm(totals[:n], totals[n:], eps) <= h)

    res_cuts = run_policy(bounds, lambda i: totals[i], eps=eps, h=h, prices=prices, rule="cuts")
    res_bal = run_policy(bounds, lambda i: totals[i], eps=eps, h=h, prices=prices, rule="balance")
    if res_cuts["accept"] != full_accept or res_bal["accept"] != full_accept:
        raise RuntimeError("Exactness violation in sequential policy")

    bought_cuts = [t["vertex"] for t in res_cuts["trace"]]
    bought_bal = [t["vertex"] for t in res_bal["trace"]]

    def seq_metrics(bought: list[int]) -> dict:
        opt_cpu = sum(opt_durs[v] for v in bought)
        cpu_sav = float((full_cpu - mand_cpu - opt_cpu) / full_cpu)
        lat = {
            str(p): float(
                1.0
                - (list_schedule_makespan(mandatory_durs, p) + opt_cpu)
                / list_schedule_makespan(full_durs, p)
            )
            for p in WORKERS
        }
        return {"bought": bought, "cpu_saving": cpu_sav, "latency": lat}

    rand_savings = []
    for j in range(PERMUTATIONS):
        order = list(range(2 * n))
        Random(BOOT_SEED + j).shuffle(order)
        r_res = run_policy(bounds, lambda i: totals[i], eps=eps, h=h, prices=prices, rule="order", order=order)
        if r_res["accept"] != full_accept:
            raise RuntimeError("Exactness violation in order policy")
        r_bought = [t["vertex"] for t in r_res["trace"]]
        rand_savings.append((full_cpu - mand_cpu - sum(opt_durs[v] for v in r_bought)) / full_cpu)

    prio = gp_witness_priority([row[:2] for row in atoms], eps=eps, atom_width=1000.0)
    gp_pb_out = {}
    for p in WORKERS:
        res_pb = run_p_balance(
            bounds,
            lambda i: totals[i],
            eps=eps,
            h=h,
            prices=prices,
            workers=p,
            rho_cap=rho_cap,
            priority=prio,
        )
        if res_pb["accept"] != full_accept:
            raise RuntimeError(f"Exactness violation in GP-p-Balance at p={p}")
        pb_bought = [v for w in res_pb["waves"] for v in w]
        pb_cpu = float((full_cpu - mand_cpu - sum(opt_durs[v] for v in pb_bought)) / full_cpu)
        pb_wc = panel_wall_clock(mandatory_durs, opt_durs, res_pb["waves"], workers=p)
        pb_lat = float(1.0 - pb_wc / list_schedule_makespan(full_durs, p))
        gp_pb_out[str(p)] = {
            "waves": res_pb["waves"],
            "wave_count": res_pb["wave_count"],
            "bought_count": len(pb_bought),
            "cpu_saving": pb_cpu,
            "latency_saving": pb_lat,
        }

    return {
        "accept": full_accept,
        "cuts": seq_metrics(bought_cuts),
        "balance": seq_metrics(bought_bal),
        "random_mean_cpu_saving": float(np.mean(rand_savings)),
        "gp_p_balance": gp_pb_out,
    }


def summarize_stratum(unit_rows: list[dict], mode_key: str) -> dict:
    cuts_cpu = [u[mode_key]["cuts"]["cpu_saving"] for u in unit_rows]
    pb4_cpu = [u[mode_key]["gp_p_balance"]["4"]["cpu_saving"] for u in unit_rows]
    rand_cpu = [u[mode_key]["random_mean_cpu_saving"] for u in unit_rows]

    latency_summary = {}
    for p in WORKERS:
        sp = str(p)
        l_cuts = [u[mode_key]["cuts"]["latency"][sp] for u in unit_rows]
        l_pb = [u[mode_key]["gp_p_balance"][sp]["latency_saving"] for u in unit_rows]
        diff = [a - b for a, b in zip(l_pb, l_cuts)]
        latency_summary[sp] = {
            "seq_cuts_mean": float(np.mean(l_cuts)),
            "gp_p_balance_mean": float(np.mean(l_pb)),
            "gp_p_balance_ci95": bca_ci95(l_pb),
            "gp_p_balance_lower95": bca_lower95_one_sided(l_pb),
            "paired_gain_over_cuts_mean": float(np.mean(diff)),
            "paired_gain_over_cuts_ci95": bca_ci95(diff),
        }

    # Geometric harm accounting on units with reference
    geom = {}
    for win_key in ("audit_window", "evaluation_window"):
        defined = [
            u for u in unit_rows
            if u["has_reference"] and u[win_key] is not None and u[win_key]["harmful"] is not None
        ]
        acc = [bool(u[mode_key]["accept"]) for u in defined]
        harm = [bool(u[win_key]["harmful"]) for u in defined]
        auth_harm = sum(a and h for a, h in zip(acc, harm))
        auth_safe = sum(a and not h for a, h in zip(acc, harm))
        decl_harm = sum((not a) and h for a, h in zip(acc, harm))
        decl_safe = sum((not a) and (not h) for a, h in zip(acc, harm))
        geom[win_key] = {
            "defined_units": len(defined),
            "total_harmful": sum(harm),
            "total_harmless": sum(not h for h in harm),
            "authorized": sum(acc),
            "authorized_harmful": auth_harm,
            "authorized_harmless": auth_safe,
            "declined_harmful": decl_harm,
            "declined_harmless": decl_safe,
            "false_pass_upper95_given_auth": clopper_pearson_upper95(auth_harm, sum(acc)),
            "joint_harm_upper95": clopper_pearson_upper95(auth_harm, len(defined)),
        }

    return {
        "units": len(unit_rows),
        "authorized_all": sum(bool(u[mode_key]["accept"]) for u in unit_rows),
        "cuts_cpu_mean": float(np.mean(cuts_cpu)),
        "cuts_cpu_lower95": bca_lower95_one_sided(cuts_cpu),
        "gp_p_balance_p4_cpu_mean": float(np.mean(pb4_cpu)),
        "gp_p_balance_p4_cpu_lower95": bca_lower95_one_sided(pb4_cpu),
        "random_cpu_mean": float(np.mean(rand_cpu)),
        "latency_by_workers": latency_summary,
        "geometry": geom,
    }


def run_studies_ab(repo_root: Path) -> dict:
    verify_frozen_sha256(repo_root)
    archive_path = repo_root / "data" / "slam_panels_summary.json.gz"
    with gzip.open(archive_path, "rt", encoding="utf-8") as fh:
        dataset = json.load(fh)

    evaluated_units = []
    for rec in dataset["units"]:
        sp = rec["sealed_panel"]
        # 1. Study A: exact original sealed PRISM-BO panel (Fontán-Civera-style stability proxy)
        sealed_eval = evaluate_panel_policies(
            atoms=sp["atoms"],
            prices=sp["prices"],
            atom_seconds=sp["atom_seconds"],
            nominal_seconds=sp["nominal_seconds"],
            eps=90,
            h=2,
            rho_cap=1.25,
            force_decline_zero_optional=False,
        )
        if sealed_eval["accept"] != sp["accept"]:
            raise RuntimeError(f"Sealed decision mismatch on {rec['unit_key']}")
        if abs(sealed_eval["cuts"]["cpu_saving"] - sp["saving"]) > 1e-9:
            raise RuntimeError(f"Sealed saving mismatch on {rec['unit_key']}")

        # 2. Study B: Quotient-Metric + Bifurcation-Aware GTF (QM-BA-GTF) + GP-p-Balance
        cand_kin = TrajectoryKinematics(**rec["nominal_kinematics"]["candidate"])
        inc_kin = TrajectoryKinematics(**rec["nominal_kinematics"]["incumbent"])
        cross_val = float("inf") if rec["cross_rmse"] is None else float(rec["cross_rmse"])
        gate = quotient_gate_parameters(cross_val, cand_kin, inc_kin, rec["eta"])

        bagtf_eval = evaluate_panel_policies(
            atoms=rec["ba_gtf_atoms"],
            prices=sp["prices"],
            atom_seconds=sp["atom_seconds"],
            nominal_seconds=sp["nominal_seconds"],
            eps=gate["eps_effective"],
            h=2,
            rho_cap=1.25,
            force_decline_zero_optional=gate["kinematic_collapse"],
        )

        evaluated_units.append({
            "phase": rec["phase"],
            "backend": rec["backend"],
            "unit_key": rec["unit_key"],
            "coincidence": rec["coincidence"],
            "has_reference": rec["has_reference"],
            "audit_window": rec["audit_window"],
            "evaluation_window": rec["evaluation_window"],
            "gate": gate,
            "study_a_sealed": sealed_eval,
            "study_b_qm_bagtf": bagtf_eval,
        })

    summaries = {}
    for phase in ("dev", "test"):
        summaries[phase] = {}
        for backend in ("orb", "open3d"):
            sub = [u for u in evaluated_units if u["phase"] == phase and u["backend"] == backend]
            summaries[phase][backend] = {
                "study_a_sealed_gtf_proxy": summarize_stratum(sub, "study_a_sealed"),
                "study_b_qm_bagtf": summarize_stratum(sub, "study_b_qm_bagtf"),
                "triangle_certified_count": sum(u["gate"]["triangle_certified"] for u in sub),
                "kinematic_collapse_count": sum(u["gate"]["kinematic_collapse"] for u in sub),
            }

    out = {
        "protocol_sha256_verified": True,
        "total_units": len(evaluated_units),
        "exactness_discrepancies": 0,
        "summaries": summaries,
        "units": evaluated_units,
    }
    out_file = repo_root / "results" / "study_ab_slam.json"
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(out, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    res = run_studies_ab(args.repo)
    for phase in ("dev", "test"):
        for backend in ("orb", "open3d"):
            s_a = res["summaries"][phase][backend]["study_a_sealed_gtf_proxy"]
            s_b = res["summaries"][phase][backend]["study_b_qm_bagtf"]
            print(f"\n[{phase.upper()} · {backend.upper()} ({s_a['units']} units)]")
            print(
                f"  Study A (Sealed Panels) Latency p=4: seq-cuts={100*s_a['latency_by_workers']['4']['seq_cuts_mean']:+.1f}% "
                f"vs GP-p-Balance={100*s_a['latency_by_workers']['4']['gp_p_balance_mean']:+.1f}% "
                f"(gain={100*s_a['latency_by_workers']['4']['paired_gain_over_cuts_mean']:+.1f} pp, "
                f"CI95={[round(100*x,1) for x in s_a['latency_by_workers']['4']['paired_gain_over_cuts_ci95']]})"
            )
            ga = s_a["geometry"]["audit_window"]
            gb = s_b["geometry"]["audit_window"]
            gea = s_a["geometry"]["evaluation_window"]
            geb = s_b["geometry"]["evaluation_window"]
            print(
                f"  Audit Harm  : Old GTF Auth&Harm={ga['authorized_harmful']}/{ga['total_harmful']} "
                f"(Auth&Safe={ga['authorized_harmless']}/{ga['total_harmless']}) "
                f"--> QM-BA-GTF Auth&Harm={gb['authorized_harmful']}/{gb['total_harmful']} "
                f"(Auth&Safe={gb['authorized_harmless']}/{gb['total_harmless']})"
            )
            print(
                f"  Eval  Harm  : Old GTF Auth&Harm={gea['authorized_harmful']}/{gea['total_harmful']} "
                f"(Auth&Safe={gea['authorized_harmless']}/{gea['total_harmless']}) "
                f"--> QM-BA-GTF Auth&Harm={geb['authorized_harmful']}/{geb['total_harmful']} "
                f"(Auth&Safe={geb['authorized_harmless']}/{geb['total_harmless']})"
            )
            print(
                f"  QM-BA-GTF Savings (GP-p-Balance): CPU={100*s_b['gp_p_balance_p4_cpu_mean']:.1f}%, "
                f"Lat(p=2)={100*s_b['latency_by_workers']['2']['gp_p_balance_mean']:+.1f}%, "
                f"Lat(p=4)={100*s_b['latency_by_workers']['4']['gp_p_balance_mean']:+.1f}%, "
                f"Lat(p=8)={100*s_b['latency_by_workers']['8']['gp_p_balance_mean']:+.1f}%"
            )


if __name__ == "__main__":
    main()
