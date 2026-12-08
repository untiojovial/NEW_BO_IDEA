# Protocolo Congelado de BIFROST-BO (Antes de Abrir el Conjunto de Test)

**Fecha de congelación:** 8 de diciembre de 2026  
**Autoría y código base:** Basado en `axisforge_bo` (`AXISFORGE3D`), `prism` (`PRISM-BO`, OSF `osf.io/49v8u`) y `coupledharm` (`coupled-harm-bo`), con núcleo nuevo en `bifrost/` y demostraciones formales en Lean 4 (`formal/`).

## 1. Separación estricta Desarrollo / Test (Cero fuga de información)

1. **Conjunto de desarrollo (`dev`)**: Las 25 unidades de la Fase 3 de `PRISM-BO` (15 unidades `ORB-SLAM3` en KITTI + TUM RGB-D, 13 con referencia geométrica; y 10 unidades `Open3D` en TUM RGB-D, 9 con geometría definida). Todo el diseño de la pérdida `BA-GTF`, el certificado triangular en el cociente $SE(3)$ y el planificador paralelo `GP-p-Balance` se fijó exclusivamente mediante primeros principios matemáticos y diagnóstico sobre `dev`.
2. **Conjunto confirmatorio reservado (`test`)**: Las **33 unidades independientes de la Fase 4** (22 unidades `ORB-SLAM3`: 11 KITTI + 11 TUM, 16 con referencia; y 11 unidades `Open3D` en TUM). Ningún parámetro, peso o umbral de `bifrost/` se modifica tras ejecutar `test`.

## 2. Hipótesis y parámetros congelados

### Estudio A · Auditoría paralela exacta sobre los paneles sellados originales (58 unidades)
Se evalúa `GP-p-Balance` (`workers` $p \in \{1, 2, 4, 8\}$, $\rho_{\mathrm{cap}} = 1{,}25$, prioridad GP mediante `axisforge_bo.ExactGP` sobre los 2 átomos obligatorios) frente a `cuts`, `balance`, `rounds` y `random` (512 permutaciones) exactamente sobre los átomos sellados de `PRISM-BO`:
- **Invariante duro A0 (Exactitud)**: `0` discrepancias respecto a la decisión del panel completo de 50 ejecuciones en las 58 unidades.
- **Hipótesis primaria A1 (Latencia paralela wall-clock con $p=4$ trabajadores en test `ORB-SLAM3`, 22 unidades)**: `GP-p-Balance` elimina la pérdida severa de latencia de la regla secuencial `cuts` (`-45,4 %` en Fase 4), logrando una mejora pareada positiva en ahorro de tiempo wall-clock ($\Delta L_4 = L_4(\text{GP-p-Balance}) - L_4(\text{cuts}) > 0$ con IC BCa 95 % estrictamente positivo) y ahorro positivo frente al panel completo ($L_4(\text{GP-p-Balance}) > 0$).

### Estudio B · Reparación sin Ground Truth de Fontán & Civera (2024/2025) mediante `QM-BA-GTF` (33 unidades de test)
Con parámetros fijados en desarrollo (`bifrost/quotient_gtf.py`):
- Pérdida atómica acotada en $[0, 1000]$:
  $$\ell_{\mathrm{BA\text{-}GTF}} = \mathrm{round}\!\left(1000 \cdot \min\!\Big(1,\; 0{,}55\frac{\log(1+\mathrm{RMSE}/d_0)}{\log(1+10^4)} + 0{,}25\frac{\log(1+(B-4{,}5)_+/4{,}5)}{\log(1+10^3)} + 0{,}70(1-q)\Big)\right),$$
  con $d_0 = 0{,}50\text{ m}$ (KITTI) y $0{,}05\text{ m}$ (TUM).
- Puerta cociente pre-auditoría (solo con las 2 ejecuciones nominales obligatorias):
  - Colapso cinemático nominal si $q_{\mathrm{cand}} < 0{,}50$ o $B_{\mathrm{cand}} > \max(20,\; 3\max(B_{\mathrm{inc}}, 1))$.
  - Certificado triangular (`Prism.quotient_triangle_certificate`) activo si no hay colapso cinemático, $d_S(T_{\mathrm{cand},0}, T_{\mathrm{inc},0}) \le \eta$ ($\eta = 0{,}20\text{ m}$ KITTI, $0{,}010\text{ m}$ TUM ORB, $0{,}005\text{ m}$ TUM Open3D), $q_{\mathrm{cand}} \ge q_{\mathrm{inc}} - 0{,}05$ y $q_{\mathrm{cand}} \ge 0{,}85$, fijando $\varepsilon_{\mathrm{eff}} = 1050$; en caso contrario $\varepsilon_{\mathrm{eff}} = 55$, con tolerancia $h = 2$ sobre $n = 8$.
- **Métricas confirmatorias en `test`**:
  - **B1**: Tasa de falsas autorizaciones dañinas (`Autorizar ∧ Daño`) tanto en la ventana auditada como en la ventana de evaluación frente al proxy GTF registrado.
  - **B2**: Proporción de comparaciones inocuas autorizadas (reducción del ultraconservadurismo de GTF en `ORB-SLAM3`).
  - **B3**: Ahorro de CPU y ahorro de latencia paralela wall-clock para $p \in \{1, 2, 4, 8\}$ con `GP-p-Balance`.

### Estudio C · Optimización Bayesiana Multifidelidad 10D frente a Fontán & Civera (2024/2025) y Martínez-Cantín (2025) con Certificación de Acoplamiento `coupledharm`
En el banco de 10 hiperparámetros SLAM con meseta de sesgo rígido (*stiff-bias*) y acantilado de bifurcación (`bifrost/multifidelity_slam_bo.py`), presupuesto igualado $B = 16{,}0$ unidades de coste sobre 80 episodios independientes y estratos de Bernstein ($q = 8$, $n = 60$ tareas por estrato):
- Comparación de `BIFROST-BO` (`axisforge_bo`: `TaskArchive` + `ReplicatedNoiseGP` + `discrete_knowledge_gradient` + puerta `GP-p-Balance`) frente a:
  1. `FontanCivera-GTF-BO` (Fontán & Civera, arXiv:2412.01116, 2024/2025),
  2. `MALA-Acq-BO` (García-Barcos & Martínez-Cantín, *Entropy* 2025),
  3. `Local-BA-BO` (`axisforge_bo.BayesianOptimizer` monofidelidad),
  4. `Uncertified-Transfer-BO` (ablación sin puerta `GP-p-Balance`).
- Se reportan ATE verdadero final, tasa de daño ($\Delta\mathrm{ATE} > \eta$) en $\rho = 1$ (acoplado) y $\rho = 0$ (independiente) con `coupledharm.endpoint_report`, y la banda simultánea completa $h(\rho)$ en $\rho \in [0, 1]$ con `coupledharm.BernsteinBand`.
