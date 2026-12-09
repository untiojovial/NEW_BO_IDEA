"""Generate all LaTeX macros and tabular bodies for paper/main.tex from results/*.json.

Every numerical claim in the manuscript comes from a committed JSON file in
``results/``; no numbers are hand-typed in ``paper/main.tex``.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def fmt_pct(val: float, signed: bool = False) -> str:
    pct = 100.0 * float(val)
    s = f"{pct:+.1f}" if signed else f"{pct:.1f}"
    return s.replace("-", "\\ensuremath{-}").replace("+", "\\ensuremath{+}")


def fmt_ci_pct(ci: list[float], signed: bool = False) -> str:
    return f"[{fmt_pct(ci[0], signed=signed)}, {fmt_pct(ci[1], signed=signed)}]"


def fmt_num(val: float, digits: int = 3) -> str:
    return f"{float(val):.{digits}f}".replace("-", "\\ensuremath{-}")


def generate(repo_root: Path) -> None:
    ab = json.loads((repo_root / "results" / "study_ab_slam.json").read_text(encoding="utf-8"))
    sc = json.loads((repo_root / "results" / "study_c_multifidelity_bo.json").read_text(encoding="utf-8"))

    macros: dict[str, str] = {}
    macros["TotalSlamUnits"] = str(ab["total_units"])
    macros["ExactDiscrepancies"] = str(ab["exactness_discrepancies"])

    # Study A & B key macros for Test ORB-SLAM3 and Test Open3D
    for phase, ptag in (("dev", "Dev"), ("test", "Test")):
        for backend, btag in (("orb", "Orb"), ("open3d", "Dense")):
            sa = ab["summaries"][phase][backend]["study_a_sealed_gtf_proxy"]
            sb = ab["summaries"][phase][backend]["study_b_qm_bagtf"]
            prefix = f"{ptag}{btag}"
            macros[f"{prefix}Units"] = str(sa["units"])
            macros[f"{prefix}TriCount"] = str(ab["summaries"][phase][backend]["triangle_certified_count"])
            macros[f"{prefix}KinColCount"] = str(ab["summaries"][phase][backend]["kinematic_collapse_count"])

            # Study A parallel latency on original sealed panels
            for p, wname in (("1", "One"), ("2", "Two"), ("4", "Four"), ("8", "Eight")):
                la = sa["latency_by_workers"][p]
                macros[f"{prefix}SealedCutsLat{wname}"] = fmt_pct(la["seq_cuts_mean"], signed=True)
                macros[f"{prefix}SealedPbLat{wname}"] = fmt_pct(la["gp_p_balance_mean"], signed=True)
                macros[f"{prefix}SealedGainLat{wname}"] = fmt_pct(la["paired_gain_over_cuts_mean"], signed=True)
                macros[f"{prefix}SealedGainCi{wname}"] = fmt_ci_pct(la["paired_gain_over_cuts_ci95"], signed=True)

                lb = sb["latency_by_workers"][p]
                macros[f"{prefix}QmCutsLat{wname}"] = fmt_pct(lb["seq_cuts_mean"], signed=True)
                macros[f"{prefix}QmPbLat{wname}"] = fmt_pct(lb["gp_p_balance_mean"], signed=True)
                macros[f"{prefix}QmPbLatLower{wname}"] = fmt_pct(lb["gp_p_balance_lower95"], signed=True)

            macros[f"{prefix}SealedCutsCpu"] = fmt_pct(sa["cuts_cpu_mean"])
            macros[f"{prefix}SealedPbCpu"] = fmt_pct(sa["gp_p_balance_p4_cpu_mean"])
            macros[f"{prefix}QmCutsCpu"] = fmt_pct(sb["cuts_cpu_mean"])
            macros[f"{prefix}QmPbCpu"] = fmt_pct(sb["gp_p_balance_p4_cpu_mean"])
            macros[f"{prefix}QmPbCpuLower"] = fmt_pct(sb["gp_p_balance_p4_cpu_lower95"])

            for win, wtag in (("audit_window", "Aud"), ("evaluation_window", "Eval")):
                ga = sa["geometry"][win]
                gb = sb["geometry"][win]
                macros[f"{prefix}Def{wtag}"] = str(ga["defined_units"])
                macros[f"{prefix}Harm{wtag}"] = str(ga["total_harmful"])
                macros[f"{prefix}Safe{wtag}"] = str(ga["total_harmless"])
                macros[f"{prefix}OldAuthHarm{wtag}"] = str(ga["authorized_harmful"])
                macros[f"{prefix}OldAuthSafe{wtag}"] = str(ga["authorized_harmless"])
                macros[f"{prefix}QmAuthHarm{wtag}"] = str(gb["authorized_harmful"])
                macros[f"{prefix}QmAuthSafe{wtag}"] = str(gb["authorized_harmless"])
                up_b = gb["false_pass_upper95_given_auth"]
                macros[f"{prefix}QmFpUpper{wtag}"] = "--" if up_b is None else fmt_pct(up_b)

    # Study C macros
    macros["StudyCEpisodes"] = str(sc["target_episodes"])
    macros["StudyCBudget"] = f"{sc['budget_units']:.1f}"
    name_map = {
        "fontan_civera_gtf_bo": "Fc",
        "mala_acq_bo": "Mala",
        "local_ba_bo": "Loc",
        "uncertified_transfer_bo": "Uncert",
        "bifrost_bo": "Bifrost",
    }
    for mkey, mtag in name_map.items():
        ms = sc["method_summaries"][mkey]
        macros[f"Sc{mtag}NormAte"] = fmt_num(ms["normalized_ate_mean"], 3)
        macros[f"Sc{mtag}Impr"] = fmt_pct(ms["relative_ate_improvement_mean"], signed=True)
        macros[f"Sc{mtag}HarmOne"] = fmt_pct(ms["harm_rate_vs_incumbent_rho1"])
        macros[f"Sc{mtag}HarmZero"] = fmt_pct(ms["harm_rate_vs_incumbent_rho0"])

    for mkey, mtag in (("fontan_civera_gtf_bo", "Fc"), ("mala_acq_bo", "Mala"), ("local_ba_bo", "Loc"), ("uncertified_transfer_bo", "Uncert")):
        pv = sc["paired_vs_bifrost"][mkey]
        macros[f"ScWinVs{mtag}"] = fmt_pct(pv["win_rate"])

    cc = sc["coupling_certification"]
    macros["ScBernUpZeroBf"] = fmt_pct(cc["bifrost_vs_local"]["upper_at_rho0"])
    macros["ScBernUpOneBf"] = fmt_pct(cc["bifrost_vs_local"]["upper_at_rho1"])
    macros["ScBernUpZeroUn"] = fmt_pct(cc["uncertified_transfer_vs_local"]["upper_at_rho0"])
    macros["ScBernUpOneUn"] = fmt_pct(cc["uncertified_transfer_vs_local"]["upper_at_rho1"])
    macros["ScBernUpZeroFc"] = fmt_pct(cc["fontan_civera_vs_local"]["upper_at_rho0"])
    macros["ScBernUpOneFc"] = fmt_pct(cc["fontan_civera_vs_local"]["upper_at_rho1"])

    sd_path = repo_root / "results" / "study_d_live_orbslam3_bo.json"
    se_path = repo_root / "results" / "study_e_open3d_cycle.json"
    sd = json.loads(sd_path.read_text(encoding="utf-8")) if sd_path.exists() else None
    se = json.loads(se_path.read_text(encoding="utf-8")) if se_path.exists() else None

    if sd is not None:
        macros["SdSeqCount"] = str(len(sd["sequences"]))
        macros["SdBudget"] = f"{float(sd['budget_units']):.1f}"
        for mkey, mtag in (
            ("default_orbslam3", "Def"),
            ("fontan_civera_gtf_bo", "Fc"),
            ("mala_acq_bo", "Mala"),
            ("bifrost_bo", "Bf"),
        ):
            ms = sd["summaries"][mkey]
            macros[f"Sd{mtag}MeanAteCm"] = fmt_num(ms["mean_heldout_ate_cm"], 2)
            macros[f"Sd{mtag}MedAteCm"] = fmt_num(ms["median_heldout_ate_cm"], 2)
            macros[f"Sd{mtag}HarmCount"] = str(ms["harmful_deployments"])
            macros[f"Sd{mtag}CovPct"] = fmt_pct(ms["mean_heldout_coverage"])
            deltas = [float(r["methods"][mkey]["delta_ate_m"]) for r in sd["sequences"]]
            macros[f"Sd{mtag}Wins"] = str(sum(d < -1e-3 for d in deltas))
            macros[f"Sd{mtag}WorstDeltaCm"] = fmt_num(100.0 * max(deltas), 2)
            macros[f"Sd{mtag}Collapses"] = str(
                sum(bool(r["methods"][mkey].get("heldout_tracking_failed", False)) for r in sd["sequences"])
            )

    if se is not None:
        for ph, ptag in (("dev", "Dev"), ("test", "Test")):
            for mkey, mtag in (
                ("capped_gtf_proxy", "Old"),
                ("qm_bagtf", "Qm"),
                ("qm_bagtf_plus_cycle", "Cyc"),
            ):
                es = se["summaries"][ph][mkey]
                macros[f"Se{ptag}{mtag}AudHarm"] = str(es["audit_authorized_harmful"])
                macros[f"Se{ptag}{mtag}AudHarmTot"] = str(es["audit_total_harmful"])
                macros[f"Se{ptag}{mtag}AudSafe"] = str(es["audit_authorized_harmless"])
                macros[f"Se{ptag}{mtag}AudSafeTot"] = str(es["audit_total_harmless"])
                macros[f"Se{ptag}{mtag}EvalHarm"] = str(es["eval_authorized_harmful"])
                macros[f"Se{ptag}{mtag}EvalHarmTot"] = str(es["eval_total_harmful"])
                macros[f"Se{ptag}{mtag}EvalSafe"] = str(es["eval_authorized_harmless"])
                macros[f"Se{ptag}{mtag}EvalSafeTot"] = str(es["eval_total_harmless"])

    gen_dir = repo_root / "paper" / "generated"
    gen_dir.mkdir(parents=True, exist_ok=True)

    macro_lines = ["% Auto-generated by experiments.generate_paper_macros; do not edit.\n"]
    for k, v in sorted(macros.items()):
        macro_lines.append(f"\\newcommand{{\\bf{k}}}{{{v}}}\n")
    (gen_dir / "macros.tex").write_text("".join(macro_lines), encoding="utf-8")

    # Table 1: Study A parallel wall-clock latency savings on sealed panels (p = 1, 2, 4, 8)
    t1 = ["% Auto-generated Table 1 body\n"]
    for phase, backend, label in (
        ("test", "orb", "ORB-SLAM3 (Test, $N=22$)"),
        ("test", "open3d", "Open3D RGB-D (Test, $N=11$)"),
        ("dev", "orb", "ORB-SLAM3 (Dev, $N=15$)"),
        ("dev", "open3d", "Open3D RGB-D (Dev, $N=10$)"),
    ):
        sa = ab["summaries"][phase][backend]["study_a_sealed_gtf_proxy"]
        l = sa["latency_by_workers"]
        t1.append(
            f"{label} & seq-\\texttt{{cuts}} & {fmt_pct(l['1']['seq_cuts_mean'], True)}\\% & "
            f"{fmt_pct(l['2']['seq_cuts_mean'], True)}\\% & {fmt_pct(l['4']['seq_cuts_mean'], True)}\\% & "
            f"{fmt_pct(l['8']['seq_cuts_mean'], True)}\\% \\\\\n"
        )
        t1.append(
            f" & \\textbf{{\\texttt{{GP-p-Balance}}}} & \\textbf{{{fmt_pct(l['1']['gp_p_balance_mean'], True)}\\%}} & "
            f"\\textbf{{{fmt_pct(l['2']['gp_p_balance_mean'], True)}\\%}} & "
            f"\\textbf{{{fmt_pct(l['4']['gp_p_balance_mean'], True)}\\%}} & "
            f"\\textbf{{{fmt_pct(l['8']['gp_p_balance_mean'], True)}\\%}} \\\\\n\\midrule\n"
        )
    if t1[-1].endswith("\\midrule\n"):
        t1[-1] = t1[-1][: -len("\\midrule\n")]
    (gen_dir / "table_study_a.tex").write_text("".join(t1), encoding="utf-8")

    # Table 2: Study B Ground-Truth-Free Safety & Efficiency (Old GTF Proxy vs QM-BA-GTF)
    t2 = ["% Auto-generated Table 2 body\n"]
    for phase, backend, label in (
        ("test", "orb", "ORB-SLAM3 Test"),
        ("test", "open3d", "Open3D Test"),
        ("dev", "orb", "ORB-SLAM3 Dev"),
        ("dev", "open3d", "Open3D Dev"),
    ):
        sa = ab["summaries"][phase][backend]["study_a_sealed_gtf_proxy"]
        sb = ab["summaries"][phase][backend]["study_b_qm_bagtf"]
        ga_a, ga_e = sa["geometry"]["audit_window"], sa["geometry"]["evaluation_window"]
        gb_a, gb_e = sb["geometry"]["audit_window"], sb["geometry"]["evaluation_window"]
        t2.append(
            f"{label} & Capped GTF Proxy & "
            f"{ga_a['authorized_harmful']}/{ga_a['total_harmful']} & {ga_a['authorized_harmless']}/{ga_a['total_harmless']} & "
            f"{ga_e['authorized_harmful']}/{ga_e['total_harmful']} & {ga_e['authorized_harmless']}/{ga_e['total_harmless']} & "
            f"{fmt_pct(sa['cuts_cpu_mean'])}\\% & {fmt_pct(sa['latency_by_workers']['4']['seq_cuts_mean'], True)}\\% \\\\\n"
        )
        t2.append(
            f" & \\textbf{{QM-BA-GTF + GP-$p$-Bal}} & "
            f"\\textbf{{{gb_a['authorized_harmful']}/{gb_a['total_harmful']}}} & \\textbf{{{gb_a['authorized_harmless']}/{gb_a['total_harmless']}}} & "
            f"\\textbf{{{gb_e['authorized_harmful']}/{gb_e['total_harmful']}}} & \\textbf{{{gb_e['authorized_harmless']}/{gb_e['total_harmless']}}} & "
            f"\\textbf{{{fmt_pct(sb['gp_p_balance_p4_cpu_mean'])}\\%}} & \\textbf{{{fmt_pct(sb['latency_by_workers']['4']['gp_p_balance_mean'], True)}\\%}} \\\\\n\\midrule\n"
        )
    if t2[-1].endswith("\\midrule\n"):
        t2[-1] = t2[-1][: -len("\\midrule\n")]
    (gen_dir / "table_study_b.tex").write_text("".join(t2), encoding="utf-8")

    # Table 3: Study C 10D Multi-Fidelity SLAM BO
    t3 = ["% Auto-generated Table 3 body\n"]
    labels_c = [
        ("fontan_civera_gtf_bo", "Font\\'an--Civera GTF-BO~\\cite{fontan2024lookma}"),
        ("mala_acq_bo", "MALA Acquisition BO~\\cite{garciabarcos2025advanced}"),
        ("local_ba_bo", "Single-Fidelity Local BA-BO (\\texttt{AxisForgeBO})"),
        ("uncertified_transfer_bo", "Uncertified MF-Transfer BO (no gate)"),
        ("bifrost_bo", "\\textbf{BIFROST-BO (Ours: MF-KG + \\texttt{GP-$p$-Bal})}"),
    ]
    for mkey, mlabel in labels_c:
        ms = sc["method_summaries"][mkey]
        ci_ate = f"[{fmt_num(ms['normalized_ate_ci95'][0], 2)}, {fmt_num(ms['normalized_ate_ci95'][1], 2)}]"
        bold = mkey == "bifrost_bo"
        b_open = "\\textbf{" if bold else ""
        b_close = "}" if bold else ""
        t3.append(
            f"{mlabel} & {b_open}{fmt_num(ms['normalized_ate_mean'], 3)}{b_close} {ci_ate} & "
            f"{b_open}{fmt_pct(ms['relative_ate_improvement_mean'], True)}\\%{b_close} & "
            f"{b_open}{fmt_pct(ms['harm_rate_vs_incumbent_rho1'])}\\%{b_close} & "
            f"{b_open}{fmt_pct(ms['harm_rate_vs_incumbent_rho0'])}\\%{b_close} \\\\\n"
        )
    (gen_dir / "table_study_c.tex").write_text("".join(t3), encoding="utf-8")

    if sd is not None:
        t4 = ["% Auto-generated Table 4 body (Live C++ ORB-SLAM3 7D BO)\n"]
        labels_d = [
            ("default_orbslam3", "Default ORB-SLAM3 TUM Settings~\\cite{campos2021orbslam3}"),
            ("fontan_civera_gtf_bo", "Font\\'an--Civera GTF-BO~\\cite{fontan2024lookma}"),
            ("mala_acq_bo", "MALA Acquisition BO~\\cite{garciabarcos2025advanced}"),
            ("bifrost_bo", "\\textbf{BIFROST-BO (Ours: Live MF-KG + QM-BA-GTF)}"),
        ]
        n_seq = len(sd["sequences"])
        for mkey, mlabel in labels_d:
            ms = sd["summaries"][mkey]
            bold = mkey == "bifrost_bo"
            bo, bc = ("\\textbf{", "}") if bold else ("", "")
            t4.append(
                f"{mlabel} & {bo}{fmt_num(ms['mean_heldout_ate_cm'], 2)}{bc} & "
                f"{bo}{fmt_num(ms['median_heldout_ate_cm'], 2)}{bc} & "
                f"{bo}{ms['harmful_deployments']}/{n_seq}{bc} & "
                f"{bo}{fmt_pct(ms['mean_heldout_coverage'])}\\%{bc} \\\\\n"
            )
        (gen_dir / "table_study_d.tex").write_text("".join(t4), encoding="utf-8")

    if se is not None:
        t5 = ["% Auto-generated Table 5 body (Real Open3D C++ Forward-Backward Cycle)\n"]
        for ph, plabel in (("test", "Open3D Test ($N=11$)"), ("dev", "Open3D Dev ($N=10$)")):
            for idx_m, (mkey, mlabel) in enumerate((
                ("capped_gtf_proxy", "Capped GTF Proxy"),
                ("qm_bagtf", "QM-BA-GTF (Stage 1)"),
                ("qm_bagtf_plus_cycle", "\\textbf{QM-BA-GTF + $SE(3)$ Cycle}"),
            )):
                es = se["summaries"][ph][mkey]
                bold = mkey == "qm_bagtf_plus_cycle"
                bo, bc = ("\\textbf{", "}") if bold else ("", "")
                row_lbl = plabel if idx_m == 0 else ""
                t5.append(
                    f"{row_lbl} & {mlabel} & "
                    f"{bo}{es['audit_authorized_harmful']}/{es['audit_total_harmful']}{bc} & "
                    f"{bo}{es['audit_authorized_harmless']}/{es['audit_total_harmless']}{bc} & "
                    f"{bo}{es['eval_authorized_harmful']}/{es['eval_total_harmful']}{bc} & "
                    f"{bo}{es['eval_authorized_harmless']}/{es['eval_total_harmless']}{bc} \\\\\n"
                )
            t5.append("\\midrule\n")
        if t5[-1] == "\\midrule\n":
            t5.pop()
        (gen_dir / "table_study_e.tex").write_text("".join(t5), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    generate(args.repo)
    print("Generated LaTeX macros and tables in paper/generated/")


if __name__ == "__main__":
    main()
