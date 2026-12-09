# Informe Confirmatorio de Resultados — BIFROST-BO (`NEW_BO_IDEA`)

**Integridad pre-test verificada (`sha256sum -c docs/FROZEN_CODE.sha256`):** `OK` (12/12 ficheros de `bifrost/`, `formal/` y `docs/PROTOCOL_FROZEN.md` inalterados entre la congelación en desarrollo y la evaluación del conjunto reservado de test).  
**Discrepancias de exactitud algorítmica online vs. panel completo de 50 ejecuciones:** **`0 / 58`** unidades en todas las políticas exactas (`GP-p-Balance`, `cuts`, `balance`, `rounds`, `random`).

---

## 1. Estudio A · Auditoría Paralela Exacta (`GP-p-Balance`) sobre Paneles Sellados Originales

Se evalúa el ahorro de latencia paralela *wall-clock* frente al panel completo de 50 ejecuciones ($n = 8$ filas por brazo, $K = 3$ réplicas por fila + 2 ejecuciones nominales) sobre $p \in \{1, 2, 4, 8\}$ trabajadores paralelos usando planificación `LPT` sobre las réplicas obligatorias seguida de olas especulativas de `GP-p-Balance` ($\rho_{\mathrm{cap}} = 1{,}25$, prioridad posterior `axisforge_bo.ExactGP`):

| Estrato | Política | $p = 1$ | $p = 2$ | $p = 4$ | $p = 8$ | Ganancia pareada en $p = 4$ [IC BCa 95 %] |
|---|---|---:|---:|---:|---:|---:|
| **ORB-SLAM3 Test ($N = 22$)** | `seq-cuts` | `+12,3 %` | `-7,4 %` | `-45,4 %` | `-114,7 %` | — |
| | **`GP-p-Balance`** | **`+11,9 %`** | **`+9,0 %`** | **`+5,6 %`** | **`-1,8 %`** | **`+51,0 pp` [`+43,1`, `+58,9`]** |
| **Open3D RGB-D Test ($N = 11$)** | `seq-cuts` | `+17,5 %` | `+2,9 %` | `-25,4 %` | `-76,5 %` | — |
| | **`GP-p-Balance`** | **`+16,8 %`** | **`+15,0 %`** | **`+12,0 %`** | **`+5,2 %`** | **`+37,4 pp` [`+21,8`, `+53,4`]** |
| ORB-SLAM3 Dev ($N = 15$) | `seq-cuts` | `+13,1 %` | `-6,2 %` | `-43,2 %` | `-110,7 %` | — |
| | **`GP-p-Balance`** | **`+12,1 %`** | **`+10,4 %`** | **`+6,8 %`** | **`-2,9 %`** | **`+50,0 pp` [`+41,9`, `+57,4`]** |
| Open3D RGB-D Dev ($N = 10$) | `seq-cuts` | `+21,8 %` | `+11,6 %` | `-8,5 %` | `-44,6 %` | — |
| | **`GP-p-Balance`** | **`+21,8 %`** | **`+20,4 %`** | **`+19,2 %`** | **`+12,6 %`** | **`+27,7 pp` [`+12,7`, `+44,4`]** |

**Conclusión confirmatoria A1:** La hipótesis primaria A1 queda confirmada con holgura estadística: en `ORB-SLAM3 Test` ($N = 22$), `GP-p-Balance` revierte el colapso de latencia de la regla secuencial `cuts` (`-45,4 %` en $p = 4$) logrando `+5,6 %` de ahorro neto (cota inferior unilateral BCa 95 %: `+3,8 %`) y `+51,0` puntos porcentuales de ganancia pareada (`+113,0 pp` en $p = 8$).

---

## 2. Estudio B · Reparación sin Ground Truth de Fontán & Civera (2024/2025) mediante `QM-BA-GTF`

Comparación en desarrollo y test entre el proxy de estabilidad GTF truncado en $d_0$ y el criterio cociente-cinemático `QM-BA-GTF` (`Prism.quotient_triangle_certificate` + compresión logarítmica de 4 décadas + invariante de ráfaga $\mathfrak{se}(3)$) auditado con `GP-p-Balance` ($p = 4$):

| Estrato | Método | Ventana Auditada `[300, 600)`: `Aut ∧ Daño` | Ventana Auditada: `Aut ∧ Inocuo` | Ventana Evaluación `[600, 900)`: `Aut ∧ Daño` | Ventana Evaluación: `Aut ∧ Inocuo` | Ahorro CPU | Ahorro Wall-Clock ($p=4$) |
|---|---|---:|---:|---:|---:|---:|---:|
| **ORB-SLAM3 Test ($N=22$, 16 GT)** | Proxy GTF truncado | `1 / 2` | `6 / 14` | `1 / 1` | `6 / 15` | `12,3 %` | `-45,4 %` |
| | **`QM-BA-GTF + GP-p-Bal`** | **`0 / 2`** | **`13 / 14`** | **`1 / 1`** | **`12 / 15`** | **`26,1 %`** | **`+24,3 %`** |
| **Open3D Test ($N=11$, 11/10 GT)** | Proxy GTF truncado | `3 / 8` | `0 / 3` | `1 / 5` | `1 / 5` | `17,5 %` | `-25,4 %` |
| | **`QM-BA-GTF + GP-p-Bal`** | **`3 / 8`** | **`2 / 3`** | **`1 / 5`** | **`4 / 5`** | **`15,9 %`** | **`+12,5 %`** |
| ORB-SLAM3 Dev ($N=15$, 12 GT) | Proxy GTF truncado | `0 / 2` | `5 / 10` | `0 / 1` | `5 / 11` | `13,1 %` | `-43,2 %` |
| | **`QM-BA-GTF + GP-p-Bal`** | **`0 / 2`** | **`8 / 10`** | **`0 / 1`** | **`8 / 11`** | **`26,9 %`** | **`+24,6 %`** |
| Open3D Dev ($N=10$, 9 GT) | Proxy GTF truncado | `0 / 5` | `1 / 4` | `0 / 5` | `1 / 4` | `21,8 %` | `-8,5 %` |
| | **`QM-BA-GTF + GP-p-Bal`** | **`0 / 5`** | **`4 / 4`** | **`1 / 5`** | **`3 / 4`** | **`19,2 %`** | **`+15,9 %`** |

### Hallazgos positivos y límites negativos / de frontera (reportados con igual peso)
1. **Éxito completo en `ORB-SLAM3 Test`:** El certificado triangular en el cociente $SE(3)$ se activó en `15 / 22` secuencias usando únicamente las 2 ejecuciones nominales obligatorias. En la ventana auditada `[300, 600)`, eliminó las falsas autorizaciones dañinas (`1/2` $\to$ **`0/2`**) y **más que duplicó** las comparaciones inocuas autorizadas (`6/14` $\to$ **`13/14`**), duplicando además el ahorro de CPU (`12,3 %` $\to$ **`26,1 %`**, cota inferior BCa 95 % `22,0 %`) y elevando el ahorro de tiempo *wall-clock* a **`+24,3 %`** con $p = 4$ trabajadores (**`+20,6 %`** incluso con $p = 8$).
2. **Frontera 1 — Deriva suave sin cierre de bucle en odometría RGB-D densa (`Open3D Test`):** Mientras que en `Open3D Dev` `QM-BA-GTF` coincidió al 100 % con el oráculo geométrico en la ventana auditada (`0/5` dañinas y `4/4` inocuas frente a `1/4` del proxy GTF), en `Open3D Test` detectó inmediatamente 3 colapsos cinemáticos y aumentó las unidades inocuas autorizadas de `0/3` a **`2/3`** (auditoría) y de `1/5` a **`4/5`** (evaluación), manteniendo las dañinas en evaluación en `1/5`, pero dejó **`3/8`** falsas autorizaciones en la ventana auditada. La causa física es transparente: cuando $d_S(T_{\mathrm{cand},0}, T_{\mathrm{inc},0}) > \eta$ en odometría abierta sin *loop closure* ni *bundle adjustment* global, una deriva suave a velocidad constante no genera picos de ráfaga $\mathfrak{se}(3)$ ni caída de cobertura.
3. **Frontera 2 — No estacionariedad entre ventanas temporales (`fr2_large_with_loop`):** En la ventana futura no vista `[600, 900)` de `ORB-SLAM3 Test`, la secuencia `fr2_large_with_loop` sufre una pérdida brusca de textura al cambiar de estancia (donde el propio *ground truth* público presenta un hueco de 130 s), produciendo `1/1` evento dañino fuera de la ventana auditada. Esto confirma que ningún certificado estático sobre `[300, 600)` sustituye la re-auditoría continua ante cambios de escena.

---

## 3. Estudio C · Optimización Bayesiana Multifidelidad 10D y Curvas de Daño `coupledharm`

Sobre **80 tareas SLAM independientes de 10 hiperparámetros** con presupuesto igualado $B = 16{,}0$ unidades de coste (fidelidades $0{,}20$, $0{,}45$, $1{,}00$; archivo histórico causal `axisforge_bo.TaskArchive` de 12 escenas previas) y **9 estratos de Bernstein** ($q = 8, n = 60$ episodios por estrato = 540 comparaciones estratificadas adicionales):

| Optimizador | ATE Verdadero Normalizado [IC BCa 95 %] | Mejora Relativa $\Delta$ATE vs. Incumbente | Tasa de Daño ($\rho = 1$) | Tasa de Daño ($\rho = 0$) | Tasa de Victoria de `BIFROST-BO` ($p$ de Wilcoxon) |
|---|---:|---:|---:|---:|---:|
| `FontanCivera-GTF-BO` (arXiv:2412.01116) | `0,867` [`0,819`, `0,919`] | `-41,1 %` | `38,8 %` | `35,0 %` | **`86,2 %`** ($p = 2{,}84 \times 10^{-12}$) |
| `MALA-Acq-BO` (*Entropy* 2025) | `0,665` [`0,624`, `0,710`] | `-8,1 %` | `21,2 %` | `10,0 %` | **`71,2 %`** ($p = 1{,}24 \times 10^{-4}$) |
| `Local-BA-BO` (`AxisForgeBO` monofidelidad) | `0,891` [`0,842`, `0,946`] | `-45,2 %` | `42,5 %` | `40,0 %` | **`86,2 %`** ($p = 3{,}72 \times 10^{-12}$) |
| `Uncertified-Transfer-BO` (sin puerta `GP-p-Balance`) | `0,564` [`0,520`, `0,615`] | `+9,4 %` | `8,8 %` | `10,0 %` | `28,8 %` ($p = 0{,}173$; empates/óptimos compartidos) |
| **`BIFROST-BO` (Nuestro: MF-KG + `ReplicatedNoiseGP` + `GP-p-Bal`)** | **`0,542`** [**`0,505`**, **`0,584`**] | **`+13,6 %`** | **`3,8 %`** | **`3,8 %`** | — |

### Certificación simultánea en todo el espectro de acoplamiento $\rho \in [0, 1]$ (`coupledharm.BernsteinBand`, $\alpha = 0{,}20$, $\gamma = 0{,}05$)
- **`BIFROST-BO` vs. `Local-BA-BO`:** Tasas empíricas por estrato `[0,0 %, 1,7 %, 0,0 %, 0,0 %, 1,7 %, 1,7 %, 3,3 %, 1,7 %, 3,3 %]` $\implies$ **Certificado seguro en todo $\rho \in [0{,}000,\; 1{,}000]$** (cota superior simultánea 95 %: **`9,3 %`** en $\rho = 0$ y **`15,6 %`** en $\rho = 1$).
- **`FontanCivera-GTF-BO` vs. `Local-BA-BO`:** Intervalo aceptado restringido a `[0,008, 1,000]` (**falla la certificación al 20 % cerca de $\rho = 0$** con cota superior **`20,7 %`**, mientras que evaluar solo en $\rho = 1$ habría dado `18,2 % < 20 %`, ilustrando exactamente la necesidad de la curva completa de acoplamiento de `coupledharm`).
- **Sensibilidad al acoplamiento en `MALA-Acq-BO`:** Al pasar de semillas acopladas ($\rho = 1$) a semillas independientes ($\rho = 0$), la tasa de daño frente al incumbente cae de `21,2 %` a `10,0 %`, confirmando empíricamente que reportar un único régimen de acoplamiento distorsiona el riesgo real de transferencia/despliegue en más de un factor $2\times$.

---

## 4. Estudio D · ORB-SLAM3 C++ en vivo (BO 7D multifidelidad sobre 6 secuencias reales TUM RGB-D)

Protocolo: 7 parámetros YAML reales de `ORB-SLAM3` (`nFeatures`, `scaleFactor`, `nLevels`, `iniThFAST`, `minThFAST`, `Stereo.ThDepth`, `System.thFarPoints`); ajuste **sin ground truth** en los frames `[0, 240)` (fidelidades de 96 / 156 / 240 frames para `BIFROST-BO`); presupuesto igualado $B = 4{,}5$; evaluación fuera de muestra en `[300, 600)` (`[273, 573)` en `freiburg1_desk`, que tiene 573 frames) contra el *motion capture*. Daño = colapso de *tracking*, $\Delta$ATE $> \eta = 1$ cm o caída de cobertura $> 5$ pp. Un colapso (cobertura $< 50\,\%$) se penaliza con ATE = 100 cm. Una semilla por secuencia.

| Secuencia | Default | Fontán–Civera GTF-BO | MALA-BO | **BIFROST-BO** (puerta) |
|---|---:|---:|---:|---:|
| `fr1_xyz` | 1,08 | 1,25 | 1,08 | **1,06** (acepta) |
| `fr1_rpy` | 1,68 | **colapso (cob. 10 %)** | **colapso (cob. 6 %)** | **1,62** (acepta) |
| `fr1_desk` | 1,78 | **1,66** | 1,86 | 1,78 (rechaza → default) |
| `fr3_structure_texture_near` | 1,56 | 1,02 | **0,87** | 0,93 (acepta) |
| `fr3_structure_texture_far` | 1,46 | **1,14** | 1,20 | 1,26 (acepta) |
| `fr3_nostructure_texture_near_withloop` | 1,10 | **1,07** | 1,34 | 1,26 (acepta) |
| **Media (cm)** | 1,44 | 17,69 | 17,73 | **1,32** [IC BCa 95 % 1,09–1,58] |
| **Mediana (cm)** | 1,51 | **1,19** | 1,27 | 1,26 |
| **Dañinos / colapsos** | 0 / 0 | 1 / 1 | 1 / 1 | **0 / 0** |

### Hallazgos positivos y límites (con igual peso)
- **Positivo:** `BIFROST-BO` es el único optimizador sin ningún despliegue dañino ni pérdida de *tracking*; su peor regresión frente al default es `+0,16 cm` (dentro de $\eta$). Los dos métodos sin puerta colapsan en la secuencia de rotación rápida `fr1_rpy`.
- **Límite:** cuando no colapsan, los métodos sin puerta son más agresivos. GTF-BO tiene menor mediana (1,19 frente a 1,26 cm) y mejora estrictamente (> 1 mm) en 3/6 secuencias, frente a 2/6 de `BIFROST-BO`. En `fr3_nostructure_texture_near_withloop` la puerta acepta un retador ligeramente peor que el default (+0,16 cm, no dañino según $\eta$).
- **Potencia estadística:** 6 secuencias × 1 semilla no bastan para afirmar diferencias en el caso típico. La conclusión defendible es de **seguridad en el peor caso**, no de dominancia uniforme en ATE.

Reproducción: `python -m experiments.run_live_orbslam3_bo --max-new-seqs 6` (datos en `/tmp/bifrost_live_slam`, con checkpoints por secuencia y por método). Salida: `results/study_d_live_orbslam3_bo.json`.

---

## 5. Estudio E · Consistencia de ciclo $SE(3)$ ida–vuelta con Open3D C++ (21 secuencias)

Veto de segunda etapa, consultado de forma perezosa solo sobre las autorizaciones de `QM-BA-GTF`, con umbrales teóricos sin ajuste ($\Delta d_{\mathrm{hyst}} > \eta = 5$ mm o $\Delta e_{\mathrm{loop}} > 2\eta = 10$ mm) y *replays* hacia atrás reales (`599 → 300`) en `Open3D 0.20.0`.

| Fase | Método | Dañinos autorizados (auditoría) | Inocuos autorizados (auditoría) |
|---|---|---:|---:|
| Test ($N = 11$) | Capped GTF Proxy | 3/8 | 0/3 |
| | `QM-BA-GTF` (etapa 1) | 3/8 | 2/3 |
| | **`QM-BA-GTF` + ciclo $SE(3)$** | **1/8** | 1/3 |
| Dev ($N = 10$) | Capped GTF Proxy | 0/5 | 1/4 |
| | `QM-BA-GTF` (etapa 1) | 0/5 | 4/4 |
| | **`QM-BA-GTF` + ciclo $SE(3)$** | **0/5** | 3/4 |

- **Positivo:** reduce en dos tercios las falsas autorizaciones en test (3/8 → 1/8). Respaldado por `Prism.cycle_hysteresis_lower_bound` y `Prism.cycle_detects_smooth_drift` (Lean 4, sin `sorry`).
- **Límite:** compromiso seguridad–potencia explícito; se pierde una autorización inocua en test (2/3 → 1/3) y otra en dev (4/4 → 3/4).

Reproducción: `python -m experiments.run_open3d_cycle_study`. Salida: `results/study_e_open3d_cycle.json`.
