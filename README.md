# BIFROST-BO (`NEW_BO_IDEA`)

**When Ground-Truth-Free Tuning Harms: Quotient-Metric Bifurcation Diagnostics, Multi-Fidelity Bayesian Optimization, and Parallel-Certified Transfer for Visual SLAM**

Repositorio completo de investigación (código Python construido sobre `axisforge_bo`, `prism` y `coupledharm`; demostraciones formales verificadas por máquina en **Lean 4.19.0** sin `sorry`; protocolo pre-test congelado por SHA-256; experimentos reproducibles sobre 58 secuencias KITTI / TUM RGB-D, ORB-SLAM3 C++ en vivo y Open3D C++; y manuscrito de 8 páginas en formato **IEEEtran** (objetivo: *IEEE Robotics and Automation Letters*) en `paper/main.pdf`).

---

## 1. Motivación científica y contribución principal

El ajuste de hiperparámetros sin *ground truth* (**GTF-ATE**, Fontán, Civera *et al.*, `arXiv:2412.01116`, 2024/2025) sustituye la trayectoria real desconocida $T^*$ por la sensibilidad de la trayectoria estimada ante ruido sintético de imagen bajo una hipótesis de linealidad de primer orden. Paralelamente, las auditorías secuenciales exactas bajo acoplamiento desconocido (`PRISM-BO`) ahorran tiempo de CPU en un solo hilo, pero pierden tiempo *wall-clock* en cuanto se dispone de $p \ge 2$ trabajadores paralelos (`-45,4 %` con $p = 4$ en `ORB-SLAM3 Test`).

**BIFROST-BO** demuestra formalmente y resuelve tres cuellos de botella estructurales:

1. **Diagnóstico formal y reparación en el cociente $SE(3)$ (`QM-BA-GTF`, `bifrost/quotient_gtf.py` + `formal/QuotientMetric.lean`):**
   - *Cancelación de sesgo (`Prism.gtf_bias_cancellation`)*: comparar ejecuciones perturbadas $T_\xi(\theta)$ únicamente contra la propia nominal $T_0(\theta)$ cancela idénticamente cualquier deriva sistemática determinista $b(\theta)$.
   - *Ceguera de techo (`Prism.cap_ceiling_blindness`)*: cualquier pérdida truncada en un tope $\tau_{\mathrm{cap}}$ autoriza divergencias arbitrariamente grandes cuando candidato e incumbente saturan el tope.
   - *Certificado triangular en el cociente $SE(3)$ (`Prism.quotient_triangle_certificate`, `Prism.quotient_bound_sharp`)*: sin ninguna hipótesis de linealidad ni *ground truth*, la discrepancia rígida de Kabsch entre nominales acota exactamente el daño geométrico verdadero:
     $$d_S(T_{\mathrm{cand}}, T^*) - d_S(T_{\mathrm{inc}}, T^*) \;\le\; d_S(T_{\mathrm{cand}}, T_{\mathrm{inc}}).$$
   - Cuando $d_S(T_{\mathrm{cand},0}, T_{\mathrm{inc},0}) > \eta$, la pérdida **`BA-GTF`** combina compresión logarítmica estricta en 4 órdenes de magnitud (`[0, 1000]`), invariantes cinemáticos de ráfaga en $\mathfrak{se}(3)$ y regresión GP heterocedástica log-$\chi^2$ (`axisforge_bo.ReplicatedNoiseGP`).

2. **Certificación primal-dual paralela guiada por GP (`GP-p-Balance`, `bifrost/parallel_prism.py` + `formal/ParallelBalance.lean`):**
   - Empaqueta hasta $p$ testigos especulativos por ola paralela fijando optimísticamente los vértices ya encolados (`Prism.optimistic_batch_witness`) bajo una guarda de coste $\rho_{\mathrm{cap}} \ge 1$ y desempate posterior con `axisforge_bo.ExactGP`.
   - Conserva **exactamente** la decisión del panel completo (`0 / 58` discrepancias), es **$2(h+1)$-competitivo al autorizar** (`Prism.p_balance_authorize`, óptimo determinista), **$2n\rho_{\mathrm{cap}}$-competitivo al refutar** (`Prism.p_balance_refute_ratio`) y reduce la profundidad de olas linealmente con el tamaño de lote (`Prism.p_balance_wave_bound`).

3. **Optimización Bayesiana Multifidelidad 10D con curvas de daño certificadas (`bifrost/multifidelity_slam_bo.py`):**
   - Integra `axisforge_bo.TaskArchive` (recuperación causal entre escenas), `axisforge_bo.ReplicatedNoiseGP` (cribado heterocedástico de acantilados de bifurcación), `axisforge_bo.discrete_knowledge_gradient` (valor de la información por unidad de coste en 3 fidelidades) y `GP-p-Balance`, auditado en todo el intervalo de acoplamiento $\rho \in [0, 1]$ mediante `coupledharm.BernsteinBand`.

---

## 2. Resumen de resultados confirmatorios (protocolo congelado SHA-256)

- **Estudio A (58 paneles SLAM sellados, `0` discrepancias):** En `ORB-SLAM3 Test` ($N = 22$), `GP-p-Balance` transforma la pérdida de latencia paralela *wall-clock* de `cuts` en $p = 4$ trabajadores (`-45,4 %`) en un ahorro neto positivo (**`+5,6 %`**, ganancia pareada **`+51,0 pp`**, IC BCa 95 % `[+43,1, +58,9]` pp), y en `Open3D Test` ($N = 11$) pasa de `-25,4 %` a **`+12,0 %`**.
- **Estudio B (`QM-BA-GTF` + `GP-p-Balance` en test reservado):** En `ORB-SLAM3 Test` ($N = 22$, certificado triangular activo en `15/22`), reduce las autorizaciones dañinas en la ventana auditada de `1/2` a **`0/2`**, aumenta las comparaciones inocuas autorizadas de `6/14` a **`13/14`** (`6/15` $\to$ **`12/15`** en la ventana de evaluación), duplica el ahorro de CPU (`12,3 %` $\to$ **`26,1 %`**) y alcanza **`+24,3 %`** de ahorro *wall-clock* con $p = 4$ trabajadores (**`+20,6 %`** en $p = 8$). Se reportan de forma transparente los casos frontera en odometría densa abierta (`Open3D Test`: `3/8` derivas suaves sin ráfaga en auditoría, subiendo inocuas autorizadas de `0/3` a `2/3` y de `1/5` a `4/5` en evaluación) y cambios bruscos de escena entre ventanas (`fr2_large_with_loop`).
- **Estudio C (80 tareas SLAM 10D, presupuesto $B = 16{,}0$, + 540 episodios estratificados de Bernstein):** `BIFROST-BO` logra el menor ATE verdadero normalizado (**`0,542`** frente a `0,867` de `FontanCivera-GTF-BO`, $86{,}2\,\%$ de victorias, $p = 2{,}84 \times 10^{-12}$; y `0,665` de `MALA-Acq-BO`, $71{,}2\,\%$ de victorias, $p = 1{,}24 \times 10^{-4}$), reduce la tasa de despliegues dañinos al **`3,8 %`** tanto en $\rho = 1$ como en $\rho = 0$ (frente a `38,8 %` / `35,0 %` en GTF-BO y `8,8 %` / `10,0 %` sin puerta `GP-p-Balance`) y queda certificado seguro ($\le 20\,\%$) en **todo $\rho \in [0, 1]$** por `coupledharm.BernsteinBand`.
- **Estudio D (ORB-SLAM3 C++ en vivo, 7 hiperparámetros, 6 secuencias TUM RGB-D reales, $B = 4{,}5$):** ajuste sin *ground truth* en los frames `[0, 240)` y evaluación fuera de muestra en `[300, 600)` contra el *motion capture*. `BIFROST-BO` consigue el menor ATE medio (**`1,32 cm`** frente a `1,44 cm` del default), **`0/6`** despliegues dañinos y **`0`** pérdidas de *tracking* (peor regresión `+0,16 cm`). `Fontán–Civera GTF-BO` y `MALA-BO` pierden el *tracking* en `freiburg1_rpy` (cobertura < 10 %, `1/6` dañinos, ATE medio `17,7 cm` con la penalización de fallo). **Límite honesto:** cuando no colapsa, GTF-BO es más agresivo y logra menor mediana (`1,19` frente a `1,26 cm`; mejora estricta en `3/6` frente a `2/6` secuencias). Con una sola semilla por secuencia, la contribución es de **seguridad en el peor caso**, no de dominancia uniforme en ATE.
- **Estudio E (Open3D C++, consistencia de ciclo $SE(3)$ ida–vuelta, 21 secuencias):** con umbrales teóricos sin parámetros ajustados ($\eta = 5$ mm, $2\eta = 10$ mm), el veto de ciclo reduce las autorizaciones dañinas en la ventana auditada de `Open3D Test` de `3/8` a **`1/8`**, mantiene `0/5` en `Open3D Dev` y expone un compromiso seguridad–potencia (`1/3` frente a `2/3` inocuas autorizadas en test).

---

## 3. Estructura del repositorio

```text
NEW_BO_IDEA/
├── bifrost/                     # Núcleo nuevo de BIFROST-BO (congelado por SHA-256)
│   ├── quotient_gtf.py          # Métrica cociente SE(3) Kabsch, ráfagas se(3), pérdida BA-GTF y GP heterocedástico
│   ├── parallel_prism.py        # Planificador paralelo exacto GP-p-Balance y simulador makespan LPT
│   ├── multifidelity_slam_bo.py # BO multifidelidad 10D (TaskArchive + ReplicatedNoiseGP + Discrete KG + MALA/GTF baselines)
│   └── cycle_consistency.py     # Métricas de ciclo SE(3) ida–vuelta y puerta de veto (Estudio E)
├── axisforge_bo/                # Librería base de Optimización Bayesiana del autor (ExactGP, ReplicatedNoiseGP, KG, Archive)
├── prism/                       # Primitivas exactas de grafos bipartitos cadena y auditoría secuencial
├── coupledharm/                 # Bandas simultáneas de Bernstein para curvas de daño bajo acoplamiento rho in [0, 1]
├── formal/                      # Demostraciones formales en Lean 4 (v4.19.0, cero sorry, -DwarningAsError=true)
│   ├── QuotientMetric.lean      # Certificado triangular SE(3), optimalidad, cancelación de sesgo y ceguera de techo
│   ├── ParallelBalance.lean     # Testigos especulativos por olas, 2(h+1)-autorización, 2n*rho_cap-refutación y cota de olas
│   ├── CycleConsistency.lean    # Cota inferior de histéresis de ciclo y detección de deriva suave
│   └── BifrostFormal.lean       # Verificación #guard_msgs in #print axioms de los teoremas principales
├── data/
│   └── slam_panels_summary.json.gz # Escalares derivados de 58 unidades KITTI/TUM (sin imágenes ni GT crudo CC BY-NC-SA)
├── experiments/                 # Estudios A–E, figuras vectoriales y generación de macros LaTeX
├── results/                     # Salidas JSON reproducibles (study_ab, study_c, study_d, study_e) y manifiesto SHA256SUMS
├── tests/                       # Suite pytest (paridad formal sobre 3.000 paneles aleatorios, invariancia SE(3), BO 10D, ciclo)
├── docs/
│   ├── PROTOCOL_FROZEN.md       # Protocolo pre-test congelado antes de evaluar las 33 unidades de Fase 4
│   ├── FROZEN_CODE.sha256       # Huellas SHA-256 del código y pruebas formales congeladas
│   ├── THEORY.md                # Monografía matemática completa
│   └── RESULTS_REPORT.md        # Informe confirmatorio detallado (positivos + límites negativos/frontera)
└── paper/
    ├── main.tex                 # Manuscrito IEEEtran / RA-L (cero cifras escritas a mano)
    ├── refs.bib                 # Bibliografía verificada
    ├── figures/                 # 4 figuras vectoriales PDF generadas desde results/*.json
    ├── generated/               # Macros y tablas LaTeX autogeneradas desde results/*.json
    └── main.pdf                 # Artículo compilado (8 páginas IEEEtran)
```

---

## 4. Reproducción completa paso a paso

### Requisitos
- Python $\ge 3.11$ (`numpy`, `scipy`, `pytest`; opcionales `[figures]` y `[live-slam]` para los Estudios D/E)
- Lean 4 `v4.19.0` vía `elan` (para verificar `formal/`)
- `texlive` + `latexmk` con `IEEEtran` (para recompilar `paper/main.pdf`)

```bash
# 1. Instalar el paquete en modo editable y verificar integridad pre-test SHA-256
pip install -e ".[test,figures]"
sha256sum -c docs/FROZEN_CODE.sha256

# 2. Ejecutar la suite de tests unitarios y de paridad formal (3.000 paneles + SE(3) + BO + ciclo)
pytest tests -v

# 3. Verificar todas las demostraciones formales en Lean 4 (cero sorry, -DwarningAsError=true)
lake --dir formal build

# 4. Reproducir los Estudios A, B y C
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 python -m experiments.run_slam_confirmation
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 python -m experiments.run_multifidelity_bo

# 5. (Opcional, C++ real) Estudios D y E: descargan TUM RGB-D + ORBvoc a /tmp/bifrost_live_slam
#    (nunca dentro del repositorio). Study D guarda checkpoints por secuencia y por método.
pip install -e ".[live-slam]"
python -m experiments.run_open3d_cycle_study
python -m experiments.run_live_orbslam3_bo --max-new-seqs 6

# 6. Regenerar macros, tablas y figuras, y recompilar el manuscrito
python -m experiments.generate_paper_macros
python -m experiments.generate_paper_figures
latexmk -cd -pdf -interaction=nonstopmode paper/main.tex
```

---

## 5. Licencia y cumplimiento de datos

Distribuido bajo **GNU GPL v3.0 o posterior** (`LICENSE`), compatible con `ORB-SLAM3` (GPLv3), `PRISM-BO`, `AXISFORGE3D` y `coupled-harm-bo` (véase `NOTICE`). Este repositorio **no** redistribuye secuencias de imágenes de KITTI ni trayectorias crudas de referencia sujetas a CC BY-NC-SA 3.0; `data/slam_panels_summary.json.gz` contiene exclusivamente estadísticos escalares derivados invariantes por $SE(3)$.
