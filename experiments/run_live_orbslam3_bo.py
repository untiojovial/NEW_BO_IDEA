"""Study D: Live Closed-Loop C++ ORB-SLAM3 7D Multi-Fidelity Bayesian Optimization on Real TUM RGB-D Video.

Executes actual C++ ORB-SLAM3 (Campos, Elvira, Gómez-Rodríguez, Montiel & Tardós,
IEEE T-RO 2021, via ``pyorbslam3``) in isolated worker subprocesses on official
TUM RGB-D sequences (CC BY 4.0, cached solely in ``/tmp`` and never committed to git).

Protocol:
  * 7 real ORB-SLAM3 C++ hyperparameters in [0, 1]^7:
      (nFeatures, scaleFactor, nLevels, iniThFAST, minThFAST, Stereo.ThDepth, System.thFarPoints)
  * Ground-truth-free tuning window: frames [0, 240) (zero access to groundtruth.txt!)
      - Fidelity f=0 (cost 0.40): 96 frames [0, 96)
      - Fidelity f=1 (cost 0.65): 156 frames [0, 156)
      - Fidelity f=2 (cost 1.00): 240 frames [0, 240)
  * Unseen held-out evaluation window: frames [300, 600) (300 full frames) scored
    against official Optitrack/Vicon motion-capture groundtruth.txt via rigid SE(3)
    Kabsch ATE (``aligned_kabsch_rmse``) and tracking coverage ``q``.
  * Matched evaluation budget B = 4.5 full-fidelity GTF units per sequence comparing:
      1. ``default_orbslam3`` (official TUM RGB-D settings incumbent)
      2. ``fontan_civera_gtf_bo`` (Fontán & Civera, arXiv:2412.01116, nominal-centered GTF-ATE)
      3. ``mala_acq_bo`` (García-Barcos & Martínez-Cantín, Entropy 2025, MALA on BA-GTF)
      4. ``bifrost_bo`` (Ours: TaskArchive + ReplicatedNoiseGP + Discrete KG + QM-BA-GTF gate)
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
import time
import urllib.request

import numpy as np
from PIL import Image

from axisforge_bo.archive import TaskArchive, TaskRecord
from axisforge_bo.decisions import discrete_knowledge_gradient
from axisforge_bo.heteroscedastic import ReplicatedNoiseGP
from axisforge_bo.models import ExactGP, StationaryKernel
from axisforge_bo.optimizer import BayesianOptimizer
from axisforge_bo.sampling import design
from axisforge_bo.space import Box
from bifrost.multifidelity_slam_bo import mala_acquisition_step
from bifrost.quotient_gtf import (
    aligned_kabsch_rmse,
    ba_gtf_atom_loss,
    cross_trajectory_rmse,
    quotient_gate_parameters,
    trajectory_kinematics,
)
from experiments.run_slam_confirmation import bca_ci95

TUM_BASE = "https://cvg.cit.tum.de/rgbd/dataset"
VOCAB_URL = "https://raw.githubusercontent.com/UZ-SLAMLab/ORB_SLAM3/4452a3c4/Vocabulary/ORBvoc.txt.tar.gz"
VOCAB_SHA256 = "f8dd027f7a6cb88129821341194d7f2c75b77b3394257ddd0d2229863d1a3570"

TUM_CAMERAS = {
    "freiburg1": (517.3, 516.5, 318.6, 255.3, 0.2624, -0.9531, -0.0054, 0.0026, 1.1633),
    "freiburg2": (520.9, 521.0, 325.1, 249.7, 0.2312, -0.7849, -0.0033, -0.0001, 0.9172),
    "freiburg3": (535.4, 539.2, 320.1, 247.6, 0.0, 0.0, 0.0, 0.0, 0.0),
}
TUM_DEPTH_FACTOR = 5000.0
TUM_VIRTUAL_BASELINE = 0.0773
D0_TUM = 0.05
ETA_TUM_ORB = 0.010

# Six diverse real TUM RGB-D sequences across cameras & motion/texture regimes
LIVE_SEQUENCES = (
    ("freiburg1_xyz", (0.20, 0.85, 0.30, 0.15)),
    ("freiburg1_rpy", (0.85, 0.75, 0.25, 0.35)),
    ("freiburg1_desk", (0.55, 0.80, 0.45, 0.25)),
    ("freiburg3_structure_texture_near", (0.25, 0.90, 0.30, 0.10)),
    ("freiburg3_structure_texture_far", (0.30, 0.85, 0.85, 0.20)),
    ("freiburg3_nostructure_texture_near_withloop", (0.45, 0.80, 0.40, 0.65)),
)

FIDELITY_FRAMES = {0: 96, 1: 156, 2: 240}
FIDELITY_COSTS = {0: 0.40, 1: 0.65, 2: 1.00}
BUDGET_UNITS = 4.5

# Official ORB-SLAM3 TUM default mapped into [0, 1]^7:
# nFeatures=1000, scaleFactor=1.20, nLevels=8, iniThFAST=20, minThFAST=7, ThDepth=40.0, thFarPoints=20.0
DEFAULT_THETA = np.array([
    (1000 - 220) / 1580.0,
    (1.20 - 1.12) / 0.33,
    (8 - 4) / 6.0,
    (20 - 7) / 31.0,
    (7 - 3) / 17.0,
    (40.0 - 8.0) / 52.0,
    (20.0 - 3.0) / 21.0,
], dtype=np.float64)


def decode_orb_theta(theta: np.ndarray) -> dict:
    z = np.clip(np.asarray(theta, dtype=np.float64), 0.0, 1.0)
    n_features = int(round(220 + 1580 * z[0]))
    scale_factor = round(float(1.12 + 0.33 * z[1]), 3)
    n_levels = int(round(4 + 6 * z[2]))
    ini_fast = int(round(7 + 31 * z[3]))
    raw_min_fast = int(round(3 + 17 * z[4]))
    min_fast = max(3, min(ini_fast - 1, raw_min_fast))
    th_depth = round(float(8.0 + 52.0 * z[5]), 2)
    th_far = round(float(3.0 + 21.0 * z[6]), 2)
    return {
        "nFeatures": n_features,
        "scaleFactor": scale_factor,
        "nLevels": n_levels,
        "iniThFAST": ini_fast,
        "minThFAST": min_fast,
        "ThDepth": th_depth,
        "thFarPoints": th_far,
    }


def ensure_vocabulary(vocab_path: Path) -> Path:
    if vocab_path.is_file() and hashlib.sha256(vocab_path.read_bytes()).hexdigest() == VOCAB_SHA256:
        return vocab_path
    import io

    with urllib.request.urlopen(VOCAB_URL, timeout=120) as resp:
        buf = io.BytesIO(resp.read())
    with tarfile.open(fileobj=buf, mode="r:gz") as tar:
        member = next(m for m in tar.getmembers() if Path(m.name).name == "ORBvoc.txt" and m.isfile())
        raw = tar.extractfile(member).read()
    if hashlib.sha256(raw).hexdigest() != VOCAB_SHA256:
        raise ValueError("Vocabulary SHA-256 mismatch")
    vocab_path.parent.mkdir(parents=True, exist_ok=True)
    vocab_path.write_bytes(raw)
    return vocab_path


def ensure_tum_sequence(seq_name: str, cache_root: Path) -> tuple[Path, Path]:
    import shutil

    seq_dir = cache_root / "tum" / seq_name
    gt_path = cache_root / "refs" / "tum" / f"{seq_name}.txt"
    group = seq_name.split("_")[0]
    need_dl = True
    if (seq_dir / "rgb.txt").exists() and (seq_dir / "depth.txt").exists():
        assoc = associate_rgbd(seq_dir)
        check_n = min(600, len(assoc))
        if len(assoc) >= 540 and all(r.exists() and d.exists() for _, r, d in assoc[:check_n]):
            need_dl = False
        else:
            shutil.rmtree(seq_dir, ignore_errors=True)
    if need_dl:
        part_dir = cache_root / "tum" / f"{seq_name}.partial"
        shutil.rmtree(part_dir, ignore_errors=True)
        url = f"{TUM_BASE}/{group}/rgbd_dataset_{seq_name}.tgz"
        with urllib.request.urlopen(url, timeout=360) as resp:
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
    if not gt_path.exists():
        gt_url = f"{TUM_BASE}/{group}/rgbd_dataset_{seq_name}-groundtruth.txt"
        gt_data = urllib.request.urlopen(gt_url, timeout=120).read()
        gt_path.parent.mkdir(parents=True, exist_ok=True)
        gt_path.write_bytes(gt_data)
    return seq_dir, gt_path


def _stamped(path: Path) -> list[tuple[float, str]]:
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            parts = line.split()
            out.append((float(parts[0]), parts[1]))
    return out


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


def build_tum_yaml(seq_name: str, cfg: dict, shape: tuple[int, int]) -> str:
    group = seq_name.split("_")[0]
    fx, fy, cx, cy, k1, k2, p1, p2, k3 = TUM_CAMERAS[group]
    h, w = shape
    lines = [
        "%YAML:1.0",
        'File.version: "1.0"',
        'Camera.type: "PinHole"',
        f"Camera1.fx: {float(fx)}",
        f"Camera1.fy: {float(fy)}",
        f"Camera1.cx: {float(cx)}",
        f"Camera1.cy: {float(cy)}",
        f"Camera1.k1: {float(k1)}",
        f"Camera1.k2: {float(k2)}",
        f"Camera1.p1: {float(p1)}",
        f"Camera1.p2: {float(p2)}",
        f"Camera1.k3: {float(k3)}",
        f"Camera.width: {int(w)}",
        f"Camera.height: {int(h)}",
        "Camera.fps: 30",
        "Camera.RGB: 1",
        f"Stereo.ThDepth: {float(cfg['ThDepth'])}",
        f"Stereo.b: {TUM_VIRTUAL_BASELINE}",
        f"RGBD.DepthMapFactor: {TUM_DEPTH_FACTOR}",
        f"System.thFarPoints: {float(cfg['thFarPoints'])}",
        f"ORBextractor.nFeatures: {int(cfg['nFeatures'])}",
        f"ORBextractor.scaleFactor: {float(cfg['scaleFactor'])}",
        f"ORBextractor.nLevels: {int(cfg['nLevels'])}",
        f"ORBextractor.iniThFAST: {int(cfg['iniThFAST'])}",
        f"ORBextractor.minThFAST: {int(cfg['minThFAST'])}",
        "Viewer.KeyFrameSize: 0.05",
        "Viewer.KeyFrameLineWidth: 1.0",
        "Viewer.GraphLineWidth: 0.9",
        "Viewer.PointSize: 2.0",
        "Viewer.CameraSize: 0.08",
        "Viewer.CameraLineWidth: 3.0",
        "Viewer.ViewpointX: 0.0",
        "Viewer.ViewpointY: -0.7",
        "Viewer.ViewpointZ: -1.8",
        "Viewer.ViewpointF: 500.0",
    ]
    return "\n".join(lines) + "\n"


def photometric_perturbation(seed: int):
    if seed < 0:
        return None
    rng = np.random.default_rng(seed)
    g = rng.uniform(0.72, 1.45)
    gain = rng.uniform(0.72, 1.05)
    sigma = rng.uniform(2.0, 9.0)
    lut = (255.0 * gain * (np.arange(256) / 255.0) ** g).astype(np.float32)
    return lambda im: np.uint8(np.clip(lut[im] + rng.normal(0.0, sigma, im.shape), 0.0, 255.0))


def worker_entry(args: argparse.Namespace) -> None:
    """Isolated subprocess executing one or a (nominal + reset + perturbed) C++ ORB-SLAM3 replay."""
    import pyorbslam3 as orb

    t0 = time.perf_counter()
    seq_dir = Path(args.seq_dir)
    cfg = json.loads(args.cfg_json)
    assoc = associate_rgbd(seq_dir)
    if len(assoc) < args.stop:
        raise ValueError(f"{seq_dir.name} has only {len(assoc)} frames, need {args.stop}")

    frames_gray = []
    frames_dep = []
    stamps = []
    for idx in range(args.start, args.stop):
        stamp, rgb_p, dep_p = assoc[idx]
        with Image.open(rgb_p) as im_pil:
            frames_gray.append(np.array(im_pil.convert("L")))
        with Image.open(dep_p) as dep_pil:
            frames_dep.append(np.array(dep_pil).astype(np.float32))
        stamps.append(float(stamp))

    shape = frames_gray[0].shape
    if getattr(args, "seeds_json", None):
        seeds_to_run = [int(s) for s in json.loads(args.seeds_json)]
        is_batch = True
        is_pair = False
    else:
        is_batch = False
        is_pair = args.seed <= -1000
        seeds_to_run = [-1, -1000 - args.seed] if is_pair else [args.seed]
    run_outputs = []

    with TemporaryDirectory() as tmp:
        yaml_path = Path(tmp) / "settings.yaml"
        yaml_path.write_text(build_tum_yaml(seq_dir.name, cfg, shape), encoding="utf-8")
        slam = orb.Slam(str(args.vocab), str(yaml_path), orb.Sensor.RGBD, use_viewer=False)
        try:
            for s_idx, cur_seed in enumerate(seeds_to_run):
                if s_idx > 0:
                    slam.reset()
                disturb = photometric_perturbation(cur_seed)
                estimates = []
                started = broken = False
                for gray_raw, dep_im, stamp in zip(frames_gray, frames_dep, stamps):
                    gray_im = disturb(gray_raw) if disturb is not None else gray_raw
                    res = slam.track_rgbd(gray_im, dep_im, stamp)
                    valid = bool(res.pose_valid) and int(res.state) == int(orb.TrackingState.OK)
                    if started and not valid:
                        broken = True
                    started |= valid
                    pose = np.asarray(res.pose_wc, dtype=np.float64)[:3, :4] if valid else None
                    if valid and not np.isfinite(pose).all():
                        broken = True
                    estimates.append(
                        [round(float(v), 6) for v in pose.reshape(-1)] if (valid and not broken) else None
                    )
                run_outputs.append({
                    "seq": seq_dir.name,
                    "first": args.start,
                    "stamps": stamps,
                    "poses_wc": estimates,
                    "failed": False,
                    "replay_seconds": round(time.perf_counter() - t0, 3),
                })
        finally:
            slam.shutdown()

    if is_batch:
        payload = {"batch": True, "runs": run_outputs}
    elif is_pair:
        payload = {"pair": True, "nominal": run_outputs[0], "perturbed": run_outputs[1]}
    else:
        payload = run_outputs[0]
    Path(args.out).write_text(json.dumps(payload), encoding="utf-8")


def run_orb_subprocess(
    seq_dir: Path,
    vocab: Path,
    theta: np.ndarray,
    start: int,
    stop: int,
    seed: int,
    seeds_batch: list[int] | None = None,
) -> dict:
    cfg = decode_orb_theta(theta)
    with TemporaryDirectory() as tmp:
        out_json = Path(tmp) / "replay.json"
        cmd = [
            sys.executable,
            "-m",
            "experiments.run_live_orbslam3_bo",
            "--worker",
            "--seq-dir",
            str(seq_dir),
            "--vocab",
            str(vocab),
            "--cfg-json",
            json.dumps(cfg),
            "--start",
            str(start),
            "--stop",
            str(stop),
            "--seed",
            str(seed),
            "--out",
            str(out_json),
        ]
        if seeds_batch is not None:
            cmd.extend(["--seeds-json", json.dumps([int(s) for s in seeds_batch])])
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=210)
            if proc.returncode == 0 and out_json.exists():
                return json.loads(out_json.read_text(encoding="utf-8"))
        except subprocess.TimeoutExpired:
            pass
    fail_rec = {
        "seq": seq_dir.name,
        "first": start,
        "stamps": [],
        "poses_wc": [None] * (stop - start),
        "failed": True,
        "replay_seconds": 0.0,
    }
    if seeds_batch is not None:
        return {"batch": True, "runs": [fail_rec for _ in seeds_batch]}
    return {"pair": True, "nominal": fail_rec, "perturbed": fail_rec} if seed <= -1000 else fail_rec


def _score_gtf_pair(rec_nom: dict, rec_pert: dict) -> dict:
    rmse_sens, q_com = cross_trajectory_rmse(rec_nom, rec_pert)
    if rec_nom.get("failed") or rec_pert.get("failed") or not np.isfinite(rmse_sens) or q_com < 0.05:
        fc_loss = 1.0
    else:
        fc_loss = float(min(1.0, rmse_sens / D0_TUM))
    ba_loss = float(ba_gtf_atom_loss(rec_nom, rec_pert, D0_TUM)) / 1000.0
    return {
        "nominal": rec_nom,
        "perturbed": rec_pert,
        "fc_gtf_loss": fc_loss,
        "ba_gtf_loss": ba_loss,
        "rmse_sens": None if not np.isfinite(rmse_sens) else float(rmse_sens),
        "q_common": float(q_com),
    }


def run_gtf_pair(
    seq_dir: Path,
    vocab: Path,
    theta: np.ndarray,
    fidelity: int,
    pert_seed: int,
    cached_nominal: dict | None = None,
) -> dict:
    """Run (nominal, perturbed) ORB-SLAM3 C++ replays reusing a single ORBvoc load via slam.reset()."""
    stop = FIDELITY_FRAMES[fidelity]
    if cached_nominal is not None:
        rec_nom = cached_nominal
        rec_pert = run_orb_subprocess(seq_dir, vocab, theta, 0, stop, pert_seed)
    else:
        pair_out = run_orb_subprocess(seq_dir, vocab, theta, 0, stop, -1000 - pert_seed)
        rec_nom = pair_out["nominal"]
        rec_pert = pair_out["perturbed"]
    return _score_gtf_pair(rec_nom, rec_pert)


def run_gtf_replicates(
    seq_dir: Path,
    vocab: Path,
    theta: np.ndarray,
    fidelity: int,
    pert_seeds: list[int],
) -> list[dict]:
    """Run 1 nominal + K perturbed ORB-SLAM3 C++ replays in a single ORBvoc load."""
    stop = FIDELITY_FRAMES[fidelity]
    batch_out = run_orb_subprocess(seq_dir, vocab, theta, 0, stop, -1, seeds_batch=[-1, *pert_seeds])
    runs = batch_out["runs"]
    rec_nom = runs[0]
    return [_score_gtf_pair(rec_nom, rec_p) for rec_p in runs[1:]]


def evaluate_heldout_ate(rec: dict, gt_path: Path) -> tuple[float | None, float]:
    """Evaluate rigid Kabsch SE(3) ATE (m) against official motion-capture groundtruth.txt."""
    poses_wc = rec.get("poses_wc") or []
    total = max(len(poses_wc), 1)
    valid_count = sum(p is not None for p in poses_wc)
    cov = valid_count / float(total)
    if rec.get("failed") or valid_count < 6:
        return None, cov

    gt_rows = []
    for line in gt_path.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            parts = line.split()
            gt_rows.append((float(parts[0]), float(parts[1]), float(parts[2]), float(parts[3])))
    gt_stamps = np.array([r[0] for r in gt_rows], dtype=np.float64)
    gt_xyz = np.array([[r[1], r[2], r[3]] for r in gt_rows], dtype=np.float64)

    est_pts, ref_pts = [], []
    for p, ts in zip(poses_wc, rec.get("stamps", [])):
        if p is not None:
            j = int(np.argmin(np.abs(gt_stamps - ts)))
            if abs(float(gt_stamps[j]) - float(ts)) <= 0.02:
                est_pts.append(np.asarray(p, dtype=np.float64).reshape(3, 4)[:, 3])
                ref_pts.append(gt_xyz[j])
    if len(est_pts) < 6:
        return None, cov
    ate = aligned_kabsch_rmse(np.asarray(est_pts), np.asarray(ref_pts))
    return (None if not np.isfinite(ate) else float(ate)), cov


def run_sequence_benchmark(
    seq_idx: int,
    seq_name: str,
    context_vec: tuple[float, ...],
    cache_root: Path,
    vocab: Path,
    archive: TaskArchive,
) -> dict:
    print(f"\n[Study D · Seq {seq_idx + 1}/{len(LIVE_SEQUENCES)}] Preparing {seq_name}...", flush=True)
    seq_dir, gt_path = ensure_tum_sequence(seq_name, cache_root)
    space = Box([(0.0, 1.0)] * 7)
    base_seed = 8100 + 100 * seq_idx

    n_assoc = len(associate_rgbd(seq_dir))
    eval_stop = min(600, n_assoc)
    eval_start = eval_stop - 300
    assert eval_start >= 240, f"{seq_name} has {n_assoc} frames, overlaps tuning [0, 240)"

    import threading

    method_ckpt_file = cache_root / f"study_d_partial_{seq_name}.json"
    m_ckpt: dict = (
        json.loads(method_ckpt_file.read_text(encoding="utf-8"))
        if method_ckpt_file.exists()
        else {}
    )
    ckpt_lock = threading.Lock()

    def _save_m_ckpt() -> None:
        with ckpt_lock:
            method_ckpt_file.parent.mkdir(parents=True, exist_ok=True)
            method_ckpt_file.write_text(json.dumps(m_ckpt), encoding="utf-8")

    # 0. Evaluate Default ORB-SLAM3 TUM incumbent on search [0, 240) and held-out [eval_start, eval_stop)
    if "default_bundle" in m_ckpt:
        inc_search = m_ckpt["default_bundle"]["inc_search"]
        inc_eval_rec = m_ckpt["default_bundle"]["inc_eval_rec"]
        default_entry = m_ckpt["default_bundle"]["method"]
        inc_ate = float(default_entry["heldout_ate_m"])
        inc_cov = float(default_entry["heldout_coverage"])
    else:
        with ThreadPoolExecutor(max_workers=2) as ex:
            fut_s = ex.submit(run_gtf_pair, seq_dir, vocab, DEFAULT_THETA, 2, base_seed)
            fut_e = ex.submit(run_orb_subprocess, seq_dir, vocab, DEFAULT_THETA, eval_start, eval_stop, -1)
            inc_search = fut_s.result()
            inc_eval_rec = fut_e.result()
        inc_ate, inc_cov = evaluate_heldout_ate(inc_eval_rec, gt_path)
        assert inc_ate is not None and inc_cov >= 0.50, f"Default ORB-SLAM3 failed on {seq_name}"
        default_entry = {
            "theta": DEFAULT_THETA.tolist(),
            "decoded_config": decode_orb_theta(DEFAULT_THETA),
            "raw_tracked_ate_m": inc_ate,
            "heldout_ate_m": inc_ate,
            "heldout_coverage": inc_cov,
            "delta_ate_m": 0.0,
            "harmful": False,
            "budget_spent": 0.0,
        }
        m_ckpt["default_bundle"] = {
            "inc_search": inc_search,
            "inc_eval_rec": inc_eval_rec,
            "method": default_entry,
        }
        _save_m_ckpt()

    print(
        f"  Default ORB-SLAM3 | Held-out [{eval_start},{eval_stop}) ATE = {100*inc_ate:.2f} cm (cov={100*inc_cov:.1f}%)",
        flush=True,
    )
    out_methods: dict[str, dict] = {"default_orbslam3": default_entry}

    # 1. Fontán & Civera GTF-BO (arXiv:2412.01116) & 2. MALA-Acq-BO (Entropy 2025)
    def _eval_fc() -> dict:
        if "fontan_civera_gtf_bo" in m_ckpt:
            return m_ckpt["fontan_civera_gtf_bo"]
        opt_fc = BayesianOptimizer(
            space,
            ExactGP(StationaryKernel(length_scale=0.38, kind="matern52"), noise_variance=1e-3),
            acquisition="log_ei",
            seed=base_seed + 1,
            max_evaluations=4,
            n_initial=2,
            pool_size=256,
        )
        fc_spent = 0.0
        step_k = 0
        while fc_spent + 1.0 <= BUDGET_UNITS + 1e-9:
            cand = opt_fc.ask()
            pair_res = run_gtf_pair(seq_dir, vocab, np.asarray(cand.x), fidelity=2, pert_seed=base_seed + 10 + step_k)
            opt_fc.tell(cand, pair_res["fc_gtf_loss"])
            fc_spent += 1.0
            step_k += 1
        fc_theta = np.asarray(opt_fc.best()["x"], dtype=np.float64)
        fc_eval_rec = run_orb_subprocess(seq_dir, vocab, fc_theta, eval_start, eval_stop, -1)
        fc_ate, fc_cov = evaluate_heldout_ate(fc_eval_rec, gt_path)
        fc_failed = (fc_ate is None) or (fc_cov < 0.50)
        fc_eff_ate = 1.0 if fc_failed else fc_ate
        fc_harm = fc_failed or ((fc_ate - inc_ate) > ETA_TUM_ORB) or ((fc_cov - inc_cov) < -0.05)
        res_fc = {
            "theta": fc_theta.tolist(),
            "decoded_config": decode_orb_theta(fc_theta),
            "raw_tracked_ate_m": fc_ate,
            "heldout_ate_m": fc_eff_ate,
            "heldout_tracking_failed": bool(fc_failed),
            "heldout_coverage": fc_cov,
            "delta_ate_m": float(fc_eff_ate - inc_ate),
            "harmful": bool(fc_harm),
            "budget_spent": fc_spent,
        }
        m_ckpt["fontan_civera_gtf_bo"] = res_fc
        _save_m_ckpt()
        return res_fc

    def _eval_mala() -> dict:
        if "mala_acq_bo" in m_ckpt:
            return m_ckpt["mala_acq_bo"]
        rng_mala = np.random.default_rng(base_seed + 2)
        X_m, y_m = [], []
        mala_spent = 0.0
        for s_idx, pt in enumerate(design(space, 2, method="sobol", seed=base_seed + 2)):
            pair_res = run_gtf_pair(seq_dir, vocab, pt, fidelity=2, pert_seed=base_seed + 30 + s_idx)
            X_m.append(pt)
            y_m.append(pair_res["ba_gtf_loss"])
            mala_spent += 1.0
        gp_m = ExactGP(StationaryKernel(length_scale=0.38, kind="matern52"), noise_variance=1e-3)
        m_step = 0
        while mala_spent + 1.0 <= BUDGET_UNITS + 1e-9:
            Xa, ya = np.asarray(X_m), np.asarray(y_m)
            ym, ys = float(ya.mean()), max(float(ya.std()), 1e-3)
            gp_m.fit(Xa, (ya - ym) / ys)
            inc_n = float(((ya - ym) / ys).min())
            nxt = mala_acquisition_step(gp_m, space, inc_n, rng_mala)
            pair_res = run_gtf_pair(seq_dir, vocab, nxt, fidelity=2, pert_seed=base_seed + 40 + m_step)
            X_m.append(nxt)
            y_m.append(pair_res["ba_gtf_loss"])
            mala_spent += 1.0
            m_step += 1
        mala_theta = np.asarray(X_m[int(np.argmin(y_m))], dtype=np.float64)
        mala_eval_rec = run_orb_subprocess(seq_dir, vocab, mala_theta, eval_start, eval_stop, -1)
        mala_ate, mala_cov = evaluate_heldout_ate(mala_eval_rec, gt_path)
        mala_failed = (mala_ate is None) or (mala_cov < 0.50)
        mala_eff_ate = 1.0 if mala_failed else mala_ate
        mala_harm = mala_failed or ((mala_ate - inc_ate) > ETA_TUM_ORB) or ((mala_cov - inc_cov) < -0.05)
        res_mala = {
            "theta": mala_theta.tolist(),
            "decoded_config": decode_orb_theta(mala_theta),
            "raw_tracked_ate_m": mala_ate,
            "heldout_ate_m": mala_eff_ate,
            "heldout_tracking_failed": bool(mala_failed),
            "heldout_coverage": mala_cov,
            "delta_ate_m": float(mala_eff_ate - inc_ate),
            "harmful": bool(mala_harm),
            "budget_spent": mala_spent,
        }
        m_ckpt["mala_acq_bo"] = res_mala
        _save_m_ckpt()
        return res_mala

    with ThreadPoolExecutor(max_workers=2) as ex:
        fut_fc = ex.submit(_eval_fc)
        fut_ml = ex.submit(_eval_mala)
        out_methods["fontan_civera_gtf_bo"] = fut_fc.result()
        out_methods["mala_acq_bo"] = fut_ml.result()

    fc_r = out_methods["fontan_civera_gtf_bo"]
    print(
        f"  Fontan-Civera GTF-BO | Held-out ATE = {100*fc_r['heldout_ate_m']:.2f} cm "
        f"(cov={100*fc_r['heldout_coverage']:.1f}%, harm={fc_r['harmful']})",
        flush=True,
    )
    ml_r = out_methods["mala_acq_bo"]
    print(
        f"  MALA-Acq-BO          | Held-out ATE = {100*ml_r['heldout_ate_m']:.2f} cm "
        f"(cov={100*ml_r['heldout_coverage']:.1f}%, harm={ml_r['harmful']})",
        flush=True,
    )

    # 3. BIFROST-BO (Ours): Causal TaskArchive + ReplicatedNoiseGP + Multi-Fidelity KG + QM-BA-GTF Gate
    rng_bf = np.random.default_rng(base_seed + 3)
    search_cap = BUDGET_UNITS - 1.0  # Reserve 1.0 unit for full-fidelity QM-BA-GTF gate vs incumbent
    bf_spent = 0.0
    X_mf, y_mf = [], []
    rep_X, rep_y = [], []

    prior_pts: list[np.ndarray] = []
    sel = archive.select(
        np.asarray(context_vec, dtype=np.float64),
        decision_at=f"2026-12-08T16:{seq_idx:02d}:00Z",
        allowed_groups={"tum_live"},
        max_distance=1.2,
        limit=2,
    )
    for t_rec in sel.tasks:
        if t_rec.observations:
            best_h = min(t_rec.observations, key=lambda o: o["loss"])
            prior_pts.append(np.asarray(best_h["x"], dtype=np.float64))

    init_candidates = [DEFAULT_THETA.copy()] + prior_pts[:1] + list(
        design(space, 4, method="sobol", seed=base_seed + 3)[:3]
    )
    b_step = 0
    init_jobs: list[tuple[np.ndarray, bool, list[int]]] = []
    for idx_c, pt in enumerate(init_candidates):
        if bf_spent + 2 * FIDELITY_COSTS[0] <= search_cap + 1e-9 and idx_c < 2:
            seeds = [base_seed + 60 + b_step, base_seed + 60 + b_step + 1]
            b_step += 2
            bf_spent += 2 * FIDELITY_COSTS[0]
            init_jobs.append((pt, True, seeds))
        elif bf_spent + FIDELITY_COSTS[0] <= search_cap + 1e-9:
            seeds = [base_seed + 60 + b_step]
            b_step += 1
            bf_spent += FIDELITY_COSTS[0]
            init_jobs.append((pt, False, seeds))

    def _run_init_job(job: tuple[np.ndarray, bool, list[int]]) -> list[dict]:
        pt_j, is_rep, seeds_j = job
        if is_rep:
            return run_gtf_replicates(seq_dir, vocab, pt_j, fidelity=0, pert_seeds=seeds_j)
        return [run_gtf_pair(seq_dir, vocab, pt_j, fidelity=0, pert_seed=seeds_j[0])]

    with ThreadPoolExecutor(max_workers=2) as ex:
        init_outputs = list(ex.map(_run_init_job, init_jobs))

    for (pt_j, is_rep, _), prs in zip(init_jobs, init_outputs):
        for pr in prs:
            X_mf.append(np.append(pt_j, 0.0))
            y_mf.append(pr["ba_gtf_loss"])
            if is_rep:
                rep_X.append(pt_j)
                rep_y.append(pr["ba_gtf_loss"])

    mf_gp = ExactGP(
        StationaryKernel(length_scale=np.array([0.40] * 7 + [0.55]), kind="matern52"),
        noise_variance=1e-3,
    )
    while bf_spent + FIDELITY_COSTS[0] <= search_cap + 1e-9:
        Xa, ya = np.asarray(X_mf), np.asarray(y_mf)
        ym, ys = float(ya.mean()), max(float(ya.std()), 1e-3)
        mf_gp.fit(Xa, (ya - ym) / ys)

        pool_pts = np.vstack([
            rng_bf.uniform(0.12, 0.92, size=(64, 7)),
            np.clip(DEFAULT_THETA + rng_bf.normal(0.0, 0.16, size=(32, 7)), 0.0, 1.0),
        ])
        if prior_pts:
            pool_pts = np.vstack([
                pool_pts,
                np.clip(prior_pts[0] + rng_bf.normal(0.0, 0.12, size=(24, 7)), 0.0, 1.0),
            ])

        if len(rep_X) >= 4:
            het_gp = ReplicatedNoiseGP(
                StationaryKernel(length_scale=0.42, kind="matern52"),
                StationaryKernel(length_scale=0.42, kind="matern32"),
                noise_floor=1e-5,
            ).fit(np.asarray(rep_X), np.asarray(rep_y))
            _, _, obs_v = het_gp.predict(pool_pts)
            keep = obs_v <= np.quantile(obs_v, 0.80)
            if np.any(keep):
                pool_pts = pool_pts[keep]

        avail_f = [f for f in (0, 1, 2) if bf_spent + FIDELITY_COSTS[f] <= search_cap + 1e-9]
        if not avail_f:
            break
        t_pts = np.column_stack([pool_pts, np.ones(len(pool_pts))])
        o_pts = np.vstack([np.column_stack([pool_pts, np.full(len(pool_pts), f / 2.0)]) for f in avail_f])
        o_costs = np.concatenate([np.full(len(pool_pts), FIDELITY_COSTS[f]) for f in avail_f])
        j_mean, j_cov = mf_gp.predict_joint(np.vstack([t_pts, o_pts]))
        nt = len(t_pts)
        kg = discrete_knowledge_gradient(
            j_mean[:nt],
            j_cov[:nt, nt:],
            np.maximum(np.diag(j_cov[nt:, nt:]) + 1e-3, 1e-8),
            o_costs,
            quadrature_order=16,
        )
        b_idx = int(np.argmax(kg))
        c_fid = avail_f[b_idx // len(pool_pts)]
        c_pt = pool_pts[b_idx % len(pool_pts)]

        pr = run_gtf_pair(seq_dir, vocab, c_pt, fidelity=c_fid, pert_seed=base_seed + 60 + b_step)
        b_step += 1
        X_mf.append(np.append(c_pt, c_fid / 2.0))
        y_mf.append(pr["ba_gtf_loss"])
        bf_spent += FIDELITY_COSTS[c_fid]

    # Select best LCB challenger among visited configurations
    visited = np.array([x[:7] for x in X_mf], dtype=np.float64)
    Xa, ya = np.asarray(X_mf), np.asarray(y_mf)
    ym, ys = float(ya.mean()), max(float(ya.std()), 1e-3)
    mf_gp.fit(Xa, (ya - ym) / ys)
    mu_f, var_f = mf_gp.predict(np.column_stack([visited, np.ones(len(visited))]))
    challenger = visited[int(np.argmin(mu_f + 0.25 * np.sqrt(np.maximum(var_f, 0.0))))]

    # Full-fidelity QM-BA-GTF deployment safety gate on [0, 240) against default ORB-SLAM3
    if np.allclose(challenger, DEFAULT_THETA, atol=1e-9):
        chal_full = inc_search
    else:
        chal_full = run_gtf_pair(seq_dir, vocab, challenger, fidelity=2, pert_seed=base_seed)
    bf_spent += 1.0
    cross_rmse, _ = cross_trajectory_rmse(chal_full["nominal"], inc_search["nominal"])
    kin_c = trajectory_kinematics(chal_full["nominal"])
    kin_i = trajectory_kinematics(inc_search["nominal"])
    q_gate = quotient_gate_parameters(cross_rmse, kin_c, kin_i, eta=ETA_TUM_ORB)

    if q_gate["kinematic_collapse"]:
        gate_accept = False
    elif q_gate["triangle_certified"]:
        gate_accept = chal_full["ba_gtf_loss"] <= inc_search["ba_gtf_loss"] + 0.055
    else:
        gate_accept = chal_full["ba_gtf_loss"] <= inc_search["ba_gtf_loss"] + 0.015

    bf_theta = challenger if gate_accept else DEFAULT_THETA.copy()
    bf_eval_rec = (
        inc_eval_rec
        if not gate_accept
        else run_orb_subprocess(seq_dir, vocab, bf_theta, eval_start, eval_stop, -1)
    )
    bf_ate, bf_cov = evaluate_heldout_ate(bf_eval_rec, gt_path)
    bf_failed = (bf_ate is None) or (bf_cov < 0.50)
    bf_eff_ate = 1.0 if bf_failed else bf_ate
    bf_harm = bf_failed or ((bf_ate - inc_ate) > ETA_TUM_ORB) or ((bf_cov - inc_cov) < -0.05)

    # Causal archive update strictly after completing this sequence
    best_obs_theta = challenger if (chal_full["ba_gtf_loss"] < inc_search["ba_gtf_loss"]) else DEFAULT_THETA
    best_obs_loss = min(chal_full["ba_gtf_loss"], inc_search["ba_gtf_loss"])
    archive.add(
        TaskRecord(
            task_id=seq_name,
            group="tum_live",
            completed_at=f"2026-12-08T16:{seq_idx:02d}:30Z",
            context={"camera": seq_name.split("_")[0]},
            embedding=tuple(float(v) for v in context_vec),
            observations=(
                {
                    "x": best_obs_theta.tolist(),
                    "loss": float(best_obs_loss),
                    "cost_seconds": 1.0,
                    "observed_at": f"2026-12-08T16:{seq_idx:02d}:15Z",
                },
            ),
            versions={"bifrost": "0.2.0", "orbslam3": "0.1.4"},
            seeds={"base": base_seed},
            model_hyperparameters={"kernel": "matern52"},
        )
    )

    out_methods["bifrost_bo"] = {
        "theta": bf_theta.tolist(),
        "decoded_config": decode_orb_theta(bf_theta),
        "gate_authorized_challenger": bool(gate_accept),
        "triangle_certified": bool(q_gate["triangle_certified"]),
        "kinematic_collapse": bool(q_gate["kinematic_collapse"]),
        "search_cross_rmse_m": None if not np.isfinite(cross_rmse) else float(cross_rmse),
        "raw_tracked_ate_m": bf_ate,
        "heldout_ate_m": bf_eff_ate,
        "heldout_tracking_failed": bool(bf_failed),
        "heldout_coverage": bf_cov,
        "delta_ate_m": float(bf_eff_ate - inc_ate),
        "harmful": bool(bf_harm),
        "budget_spent": round(bf_spent, 2),
    }
    print(
        f"  BIFROST-BO (Ours)    | Held-out ATE = {100*bf_eff_ate:.2f} cm (cov={100*bf_cov:.1f}%, harm={bf_harm}, gate={gate_accept})",
        flush=True,
    )
    method_ckpt_file.unlink(missing_ok=True)

    return {
        "sequence": seq_name,
        "tuning_window": [0, 240],
        "heldout_window": [eval_start, eval_stop],
        "eta_m": ETA_TUM_ORB,
        "methods": out_methods,
    }


def _normalize_ckpt_result(res: dict) -> dict:
    inc_ate = float(res["methods"]["default_orbslam3"]["heldout_ate_m"])
    for m, md in res["methods"].items():
        if m == "default_orbslam3":
            md.setdefault("raw_tracked_ate_m", inc_ate)
            continue
        raw_ate = md.get("raw_tracked_ate_m", md["heldout_ate_m"])
        md["raw_tracked_ate_m"] = raw_ate
        cov = float(md["heldout_coverage"])
        failed = (raw_ate is None) or (cov < 0.50) or bool(md.get("heldout_tracking_failed", False))
        eff = 1.0 if failed else float(raw_ate)
        md["heldout_tracking_failed"] = bool(failed)
        md["heldout_ate_m"] = eff
        md["delta_ate_m"] = float(eff - inc_ate)
    return res


def run_study_d(repo_root: Path, cache_root: Path, max_new_seqs: int = 6) -> dict:
    vocab = ensure_vocabulary(cache_root / "ORBvoc.txt")
    ckpt_file = cache_root / "study_d_ckpt.json"
    ckpt: dict[str, dict] = json.loads(ckpt_file.read_text(encoding="utf-8")) if ckpt_file.exists() else {}

    archive = TaskArchive()
    seq_results = []
    ran_new = 0
    for idx, (seq_name, ctx) in enumerate(LIVE_SEQUENCES):
        if seq_name in ckpt:
            entry = ckpt[seq_name]
            seq_results.append(_normalize_ckpt_result(entry["result"]))
            archive.add(
                TaskRecord(
                    task_id=seq_name,
                    group="tum_live",
                    completed_at=f"2026-12-08T16:{idx:02d}:30Z",
                    context={"camera": seq_name.split("_")[0]},
                    embedding=tuple(float(v) for v in ctx),
                    observations=(
                        {
                            "x": entry["archive_theta"],
                            "loss": float(entry["archive_loss"]),
                            "cost_seconds": 1.0,
                            "observed_at": f"2026-12-08T16:{idx:02d}:15Z",
                        },
                    ),
                    versions={"bifrost": "0.2.0", "orbslam3": "0.1.4"},
                    seeds={"base": 8100 + 100 * idx},
                    model_hyperparameters={"kernel": "matern52"},
                )
            )
            print(f"[Study D · Seq {idx + 1}/{len(LIVE_SEQUENCES)}] {seq_name} loaded from checkpoint.", flush=True)
            continue
        if ran_new >= max_new_seqs:
            break
        res = run_sequence_benchmark(idx, seq_name, ctx, cache_root, vocab, archive)
        last_rec = archive.records[-1]
        obs0 = last_rec.observations[0]
        ckpt[seq_name] = {
            "result": res,
            "archive_theta": list(obs0["x"]),
            "archive_loss": float(obs0["loss"]),
        }
        ckpt_file.parent.mkdir(parents=True, exist_ok=True)
        ckpt_file.write_text(json.dumps(ckpt, indent=2), encoding="utf-8")
        seq_results.append(res)
        ran_new += 1

    if len(seq_results) < len(LIVE_SEQUENCES):
        return {"partial": True, "completed": len(seq_results), "total": len(LIVE_SEQUENCES)}

    methods = ("default_orbslam3", "fontan_civera_gtf_bo", "mala_acq_bo", "bifrost_bo")
    summaries = {}
    for m in methods:
        ates_cm = [100.0 * r["methods"][m]["heldout_ate_m"] for r in seq_results]
        d_ates_cm = [100.0 * r["methods"][m]["delta_ate_m"] for r in seq_results]
        harms = [int(r["methods"][m]["harmful"]) for r in seq_results]
        covs = [r["methods"][m]["heldout_coverage"] for r in seq_results]
        summaries[m] = {
            "sequences": len(seq_results),
            "mean_heldout_ate_cm": float(np.mean(ates_cm)),
            "median_heldout_ate_cm": float(np.median(ates_cm)),
            "heldout_ate_cm_ci95": bca_ci95(ates_cm),
            "mean_delta_ate_vs_default_cm": float(np.mean(d_ates_cm)),
            "harmful_deployments": int(sum(harms)),
            "harm_rate": float(np.mean(harms)),
            "mean_heldout_coverage": float(np.mean(covs)),
        }

    payload = {
        "backend": "ORB-SLAM3 C++ (pyorbslam3 0.1.4, RGB-D mode)",
        "dataset": "TUM RGB-D (CC BY 4.0, streamed to /tmp, zero raw images/GT redistributed)",
        "hyperparameter_dimension": 7,
        "budget_units": BUDGET_UNITS,
        "fidelity_frames": FIDELITY_FRAMES,
        "fidelity_costs": FIDELITY_COSTS,
        "sequences": seq_results,
        "summaries": summaries,
    }
    out_path = repo_root / "results" / "study_d_live_orbslam3_bo.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--seq-dir", type=str)
    parser.add_argument("--vocab", type=str)
    parser.add_argument("--cfg-json", type=str)
    parser.add_argument("--start", type=int)
    parser.add_argument("--stop", type=int)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--out", type=str)
    parser.add_argument("--seeds-json", type=str, default=None)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--cache", type=Path, default=Path("/tmp/bifrost_live_slam"))
    parser.add_argument("--max-new-seqs", type=int, default=6)
    args = parser.parse_args()

    if args.worker:
        worker_entry(args)
        return

    res = run_study_d(args.repo, args.cache, max_new_seqs=args.max_new_seqs)
    if res.get("partial"):
        print(f"\nStudy D checkpoint saved ({res['completed']}/{res['total']} sequences completed).", flush=True)
        return
    print("\n=== STUDY D: LIVE C++ ORB-SLAM3 7D MULTI-FIDELITY BO SUMMARY ===")
    for m, s in res["summaries"].items():
        print(
            f"  {m:24s} | Mean ATE={s['mean_heldout_ate_cm']:6.2f} cm | "
            f"Median ATE={s['median_heldout_ate_cm']:6.2f} cm | "
            f"Harm={s['harmful_deployments']}/{s['sequences']} | "
            f"Cov={100*s['mean_heldout_coverage']:5.1f}%"
        )


if __name__ == "__main__":
    main()
