# Paquete Listo para Subir a IEEE RA-L (PaperPlaza · Doble Ciego)

Portal de envío oficial: **https://ras.papercept.net/journals/ral**

## 1. Archivos generados en `paper/ral_submission/`
- **`main_ral_double_blind.pdf`** (**8 páginas**, tamaño **US Letter**, clase oficial RAS `ieeeconf.cls`, PDF 1.4, $< 0.6\text{ MB}$, 100 % fuentes incrustadas, 0 marcadores/bookmarks PDF, **0 rastros de identidad en texto y metadatos binarios**): **Este es el PDF exacto que debes subir a PaperPlaza.**
- **`ABSTRACT_PAPERPLAZA_1200CHARS.txt`** (`1.192` caracteres ASCII planos, sin macros TeX ni HTML): Listo para copiar y pegar directamente en el cuadro *Abstract* de PaperPlaza (límite estricto: `1.200` caracteres).
- **`main_ral_double_blind.tex`**, **`refs_blind.bib`**, **`table_study_c_blind.tex`**, **`ieeeconf.cls`**: Fuentes LaTeX completas de la versión doble ciego.

---

## 2. Campos exactos para copiar y pegar en PaperPlaza

### Paper Type
`Regular Paper` (IEEE Robotics and Automation Letters)

### Title
```text
When Ground-Truth-Free Tuning Harms: Quotient-Metric Bifurcation Diagnostics, Multi-Fidelity Bayesian Optimization, and Parallel-Certified Transfer for Visual SLAM
```

### Keywords (seleccionar en este orden en PaperPlaza)
1. *(Desplegable oficial RA-L #1)*: **`SLAM`**
2. *(Desplegable oficial RA-L #2)*: **`Optimization and Optimal Control`** *(o `Localization`)*
3. *(Libre #3)*: **`Bayesian Optimization`**
4. *(Libre #4)*: **`Ground-Truth-Free Evaluation`**
5. *(Libre #5)*: **`Formal Verification`**

### Human Subjects or Animals
- *Did this research involve either human subjects or animals?* $\rightarrow$ **`No`**

### Cover Note to the Editor (solo visible para el Editor, NO para los revisores)
```text
Dear Editor-in-Chief and Associate Editor,

We submit our manuscript "When Ground-Truth-Free Tuning Harms: Quotient-Metric Bifurcation Diagnostics, Multi-Fidelity Bayesian Optimization, and Parallel-Certified Transfer for Visual SLAM" for consideration as a Regular Paper in IEEE Robotics and Automation Letters (RA-L).

Summary of contribution and fit to RA-L:
1. We prove in Lean 4 two structural failure modes of perturbation-based ground-truth-free (GTF) VSLAM tuning (bias cancellation and cap ceiling blindness) and derive an assumption-free SE(3)-quotient triangle certificate paired with a four-decade log-compressed bifurcation-aware loss (QM-BA-GTF) and a zero-parameter forward-backward SE(3) cycle veto for loop-free RGB-D odometry.
2. We introduce GP-p-Balance, a learning-augmented parallel primal-dual replay audit policy proven 2(h+1)-competitive for authorization and 2n*rho_cap-competitive for refutation in Lean 4 (zero sorry), converting sequential early stopping's 4-worker wall-clock loss (-45.4%) on held-out ORB-SLAM3 test sequences into a +24.3% parallel speedup with 0/58 full-panel decision discrepancies.
3. We validate the complete multi-fidelity heteroscedastic Bayesian optimization framework (BIFROST-BO) across 58 frozen KITTI/TUM replay panels, 21 real C++ Open3D cycle-consistency replays, a 10D Bernstein-certified BO benchmark, and live closed-loop C++ ORB-SLAM3 7-hyperparameter tuning on 6 real TUM RGB-D video sequences (0/6 tracking collapses vs. 1/6 each for ungated GTF-BO and MALA-BO).

Disclosure of related prior work (anonymized as [8] and [14] in the manuscript to preserve double-anonymous review):
- Reference [8] corresponds to our prior preregistered protocol on sequential single-thread early stopping (PRISM-BO, OSF https://osf.io/49v8u; and prospective reference-based 30-pair EuRoC/TUM protocol v3, OSF https://osf.io/zu6g3). Unlike PRISM-BO (which evaluates sequential `cuts` over a fixed discrete set of configurations or with reference-based losses), the present manuscript introduces ground-truth-free quotient-metric and cycle-consistency diagnostics (QM-BA-GTF), the parallel GP-p-Balance scheduler, 10 new Lean 4 theorems, and continuous 7D/10D multi-fidelity Bayesian optimization.
- Reference [14] corresponds to our separate statistical methodology manuscript on Bernstein coupling-harm bands for comparing generic adaptive optimizers (currently under review at a machine learning journal), which is applied here solely as an evaluation metric in Study C.

Neither this manuscript nor any substantially similar content is under consideration elsewhere. We confirm agreement with RA-L page-length policies (8 pages total, including 2 extra pages).

Sincerely,
Eduardo Pérez González
```

---

## 3. Si quieres añadir enlace anónimo al código (opcional)
Si deseas incluir un enlace clicable al repositorio durante la revisión sin revelar tu usuario de GitHub (`untiojovial`):
1. Entra en **https://anonymous.4open.science/**, conecta `untiojovial/NEW_BO_IDEA` y marca ocultar `NOTICE`, `README.md` (o términos `Eduardo Pérez González` / `untiojovial`) y `paper/main.pdf` (la versión con nombre).
2. Sustituye la nota al pie `\thanks{...}` de `main_ral_double_blind.tex` con la URL `https://anonymous.4open.science/r/...` generada y ejecuta:
   ```bash
   latexmk -cd -pdf -interaction=nonstopmode paper/ral_submission/main_ral_double_blind.tex
   ```
