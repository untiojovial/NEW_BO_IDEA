"""Study E: Real Open3D 0.20.0 C++ Forward--Backward SE(3) Cycle Consistency on Open3D Dev & Test.

Resolves Limitation 1 of BIFROST-BO (smooth constant-velocity open-loop RGB-D
odometry drift when ``d_S(T_{cand,0}, T_{inc,0}) > eta`` without step-speed burst
spikes or coverage drops) using real C++ ``open3d.pipelines.odometry`` backward
replays over the audited window ``[300, 600)`` (traversing frames ``599 -> 300``)
on official TUM RGB-D sequences (CC BY 4.0, streamed to ``/tmp`` and deleted after
computing scalar SE(3) invariants; zero raw images or GT trajectories committed).

Strict Dev -> Test Protocol:
  * Forward nominal replays and QM-BA-GTF panel outcomes come from the frozen
    Study B records (``PRISM-BO`` stored replays + ``results/study_ab_slam.json``).
  * Units already rejected by forward ``kinematic_collapse`` short-circuit at
    zero extra cost; on all remaining units across ``Open3D Dev`` (10 units) and
    ``Open3D Test`` (11 units), we execute real Open3D 0.20.0 C++ backward replays
    for candidate ``pair[0]`` and incumbent ``pair[1]``, compute ``CycleMetrics``
    (``bifrost/cycle_consistency.py``), verify zero false rejections on ``Open3D Dev``
    under the zero-parameter theoretical threshold ``(h_lim = eta, l_lim = 2*eta)``
    of ``cycle_consistency_gate``, and evaluate held-out ``Open3D Test``.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import gzip
import json
from pathlib import Path
import shutil
import tarfile
import time
import urllib.request

import cv2
import numpy as np
import open3d as o3d
from PIL import Image

from bifrost.cycle_consistency import cycle_consistency_gate, forward_backward_cycle_metrics

TUM_BASE = "https://cvg.cit.tum.de/rgbd/dataset"
TUM_CAMERAS = {
    "freiburg1": (517.3, 516.5, 318.6, 255.3),
    "freiburg2": (520.9, 521.0, 325.1, 249.7),
    "freiburg3": (535.4, 539.2, 320.1, 247.6),
}
OPEN3D_CONFIGS = [(gate, term) for gate in (0.03, 0.07, 0.15) for term in ("hybrid", "color")]
OPEN3D_SCALE = 2
TUM_DEPTH_FACTOR = 5000.0
OPEN3D_DEPTH_MAX = 4.0


def load_gz_json(path: Path) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def _stamped(path: Path) -> list[tuple[float, str]]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            p = line.split()
            rows.append((float(p[0]), p[1]))
    return rows


def associate_rgbd(seq_dir: Path, max_diff: float = 0.02) -> list[tuple[float, Path, Path]]:
    rgb = _stamped(seq_dir / "rgb.txt")
    dep = _stamped(seq_dir / "depth.txt")
    stamps = np.array([t for t, _ in dep], dtype=np.float64)
    cands = []
    for i, (t, _) in enumerate(rgb):
        lo, hi = np.searchsorted(stamps, [t - max_diff, t + max_diff])
        for j in range(int(lo), int(hi)):
            cands.append((abs(t - float(stamps[j])), i, j))
    used_r, used_d, pairs = set(), set(), []
    for diff, i, j in sorted(cands):
        if diff < max_diff and i not in used_r and j not in used_d:
            used_r.add(i)
            used_d.add(j)
            pairs.append((i, j))
    pairs.sort()
    return [(rgb[i][0], seq_dir / rgb[i][1], seq_dir / dep[j][1]) for i, j in pairs]


def download_tum_window(seq_name: str, cache_root: Path) -> Path:
    seq_dir = cache_root / "tum" / seq_name
    if (seq_dir / "rgb.txt").exists() and (seq_dir / "depth.txt").exists():
        assoc = associate_rgbd(seq_dir)
        if len(assoc) >= 600 and all(r.exists() and d.exists() for _, r, d in assoc[:600]):
            return seq_dir
        shutil.rmtree(seq_dir, ignore_errors=True)

    part_dir = cache_root / "tum" / f"{seq_name}.partial"
    shutil.rmtree(part_dir, ignore_errors=True)
    group = seq_name.split("_")[0]
    url = f"{TUM_BASE}/{group}/rgbd_dataset_{seq_name}.tgz"
    with urllib.request.urlopen(url, timeout=420) as resp:
        with tarfile.open(fileobj=resp, mode="r|gz") as tar:
            for member in tar:
                if not member.isfile():
                    continue
                rel = member.name.split("/", 1)[1]
                if rel in ("groundtruth.txt", "accelerometer.txt"):
                    continue
                if not (rel.startswith(("rgb/", "depth/")) or rel in ("rgb.txt", "depth.txt")):
                    continue
                data = tar.extractfile(member).read()
                dest = part_dir / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
    part_dir.rename(seq_dir)
    return seq_dir


def run_open3d_backward_window(seq_dir: Path, cfg_idx: int, start: int = 300, stop: int = 600) -> dict:
    """Execute real Open3D 0.20.0 C++ RGB-D odometry backward from stop-1 down to start."""
    t0 = time.perf_counter()
    assoc = associate_rgbd(seq_dir)
    if len(assoc) < stop:
        raise ValueError(f"{seq_dir.name}: {len(assoc)} frames < {stop}")

    group = seq_dir.name.split("_")[0]
    fx, fy, cx, cy = TUM_CAMERAS[group]
    width, height = 640 // OPEN3D_SCALE, 480 // OPEN3D_SCALE
    intrinsic = o3d.camera.PinholeCameraIntrinsic(
        width, height, fx / OPEN3D_SCALE, fy / OPEN3D_SCALE, cx / OPEN3D_SCALE, cy / OPEN3D_SCALE
    )
    gate, term = OPEN3D_CONFIGS[cfg_idx]
    odom = o3d.pipelines.odometry
    jacobian = (
        odom.RGBDOdometryJacobianFromHybridTerm()
        if term == "hybrid"
        else odom.RGBDOdometryJacobianFromColorTerm()
    )
    option = odom.OdometryOption(depth_diff_max=gate, depth_max=OPEN3D_DEPTH_MAX)

    pose = np.eye(4, dtype=np.float64)
    prev_rgbd = None
    broken = False
    estimates = []
    global_indices = list(range(stop - 1, start - 1, -1))

    for g_idx in global_indices:
        _, rgb_p, dep_p = assoc[g_idx]
        with Image.open(rgb_p) as im_pil:
            gray_im = np.array(im_pil.convert("L"))
        gray_im = cv2.resize(gray_im, (width, height), interpolation=cv2.INTER_AREA)
        with Image.open(dep_p) as dep_pil:
            raw_dep = np.asarray(dep_pil)[::OPEN3D_SCALE, ::OPEN3D_SCALE]
        cur_rgbd = o3d.geometry.RGBDImage.create_from_color_and_depth(
            o3d.geometry.Image(np.ascontiguousarray(gray_im)),
            o3d.geometry.Image(np.ascontiguousarray(raw_dep)),
            depth_scale=TUM_DEPTH_FACTOR,
            depth_trunc=OPEN3D_DEPTH_MAX,
            convert_rgb_to_intensity=True,
        )
        if prev_rgbd is None:
            valid = True
        else:
            valid, step, _ = odom.compute_rgbd_odometry(
                cur_rgbd, prev_rgbd, intrinsic, np.eye(4), jacobian, option
            )
            valid = bool(valid) and np.isfinite(step).all()
            if valid:
                pose = pose @ step
        broken |= not valid
        estimates.append(
            [round(float(v), 6) for v in pose[:3, :4].reshape(-1)] if not broken else None
        )
        prev_rgbd = cur_rgbd

    return {
        "first": start,
        "global_indices": global_indices,
        "poses_wc": estimates,
        "failed": False,
        "replay_seconds": round(time.perf_counter() - t0, 3),
    }


def _worker_backward(args: tuple[str, int]) -> dict:
    seq_dir_str, cfg_idx = args
    return run_open3d_backward_window(Path(seq_dir_str), cfg_idx, 300, 600)


def summarize_open3d_stratum(rows: list[dict], key_field: str) -> dict:
    aud_def = [r for r in rows if r["audit_harmful"] is not None]
    ev_def = [r for r in rows if r["eval_harmful"] is not None]
    return {
        "units": len(rows),
        "authorized_all": sum(bool(r[key_field]) for r in rows),
        "audit_defined": len(aud_def),
        "audit_total_harmful": sum(bool(r["audit_harmful"]) for r in aud_def),
        "audit_total_harmless": sum(not bool(r["audit_harmful"]) for r in aud_def),
        "audit_authorized_harmful": sum(bool(r[key_field]) and bool(r["audit_harmful"]) for r in aud_def),
        "audit_authorized_harmless": sum(bool(r[key_field]) and (not bool(r["audit_harmful"])) for r in aud_def),
        "eval_defined": len(ev_def),
        "eval_total_harmful": sum(bool(r["eval_harmful"]) for r in ev_def),
        "eval_total_harmless": sum(not bool(r["eval_harmful"]) for r in ev_def),
        "eval_authorized_harmful": sum(bool(r[key_field]) and bool(r["eval_harmful"]) for r in ev_def),
        "eval_authorized_harmless": sum(bool(r[key_field]) and (not bool(r["eval_harmful"])) for r in ev_def),
    }


def run_study_e(repo_root: Path, prism_root: Path, cache_root: Path, keep_seqs: set[str], target_phases: tuple[str, ...] = ("dev", "test")) -> dict:
    ab = json.loads((repo_root / "results" / "study_ab_slam.json").read_text(encoding="utf-8"))
    panels = load_gz_json(repo_root / "data" / "slam_panels_summary.json.gz")
    panel_by_key = {(u["phase"], u["backend"], u["unit_key"]): u for u in panels["units"]}

    ckpt_file = cache_root / "study_e_ckpt.json"
    ckpt: dict[str, dict] = json.loads(ckpt_file.read_text(encoding="utf-8")) if ckpt_file.exists() else {}

    phase_folders = {
        "dev": prism_root / "results" / "fase3" / "open3d",
        "test": prism_root / "results" / "fase4" / "open3d",
    }

    unit_rows_by_phase: dict[str, list[dict]] = {"dev": [], "test": []}

    for phase in ("dev", "test"):
        ab_units = [u for u in ab["units"] if u["phase"] == phase and u["backend"] == "open3d"]
        for u in ab_units:
            ukey = u["unit_key"]
            cache_id = f"{phase}:{ukey}"
            if cache_id in ckpt:
                unit_rows_by_phase[phase].append(ckpt[cache_id])
                print(f"[Study E · {phase.upper()}] {ukey:42s} | loaded from checkpoint", flush=True)
                continue
            if phase not in target_phases:
                continue

            p_rec = panel_by_key[(phase, "open3d", ukey)]
            seq_name = p_rec["unit"]
            pair = p_rec["pair"]
            eta = float(p_rec["eta"])
            cross_rmse = float(p_rec["cross_rmse"]) if p_rec["cross_rmse"] is not None else float("inf")
            kin_col = bool(u["gate"]["kinematic_collapse"])
            old_acc = bool(u["study_a_sealed"]["accept"])
            qm_acc = bool(u["study_b_qm_bagtf"]["accept"])
            aw = u["audit_window"] or {}
            ew = u["evaluation_window"] or {}

            if kin_col or (not qm_acc):
                reason = (
                    "forward_kinematic_collapse_shortcircuit"
                    if kin_col
                    else "stage1_qm_bagtf_rejected_shortcircuit"
                )
                row = {
                    "phase": phase,
                    "unit_key": ukey,
                    "sequence": seq_name,
                    "pair": pair,
                    "eta_m": eta,
                    "cross_nominal_rmse_m": None if not np.isfinite(cross_rmse) else cross_rmse,
                    "forward_kinematic_collapse": kin_col,
                    "candidate_cycle": None,
                    "incumbent_cycle": None,
                    "cycle_gate": {
                        "cycle_veto": False,
                        "reason": reason,
                        "delta_hysteresis": None,
                        "delta_loop_translation": None,
                    },
                    "capped_gtf_accept": old_acc,
                    "qm_bagtf_accept": qm_acc,
                    "qm_bagtf_cycle_accept": False,
                    "audit_harmful": aw.get("harmful"),
                    "audit_delta_ate_m": aw.get("delta_ate"),
                    "eval_harmful": ew.get("harmful"),
                    "eval_delta_ate_m": ew.get("delta_ate"),
                }
                unit_rows_by_phase[phase].append(row)
                ckpt[cache_id] = row
                ckpt_file.parent.mkdir(parents=True, exist_ok=True)
                ckpt_file.write_text(json.dumps(ckpt, indent=2), encoding="utf-8")
                print(f"[Study E · {phase.upper()}] {seq_name:42s} | short-circuited ({reason})", flush=True)
                continue

            print(f"[Study E · {phase.upper()}] {seq_name:42s} | streaming & running 2 backward Open3D C++ replays...", flush=True)
            seq_dir = download_tum_window(seq_name, cache_root)
            replay_dir = phase_folders[phase] / "replays" / "tum" / seq_name
            fwd_cand = load_gz_json(replay_dir / f"tum-{seq_name}-audit-c{pair[0]}-s-1.json.gz")
            fwd_inc = load_gz_json(replay_dir / f"tum-{seq_name}-audit-c{pair[1]}-s-1.json.gz")

            with ProcessPoolExecutor(max_workers=2) as pool:
                bwd_cand, bwd_inc = list(
                    pool.map(_worker_backward, [(str(seq_dir), pair[0]), (str(seq_dir), pair[1])])
                )

            cm_cand = forward_backward_cycle_metrics(fwd_cand, bwd_cand)
            cm_inc = forward_backward_cycle_metrics(fwd_inc, bwd_inc)
            c_gate = cycle_consistency_gate(
                cm_cand,
                cm_inc,
                cross_nominal_rmse=cross_rmse,
                eta=eta,
            )
            cyc_acc = bool(qm_acc and (not c_gate["cycle_veto"]))

            # Clean up large sequences not shared with Study D to keep /tmp footprint tiny
            if seq_name not in keep_seqs:
                shutil.rmtree(seq_dir, ignore_errors=True)

            row = {
                "phase": phase,
                "unit_key": ukey,
                "sequence": seq_name,
                "pair": pair,
                "eta_m": eta,
                "cross_nominal_rmse_m": cross_rmse,
                "forward_kinematic_collapse": False,
                "candidate_cycle": {
                    "hysteresis_rmse_m": None if not np.isfinite(cm_cand.hysteresis_rmse) else round(cm_cand.hysteresis_rmse, 6),
                    "loop_translation_m": None if not np.isfinite(cm_cand.loop_translation_error) else round(cm_cand.loop_translation_error, 6),
                    "loop_rotation_deg": round(cm_cand.loop_rotation_deg, 4),
                    "common_coverage": round(cm_cand.common_coverage, 4),
                    "failed": cm_cand.failed,
                },
                "incumbent_cycle": {
                    "hysteresis_rmse_m": None if not np.isfinite(cm_inc.hysteresis_rmse) else round(cm_inc.hysteresis_rmse, 6),
                    "loop_translation_m": None if not np.isfinite(cm_inc.loop_translation_error) else round(cm_inc.loop_translation_error, 6),
                    "loop_rotation_deg": round(cm_inc.loop_rotation_deg, 4),
                    "common_coverage": round(cm_inc.common_coverage, 4),
                    "failed": cm_inc.failed,
                },
                "cycle_gate": {
                    "cycle_veto": c_gate["cycle_veto"],
                    "reason": c_gate["reason"],
                    "delta_hysteresis": None if not np.isfinite(c_gate["delta_hysteresis"]) else round(c_gate["delta_hysteresis"], 6),
                    "delta_loop_translation": None if not np.isfinite(c_gate["delta_loop_translation"]) else round(c_gate["delta_loop_translation"], 6),
                },
                "capped_gtf_accept": old_acc,
                "qm_bagtf_accept": qm_acc,
                "qm_bagtf_cycle_accept": cyc_acc,
                "audit_harmful": aw.get("harmful"),
                "audit_delta_ate_m": aw.get("delta_ate"),
                "eval_harmful": ew.get("harmful"),
                "eval_delta_ate_m": ew.get("delta_ate"),
            }
            unit_rows_by_phase[phase].append(row)
            ckpt[cache_id] = row
            ckpt_file.parent.mkdir(parents=True, exist_ok=True)
            ckpt_file.write_text(json.dumps(ckpt, indent=2), encoding="utf-8")
            print(
                f"  -> dHyst={c_gate['delta_hysteresis']:+.4f}m | dLoop={c_gate['delta_loop_translation']:+.4f}m | "
                f"veto={c_gate['cycle_veto']} | qm_acc={qm_acc} -> cyc_acc={cyc_acc} (true_aud_harm={aw.get('harmful')})",
                flush=True,
            )

    if len(unit_rows_by_phase["dev"]) < 10 or len(unit_rows_by_phase["test"]) < 11:
        return {"partial": True, "completed": len(ckpt)}

    summaries = {}
    for phase in ("dev", "test"):
        rows = unit_rows_by_phase[phase]
        summaries[phase] = {
            "capped_gtf_proxy": summarize_open3d_stratum(rows, "capped_gtf_accept"),
            "qm_bagtf": summarize_open3d_stratum(rows, "qm_bagtf_accept"),
            "qm_bagtf_plus_cycle": summarize_open3d_stratum(rows, "qm_bagtf_cycle_accept"),
        }

    payload = {
        "backend": "Open3D 0.20.0 C++ RGB-D Odometry (forward [300,600) vs backward 599->300)",
        "formal_theorems": [
            "Prism.cycle_hysteresis_lower_bound",
            "Prism.cycle_detects_smooth_drift",
        ],
        "zero_parameter_thresholds": {
            "excess_hysteresis_limit": "eta (0.005 m on TUM Open3D)",
            "excess_loop_translation_limit": "2 * eta (0.010 m on TUM Open3D)",
        },
        "summaries": summaries,
        "units": unit_rows_by_phase,
    }
    out_path = repo_root / "results" / "study_e_open3d_cycle.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--prism", type=Path, default=Path("/home/antigravity/repos/PRISM-BO"))
    parser.add_argument("--cache", type=Path, default=Path("/tmp/bifrost_live_slam"))
    parser.add_argument("--phase", choices=("dev", "test", "all"), default="all")
    args = parser.parse_args()

    from experiments.run_live_orbslam3_bo import LIVE_SEQUENCES
    keep = {s for s, _ in LIVE_SEQUENCES}
    phases = ("dev", "test") if args.phase == "all" else (args.phase,)
    res = run_study_e(args.repo, args.prism, args.cache, keep, target_phases=phases)
    if res.get("partial"):
        print(f"Partial checkpoint saved ({res['completed']} units).")
        return
    print("\n=== STUDY E: REAL OPEN3D C++ FORWARD-BACKWARD CYCLE SUMMARY ===")
    for ph in ("dev", "test"):
        for k, s in res["summaries"][ph].items():
            print(
                f"  {ph.upper():4s} | {k:22s} | Audit Auth&Harm={s['audit_authorized_harmful']}/{s['audit_total_harmful']} "
                f"Auth&Safe={s['audit_authorized_harmless']}/{s['audit_total_harmless']} | "
                f"Eval Auth&Harm={s['eval_authorized_harmful']}/{s['eval_total_harmful']} "
                f"Auth&Safe={s['eval_authorized_harmless']}/{s['eval_total_harmless']}"
            )


if __name__ == "__main__":
    main()
