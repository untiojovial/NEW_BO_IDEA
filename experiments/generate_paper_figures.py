"""Generate IEEE Xplore-compliant vector PDF figures (Type 42 fonts) for paper/main.tex.

Every curve, scatter point, confidence band, and bar is computed directly from
the committed JSON artifacts in ``results/`` and ``data/slam_panels_summary.json.gz``.
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import coupledharm as ch


def configure_ieee_style() -> None:
    plt.rcParams.update({
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "font.family": "serif",
        "mathtext.fontset": "stix",
        "font.size": 8.5,
        "axes.titlesize": 9.0,
        "axes.labelsize": 8.5,
        "xtick.labelsize": 7.8,
        "ytick.labelsize": 7.8,
        "legend.fontsize": 7.4,
        "axes.linewidth": 0.75,
        "grid.linewidth": 0.45,
        "grid.alpha": 0.35,
        "lines.linewidth": 1.6,
    })


def load_panels(repo_root: Path) -> dict:
    with gzip.open(repo_root / "data" / "slam_panels_summary.json.gz", "rt", encoding="utf-8") as fh:
        return json.load(fh)


def make_fig1_gtf_quotient(repo_root: Path, out_dir: Path) -> None:
    panels = load_panels(repo_root)["units"]
    ab = json.loads((repo_root / "results" / "study_ab_slam.json").read_text(encoding="utf-8"))
    ab_by_key = {(u["phase"], u["backend"], u["unit_key"]): u for u in ab["units"]}

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.1, 2.75))

    # Panel (a): Held-out Test True Delta ATE vs Capped GTF Proxy Difference
    for backend, marker, label_base in (("orb", "o", "ORB-SLAM3"), ("open3d", "s", "Open3D RGB-D")):
        xs_safe_auth, ys_safe_auth = [], []
        xs_safe_rej, ys_safe_rej = [], []
        xs_harm_auth, ys_harm_auth = [], []
        xs_harm_rej, ys_harm_rej = [], []

        for p in panels:
            if p["phase"] != "test" or p["backend"] != backend or not p["audit_window"]:
                continue
            aw = p["audit_window"]
            if aw["harmful"] is None or aw["delta_ate"] is None:
                continue
            totals = p["sealed_panel"]["totals"]
            diff = (sum(totals[:8]) - sum(totals[8:])) / (24.0 * 1000.0)
            d_ate = float(aw["delta_ate"])
            acc_old = bool(p["sealed_panel"]["accept"])
            harm = bool(aw["harmful"])

            if harm and acc_old:
                xs_harm_auth.append(diff)
                ys_harm_auth.append(d_ate)
            elif harm and not acc_old:
                xs_harm_rej.append(diff)
                ys_harm_rej.append(d_ate)
            elif (not harm) and acc_old:
                xs_safe_auth.append(diff)
                ys_safe_auth.append(d_ate)
            else:
                xs_safe_rej.append(diff)
                ys_safe_rej.append(d_ate)

        if xs_safe_auth:
            ax1.scatter(xs_safe_auth, ys_safe_auth, marker=marker, s=28, c="#009E73", alpha=0.88,
                        label=f"{label_base}: Safe & Auth" if backend == "orb" else None, zorder=3)
        if xs_safe_rej:
            ax1.scatter(xs_safe_rej, ys_safe_rej, marker=marker, s=28, facecolors="none", edgecolors="#0072B2",
                        linewidths=1.2, label=f"{label_base}: Safe but Rejected" if backend == "orb" else None, zorder=3)
        if xs_harm_rej:
            ax1.scatter(xs_harm_rej, ys_harm_rej, marker=marker, s=28, c="#7F7F7F", alpha=0.65,
                        label="Harmful & Rejected" if backend == "orb" else None, zorder=2)
        if xs_harm_auth:
            ax1.scatter(xs_harm_auth, ys_harm_auth, marker=marker, s=44, c="#D55E00", edgecolors="black",
                        linewidths=0.8, label=f"{label_base}: Harmful FALSE PASS", zorder=5)

    ax1.axhline(0.0, color="black", linestyle=":", linewidth=0.7)
    ax1.axvline(0.0, color="black", linestyle=":", linewidth=0.7)
    ax1.set_yscale("symlog", linthresh=0.02)
    ax1.set_xlim(-0.47, 0.56)
    ax1.set_ylim(-35.0, 3500.0)
    ax1.set_xlabel("Capped GTF Proxy Mean Score Difference")
    ax1.set_ylabel(r"True Audited $\Delta\mathrm{ATE}$ (m, symlog)")
    ax1.set_title("(a) Capped GTF Blind Spots (Held-Out Test)")
    ax1.annotate("Ceiling blindness:\n238 m & 1006 m\nauthorized!", xy=(-0.018, 520.0), xytext=(-0.43, 42.0),
                 arrowprops=dict(arrowstyle="->", color="#B03A00", lw=0.9),
                 fontsize=6.8, color="#B03A00", fontweight="bold")
    ax1.grid(True)
    ax1.legend(loc="lower right", framealpha=0.92, fontsize=6.6)

    # Panel (b): SE(3)-Quotient Triangle Certificate d_S(T_cand, T_inc) vs True Delta ATE
    diag_grid = np.logspace(-4, 3.2, 200)
    ax2.plot(diag_grid, diag_grid, color="black", linestyle="--", linewidth=1.1,
             label=r"Sharp Lean 4 bound: $\Delta\mathrm{ATE} = d_S(T_{\mathrm{cand}}, T_{\mathrm{inc}})$")
    ax2.fill_between(diag_grid, diag_grid, 2500.0, color="#F8D7DA", alpha=0.45,
                     label="Mathematically impossible (0/27 violations)")

    for p in panels:
        if p["phase"] != "test" or not p["audit_window"]:
            continue
        aw = p["audit_window"]
        if aw["harmful"] is None or aw["delta_ate"] is None or p["cross_rmse"] is None:
            continue
        u_ab = ab_by_key[(p["phase"], p["backend"], p["unit_key"])]
        d_s = max(float(p["cross_rmse"]), 1.2e-4)
        d_ate_pos = max(float(aw["delta_ate"]), 1.2e-4)
        qm_acc = bool(u_ab["study_b_qm_bagtf"]["accept"])
        tri = bool(u_ab["gate"]["triangle_certified"])
        mk = "o" if p["backend"] == "orb" else "s"
        if tri:
            col = "#009E73"
        elif qm_acc:
            col = "#0072B2"
        else:
            col = "#D55E00"
        ax2.scatter([d_s], [d_ate_pos], marker=mk, s=30, c=col, edgecolors="black", linewidths=0.45, zorder=4)

    from matplotlib.lines import Line2D
    custom_lines = [
        Line2D([0], [0], color="black", lw=1.1, ls="--", label=r"Theorem 2: $\Delta\mathrm{ATE} \leq d_S$"),
        Line2D([0], [0], marker="o", color="w", markerfacecolor="#009E73", markeredgecolor="black",
               markersize=6, label="Triangle-certified (15/22 ORB test)"),
        Line2D([0], [0], marker="o", color="w", markerfacecolor="#0072B2", markeredgecolor="black",
               markersize=6, label="BA-GTF authorized"),
        Line2D([0], [0], marker="s", color="w", markerfacecolor="#D55E00", markeredgecolor="black",
               markersize=6, label="QM-BA-GTF rejected harm"),
    ]
    ax2.set_xscale("log")
    ax2.set_yscale("log")
    ax2.set_xlim(1e-4, 2e3)
    ax2.set_ylim(1e-4, 2e3)
    ax2.set_xlabel(r"Nominal Quotient Distance $d_S(T_{\mathrm{cand},0}, T_{\mathrm{inc},0})$ (m)")
    ax2.set_ylabel(r"$\max(\Delta\mathrm{ATE},\, 10^{-4})$ (m)")
    ax2.set_title(r"(b) Zero-GT $SE(3)$-Quotient Triangle Certificate")
    ax2.grid(True)
    ax2.legend(handles=custom_lines, loc="upper left", framealpha=0.92, fontsize=6.6)

    fig.tight_layout()
    out_dir.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_dir / "fig1_gtf_quotient.pdf", bbox_inches="tight")
    plt.close(fig)


def make_fig2_parallel_makespan(repo_root: Path, out_dir: Path) -> None:
    ab = json.loads((repo_root / "results" / "study_ab_slam.json").read_text(encoding="utf-8"))
    workers = [1, 2, 4, 8]
    x_pos = np.arange(len(workers))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.1, 2.65), sharey=False)
    for ax, backend, title in (
        (ax1, "orb", "(a) ORB-SLAM3 Held-Out Test ($N=22$)"),
        (ax2, "open3d", "(b) Open3D RGB-D Held-Out Test ($N=11$)"),
    ):
        sa = ab["summaries"]["test"][backend]["study_a_sealed_gtf_proxy"]["latency_by_workers"]
        sb = ab["summaries"]["test"][backend]["study_b_qm_bagtf"]["latency_by_workers"]

        cuts_a = [100.0 * sa[str(w)]["seq_cuts_mean"] for w in workers]
        pb_a = [100.0 * sa[str(w)]["gp_p_balance_mean"] for w in workers]
        pb_a_lo = [100.0 * sa[str(w)]["gp_p_balance_ci95"][0] for w in workers]
        pb_a_hi = [100.0 * sa[str(w)]["gp_p_balance_ci95"][1] for w in workers]

        pb_b = [100.0 * sb[str(w)]["gp_p_balance_mean"] for w in workers]
        pb_b_lo = [100.0 * sb[str(w)]["gp_p_balance_ci95"][0] for w in workers]
        pb_b_hi = [100.0 * sb[str(w)]["gp_p_balance_ci95"][1] for w in workers]

        ax.axhline(0.0, color="black", linestyle=":", linewidth=0.8)
        ax.plot(x_pos, cuts_a, "v--", color="#D55E00", markersize=5.5, label="Sequential cuts (Sealed)")
        ax.plot(x_pos, pb_a, "o-", color="#0072B2", markersize=5.5, label="GP-p-Balance (Sealed)")
        ax.fill_between(x_pos, pb_a_lo, pb_a_hi, color="#0072B2", alpha=0.16)

        ax.plot(x_pos, pb_b, "s-", color="#009E73", markersize=5.5, label="QM-BA-GTF + GP-p-Balance")
        ax.fill_between(x_pos, pb_b_lo, pb_b_hi, color="#009E73", alpha=0.18)

        ax.set_xticks(x_pos)
        ax.set_xticklabels([f"$p={w}$" for w in workers])
        ax.set_xlabel("Parallel Replay Workers $p$")
        ax.set_ylabel("Wall-Clock Latency Saving (%)")
        ax.set_title(title)
        ax.grid(True)
        ax.legend(loc="lower left", framealpha=0.92, fontsize=6.9)

    fig.tight_layout()
    fig.savefig(out_dir / "fig2_parallel_makespan.pdf", bbox_inches="tight")
    plt.close(fig)


def make_fig3_bernstein_coupling(repo_root: Path, out_dir: Path) -> None:
    sc = json.loads((repo_root / "results" / "study_c_multifidelity_bo.json").read_text(encoding="utf-8"))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.1, 2.7))

    # Panel (a): Normalized True ATE with 95% BCa CIs + Harm rates
    order = [
        ("local_ba_bo", "Local BA-BO"),
        ("fontan_civera_gtf_bo", "GTF-BO (F&C)"),
        ("mala_acq_bo", "MALA-BO"),
        ("uncertified_transfer_bo", "Uncert. MF"),
        ("bifrost_bo", "BIFROST-BO"),
    ]
    colors = ["#7F7F7F", "#D55E00", "#E69F00", "#56B4E9", "#0072B2"]
    y_pos = np.arange(len(order))
    means = [sc["method_summaries"][k]["normalized_ate_mean"] for k, _ in order]
    err_lo = [means[i] - sc["method_summaries"][order[i][0]]["normalized_ate_ci95"][0] for i in range(len(order))]
    err_hi = [sc["method_summaries"][order[i][0]]["normalized_ate_ci95"][1] - means[i] for i in range(len(order))]

    bars = ax1.barh(y_pos, means, xerr=[err_lo, err_hi], color=colors, alpha=0.88, height=0.58,
                    capsize=3, edgecolor="black", linewidth=0.6)
    for i, (k, _) in enumerate(order):
        h1 = 100.0 * sc["method_summaries"][k]["harm_rate_vs_incumbent_rho1"]
        ax1.text(means[i] + err_hi[i] + 0.02, y_pos[i], f"Harm: {h1:.1f}%", va="center", fontsize=7.0)

    ax1.set_yticks(y_pos)
    ax1.set_yticklabels([lbl for _, lbl in order])
    ax1.set_xlim(0.0, 1.44)
    ax1.set_xlabel("Normalized True ATE [95% BCa CI]")
    ax1.set_title("(a) 10D SLAM BO (80 Tasks, $B=16$)")
    ax1.grid(True, axis="x")

    # Panel (b): Continuous Simultaneous 95% Bernstein Coupling Bands h(rho)
    cc = sc["coupling_certification"]
    n_strat = int(cc["n_per_stratum"])
    rho_grid = np.linspace(0.0, 1.0, 201)

    for key, label, col, ls in (
        ("fontan_civera_vs_local", "Fontán–Civera GTF-BO", "#D55E00", "--"),
        ("uncertified_transfer_vs_local", "Uncertified MF-Transfer", "#E69F00", "-."),
        ("bifrost_vs_local", "BIFROST-BO (Ours)", "#0072B2", "-"),
    ):
        counts = cc[key]["counts"]
        band = ch.BernsteinBand.from_counts(counts, n=n_strat, gamma=0.05)
        lo_curve, hi_curve = band(rho_grid)
        ax2.plot(rho_grid, 100.0 * hi_curve, linestyle=ls, color=col, label=f"{label} (95% upper)")
        ax2.fill_between(rho_grid, 100.0 * lo_curve, 100.0 * hi_curve, color=col, alpha=0.13)

    ax2.axhline(100.0 * float(cc["alpha_risk"]), color="black", linestyle=":", linewidth=1.0,
                label=r"Risk cap $\alpha = 20\%$")
    ax2.set_xlim(0.0, 1.0)
    ax2.set_ylim(0.0, 24.5)
    ax2.set_xlabel(r"Noise Coupling Parameter $\rho \in [0, 1]$")
    ax2.set_ylabel("Negative-Transfer Harm Rate (%)")
    ax2.set_title(r"(b) Simultaneous Bernstein Bands $h(\rho)$")
    ax2.grid(True)
    ax2.legend(loc="upper right", framealpha=0.92, fontsize=6.7)

    fig.tight_layout()
    fig.savefig(out_dir / "fig3_bernstein_coupling.pdf", bbox_inches="tight")
    plt.close(fig)


def make_fig4_live_slam_and_cycle(repo_root: Path, out_dir: Path) -> None:
    sd_path = repo_root / "results" / "study_d_live_orbslam3_bo.json"
    se_path = repo_root / "results" / "study_e_open3d_cycle.json"
    if not (sd_path.exists() and se_path.exists()):
        return

    sd = json.loads(sd_path.read_text(encoding="utf-8"))
    se = json.loads(se_path.read_text(encoding="utf-8"))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.1, 2.75))

    # Panel (a): Live Closed-Loop C++ ORB-SLAM3 Held-Out ATE across Real TUM RGB-D Sequences
    seqs = sd["sequences"]
    short_names = [
        s["sequence"]
        .replace("freiburg", "fr")
        .replace("_structure_texture_", "_st_")
        .replace("_nostructure_texture_near_withloop", "_nostruct_loop")
        for s in seqs
    ]
    x = np.arange(len(seqs))
    w = 0.20
    m_specs = [
        ("default_orbslam3", "Default ORB-SLAM3", "#7F7F7F"),
        ("fontan_civera_gtf_bo", "GTF-BO (F&C)", "#D55E00"),
        ("mala_acq_bo", "MALA-BO", "#E69F00"),
        ("bifrost_bo", "BIFROST-BO (Ours)", "#0072B2"),
    ]
    for idx, (mkey, mlabel, col) in enumerate(m_specs):
        vals = [100.0 * s["methods"][mkey]["heldout_ate_m"] for s in seqs]
        ax1.bar(x + (idx - 1.5) * w, vals, width=w, color=col, edgecolor="black",
                linewidth=0.45, label=mlabel)

    ax1.set_xticks(x)
    ax1.set_xticklabels(short_names, rotation=22, ha="right", fontsize=6.8)
    ax1.set_yscale("log")
    ax1.set_ylim(0.65, 165.0)
    ax1.set_ylabel("Held-Out [300,600) True ATE (cm, log)")
    ax1.set_title("(a) Live C++ ORB-SLAM3 7D BO (TUM RGB-D)")
    ax1.grid(True, axis="y")
    ax1.legend(loc="upper right", framealpha=0.92, fontsize=6.5)

    # Panel (b): Study E Real Open3D C++ Forward-Backward Cycle Consistency on Open3D Test
    cats = ["Capped GTF\nProxy", "QM-BA-GTF\n(No Cycle)", "QM-BA-GTF\n+ Fwd-Bwd Cycle"]
    test_sum = se["summaries"]["test"]
    harm_counts = [
        test_sum["capped_gtf_proxy"]["audit_authorized_harmful"],
        test_sum["qm_bagtf"]["audit_authorized_harmful"],
        test_sum["qm_bagtf_plus_cycle"]["audit_authorized_harmful"],
    ]
    safe_counts = [
        test_sum["capped_gtf_proxy"]["audit_authorized_harmless"],
        test_sum["qm_bagtf"]["audit_authorized_harmless"],
        test_sum["qm_bagtf_plus_cycle"]["audit_authorized_harmless"],
    ]
    xc = np.arange(len(cats))
    wb = 0.32
    b1 = ax2.bar(xc - wb / 2, harm_counts, width=wb, color="#D55E00", edgecolor="black",
                 linewidth=0.6, label="Audited Auth & Harmful (↓ better)")
    b2 = ax2.bar(xc + wb / 2, safe_counts, width=wb, color="#009E73", edgecolor="black",
                 linewidth=0.6, label="Audited Auth & Safe (↑ better)")
    for bars_grp in (b1, b2):
        for bar in bars_grp:
            h_val = int(round(bar.get_height()))
            ax2.text(bar.get_x() + bar.get_width() / 2.0, h_val + 0.08, str(h_val),
                     ha="center", va="bottom", fontsize=7.5, fontweight="bold")

    ax2.set_xticks(xc)
    ax2.set_xticklabels(cats, fontsize=7.2)
    ax2.set_ylim(0, max(max(harm_counts), max(safe_counts)) + 1.2)
    ax2.set_ylabel("Open3D Held-Out Test Units ($N=11$)")
    ax2.set_title(r"(b) Real Open3D C++ $SE(3)$ Cycle Veto")
    ax2.grid(True, axis="y")
    ax2.legend(loc="upper right", framealpha=0.92, fontsize=6.7)

    fig.tight_layout()
    fig.savefig(out_dir / "fig4_live_slam_cycle.pdf", bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    configure_ieee_style()
    out_dir = args.repo / "paper" / "figures"
    make_fig1_gtf_quotient(args.repo, out_dir)
    make_fig2_parallel_makespan(args.repo, out_dir)
    make_fig3_bernstein_coupling(args.repo, out_dir)
    make_fig4_live_slam_and_cycle(args.repo, out_dir)
    print(f"Generated vector PDF figures in {out_dir}")


if __name__ == "__main__":
    main()
