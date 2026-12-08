"""Extract compact scalar trajectory summaries from PRISM-BO's stored replays.

No raw images or reference trajectory coordinates are copied (respecting KITTI
CC BY-NC-SA 3.0 academic terms). Only derived scalar invariants per replay
(cross-arm SE(3) Kabsch RMSE, se(3) step-speed burst ratio, tracking coverage,
and sealed panel timings/outcomes) are archived in ``data/slam_panels_summary.json.gz``
so Studies A and B run standalone and deterministically in seconds.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path

from bifrost.quotient_gtf import (
    ba_gtf_atom_loss,
    cross_trajectory_rmse,
    trajectory_kinematics,
)

D0_MAP = {"kitti": 0.50, "tum": 0.05}


def atom_seed(row: int, atom: int) -> int:
    return 5000 + 10 * row + atom


def load_gz_json(path: Path) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def extract_all(prism_root: Path, out_path: Path) -> dict:
    geometric = json.loads((prism_root / "results/fase4/geometric.json").read_text(encoding="utf-8"))
    records = []

    splits = [
        ("dev", "orb", prism_root / "results/fase3"),
        ("dev", "open3d", prism_root / "results/fase3/open3d"),
        ("test", "orb", prism_root / "results/fase4"),
        ("test", "open3d", prism_root / "results/fase4/open3d"),
    ]

    for phase, backend, folder in splits:
        analysis = json.loads((folder / "analysis.json").read_text(encoding="utf-8"))
        eta_map = analysis["eta"]
        geo_units = {
            u["unit"]: u for u in geometric[phase][backend]["units"]
        }
        for dec_path in sorted((folder / "decisions").glob("*.json")):
            dec = json.loads(dec_path.read_text(encoding="utf-8"))
            dataset = dec["dataset"]
            unit = dec["unit"]
            uname = f"{dataset}-{unit}"
            panel = dec["panel"]
            pair = panel["pair"]
            d0 = D0_MAP[dataset]

            replay_dir = folder / "replays" / dataset / unit
            nom_cand = load_gz_json(replay_dir / f"{dataset}-{unit}-audit-c{pair[0]}-s-1.json.gz")
            nom_inc = load_gz_json(replay_dir / f"{dataset}-{unit}-audit-c{pair[1]}-s-1.json.gz")

            cross_rmse, cross_cov = cross_trajectory_rmse(nom_cand, nom_inc)
            kin_cand = trajectory_kinematics(nom_cand)
            kin_inc = trajectory_kinematics(nom_inc)

            cfgs = [pair[0]] * 8 + [pair[1]] * 8
            nom_by_cfg = {pair[0]: nom_cand, pair[1]: nom_inc}
            ba_atoms = []
            atom_diagnostics = []
            for r, cfg in enumerate(cfgs):
                row_losses = []
                row_diag = []
                for k in range(3):
                    seed = atom_seed(r % 8, k)
                    dist = load_gz_json(replay_dir / f"{dataset}-{unit}-audit-c{cfg}-s{seed}.json.gz")
                    loss_val = ba_gtf_atom_loss(nom_by_cfg[cfg], dist, d0)
                    rmse_nom, q_com = cross_trajectory_rmse(nom_by_cfg[cfg], dist)
                    dk = trajectory_kinematics(dist)
                    row_losses.append(loss_val)
                    row_diag.append({
                        "rmse_nom": None if not (rmse_nom < 1e9) else round(rmse_nom, 6),
                        "q_common": round(q_com, 4),
                        "burst": round(dk.burst_ratio, 4),
                        "failed": dk.failed,
                    })
                ba_atoms.append(row_losses)
                atom_diagnostics.append(row_diag)

            g_info = geo_units.get(uname)
            records.append({
                "phase": phase,
                "backend": backend,
                "dataset": dataset,
                "unit": unit,
                "unit_key": uname,
                "coincidence": bool(dec["coincidence"]),
                "eta": float(eta_map[dataset]),
                "d0": d0,
                "pair": pair,
                "cross_rmse": None if not (cross_rmse < 1e9) else float(cross_rmse),
                "cross_common_coverage": float(cross_cov),
                "nominal_kinematics": {
                    "candidate": kin_cand.__dict__,
                    "incumbent": kin_inc.__dict__,
                },
                "sealed_panel": {
                    "atoms": panel["atoms"],
                    "bounds": panel["bounds"],
                    "totals": panel["totals"],
                    "prices": panel["prices"],
                    "atom_seconds": panel["atom_seconds"],
                    "nominal_seconds": panel["nominal_seconds"],
                    "random_order": panel["random_order"],
                    "accept": bool(panel["accept"]),
                    "saving": float(panel["saving"]),
                    "cuts_bought": panel["rules"]["cuts"]["bought"],
                    "balance_bought": panel["rules"]["balance"]["bought"],
                    "rounds_bought": panel["rules"]["rounds"]["bought"],
                },
                "ba_gtf_atoms": ba_atoms,
                "atom_diagnostics": atom_diagnostics,
                "has_reference": g_info is not None,
                "audit_window": g_info["audit_window"] if g_info else None,
                "evaluation_window": g_info["evaluation"] if g_info else None,
                "oracle_d8_accept": g_info["geometric"]["1.0"]["accept"] if g_info else None,
            })

    payload = {
        "schema_version": 1,
        "source_repository": "untiojovial/PRISM-BO",
        "total_units": len(records),
        "units": records,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    raw_bytes = (json.dumps(payload, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")
    with open(out_path, "wb") as raw_fh:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw_fh, mtime=0) as gz:
            gz.write(raw_bytes)
    digest = hashlib.sha256(out_path.read_bytes()).hexdigest()
    return {"units": len(records), "sha256": digest, "path": str(out_path)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--prism", type=Path, default=Path("/home/antigravity/repos/PRISM-BO"))
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "data" / "slam_panels_summary.json.gz",
    )
    args = parser.parse_args()
    info = extract_all(args.prism, args.out)
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
