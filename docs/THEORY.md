# Teoría Matemática de BIFROST-BO

Este documento recoge los resultados teóricos nuevos de **BIFROST-BO**, su relación exacta con los artículos recientes del ecosistema de la Universidad de Zaragoza —en especial **Fontán & Civera (2024/2025, *Look Ma, No Ground Truth!*)**, **García-Barcos & Martínez-Cantín (*Entropy* 2025)** y el benchmark de **Tardós & Montiel (*ORB-SLAM3*)**— y la correspondencia directa con las demostraciones verificadas por máquina en **Lean 4.19.0** ([`formal/`](../formal/README.md)).

---

## 1. Deconstrucción formal del ajuste sin *Ground Truth* (`GTF-ATE`)

En *Look Ma, No Ground Truth!* (arXiv:2412.01116, §3.3), Fontán, Civera et al. proponen evaluar y ajustar hiperparámetros $\theta$ de SfM y Visual SLAM sin trayectoria de referencia $T^*$ inyectando perturbaciones gaussianas de imagen $\xi \sim \mathcal{N}(0, \Delta\sigma^2 I)$ y comparando la trayectoria perturbada $T_\xi(\theta) = \mathcal{F}(I + \xi; \theta)$ con la ejecución nominal $T_0(\theta) = \mathcal{F}(I; \theta)$. Su argumento descansa en desarrollar $\mathcal{F}$ a primer orden:

$$T_\xi(\theta) - T_0(\theta) \approx J_\theta\,\xi, \qquad \mathbb{E}\big[\|T_\xi(\theta) - T_0(\theta)\|_2^2\big] \approx \Delta\sigma^2 \operatorname{tr}(J_\theta J_\theta^\top),$$

suponiendo que la sensibilidad $\operatorname{tr}(J_\theta J_\theta^\top)$ ordena las configuraciones $\theta$ igual que el error verdadero $\mathrm{ATE}(\theta) = d_S(T_0(\theta), T^*)$.

Demostramos dos teoremas estructurales de imposibilidad/ceguera de este estimador:

### Teorema 1b · Cancelación idéntica del sesgo sistemático (`Prism.gtf_bias_cancellation`)
Sea cualquier descomposición aditiva de primer orden $T(\theta, \xi) = T^* + \mathrm{bias}(\theta) + \mathrm{sens}(\theta, \xi)$ con $\mathrm{sens}(\theta, 0) = 0$. Entonces el residuo centrado en la propia nominal satisface:

$$T(\theta, \xi) - T(\theta, 0) \;=\; \mathrm{sens}(\theta, \xi),$$

**cancelando idénticamente el término de deriva sistemática $\mathrm{bias}(\theta)$**. En particular, para todo $M > 0$ arbitrariamente grande, una configuración rígida o sobre-podada $\theta_1$ (p. ej., umbral FAST alto, *culling* agresivo de *keyframes* o Jacobiano fotométrico degenerado) con $\mathrm{sens}(\theta_1, \xi) = \mathrm{sens}(\theta_0, \xi)$ y $\|\mathrm{bias}(\theta_1)\| = M$, $\|\mathrm{bias}(\theta_0)\| = 0$ produce **exactamente la misma pérdida `GTF-ATE`** que $\theta_0$ mientras introduce un daño geométrico verdadero igual a $M$.
* **Verificación en Lean 4:** `Prism.gtf_bias_cancellation` en [`formal/QuotientMetric.lean`](../formal/QuotientMetric.lean).

### Proposición 1a · Ceguera por saturación de techo (`Prism.cap_ceiling_blindness`)
Sea cualquier pérdida de estabilidad truncada $\phi_{\mathrm{cap}}(r) = \min(\mathrm{cap}, r)$ (como $\min(1, \mathrm{RMSE}/d_0)$). Si en un panel de tamaño $n$ tanto el brazo candidato como el local alcanzan el tope ($\mathrm{raw}_{\mathrm{cand}} = \mathrm{cap} + M$ con $M \ge 0$ arbitrario y $\mathrm{raw}_{\mathrm{inc}} = \mathrm{cap}$), entonces para todo margen $\varepsilon \ge 0$ y toda tolerancia $h \ge 0$ el grafo bipartito de daño no tiene ninguna arista ($\nu = 0 \le h$) y el panel **autoriza incondicionalmente** divergencias arbitrarias $M \to \infty$.
* **Verificación en Lean 4:** `Prism.cap_ceiling_blindness` en [`formal/QuotientMetric.lean`](../formal/QuotientMetric.lean). Explica de forma exacta las falsas autorizaciones de $+192\text{ m}$ (`Open3D`) y pérdida del $99{,}7\%$ de seguimiento (`ORB-SLAM3`) observadas cuando ambos brazos saturan $d_0$.

---

## 2. El Certificado Triangular en el Espacio Cociente $SE(3)$ y la Pérdida `BA-GTF`

### Lema 2.1 y Teorema 1 · Certificado triangular sin *Ground Truth* (`Prism.quotient_triangle_certificate`)
Sobre un soporte común de fotogramas $S$ ($|S| = L \ge 6$), el error de trayectoria tras alineamiento rígido de Kabsch sin escala ni reflexión,

$$d_S(X, Y) \;:=\; \min_{(R, t) \in SO(3) \ltimes \mathbb{R}^3} \frac{1}{\sqrt{L}} \big\| R X + t\mathbf{1}^\top - Y \big\|_F,$$

define una pseudométrica exacta invariante por la acción isométrica de $SE(3)$:
1. $d_S(X, X) = 0$ y $d_S(X, Y) = d_S(Y, X)$ (pues $g^{-1} \in SE(3)$ preserva la norma de Frobenius);
2. Para cualesquiera tres trayectorias $X, Y, Z \in \mathbb{R}^{3 \times L}$, si $g_1 \in SE(3)$ realiza $d_S(X, Y)$ y $g_2 \in SE(3)$ realiza $d_S(Y, Z)$, entonces $g_2 \circ g_1 \in SE(3)$ y
   $$d_S(X, Z) \;\le\; \frac{1}{\sqrt{L}}\|g_2(g_1 X) - Z\|_F \;\le\; \frac{1}{\sqrt{L}}\|g_2(g_1 X - Y)\|_F + \frac{1}{\sqrt{L}}\|g_2 Y - Z\|_F \;=\; d_S(X, Y) + d_S(Y, Z).$$

Aplicado a $X = T_{\mathrm{cand}}$, $Y = T_{\mathrm{inc}}$ y $Z = T^*$ (**desconocida**), obtenemos una cota superior **libre de distribución, sin hipótesis de linealidad y calculable únicamente con las dos trayectorias estimadas**:

$$\Delta\mathrm{ATE}(T_{\mathrm{cand}}, T_{\mathrm{inc}}; T^*) \;:=\; d_S(T_{\mathrm{cand}}, T^*) - d_S(T_{\mathrm{inc}}, T^*) \;\le\; d_S(T_{\mathrm{cand}}, T_{\mathrm{inc}}).$$

Además, esta cota es **óptima (aguda)**: tomando $T^* = T_{\mathrm{inc}}$ se alcanza la igualdad $\Delta\mathrm{ATE} = d_S(T_{\mathrm{cand}}, T_{\mathrm{inc}})$ (`Prism.quotient_bound_sharp`, demostrado sin ningún axioma en Lean 4).

**Consecuencia algorítmica inmediata:** Siempre que $d_S(T_{\mathrm{cand},0}, T_{\mathrm{inc},0}) \le \eta$ y la cobertura nominal no caiga, es **geométricamente imposible** que el candidato dañe el ATE nominal en más de $\eta$ en esa ventana. El panel perturbado solo necesita entonces auditar frente a bifurcaciones severas de pérdida de seguimiento ($\varepsilon_{\mathrm{tri}} = 1050$), evitando los falsos rechazos masivos (8 de 9 unidades inocuas rechazadas en `ORB-SLAM3`) del proxy GTF clásico.

### Pérdida `BA-GTF` acotada y estrictamente creciente en 4 órdenes de magnitud
Cuando $d_S(T_{\mathrm{cand},0}, T_{\mathrm{inc},0}) > \eta$, resolvemos la ambigüedad de signo combinando tres invariantes sin *ground truth* comprimidos logarítmicamente dentro del intervalo cerrado exacto $[0, 1000]$ requerido por `PRISM`:
1. **Sensibilidad log-comprimida sin saturación prematura**: $\frac{\log(1 + \mathrm{RMSE}(T_\xi, T_0)/d_0)}{\log(1 + 10^4)}$, lineal cerca de $0$ pero estrictamente creciente hasta $10^4 d_0$ ($500\text{ m}$ en TUM, $5\text{ km}$ en KITTI).
2. **Energía de ráfaga cinemática en $\mathfrak{se}(3)$**: $B(T) = Q_{0.99}(\|\Delta p_t\|/\Delta\tau_t)/\mathrm{mediana}(\|\Delta p_t\|/\Delta\tau_t)$ por encima del umbral suave $\tau_B = 4{,}5$, que detecta saltos no físicos y explosiones de deriva compartidas por nominal y perturbada (no cancelables por $T_\xi - T_0$).
3. **Penalización reforzada de pérdida de soporte común** $0{,}70\,(1 - q_{\mathrm{common}})$ y filtro heteroscedástico de bifurcación mediante `axisforge_bo.ReplicatedNoiseGP` (regresión GP sobre varianzas muestrales $\log s^2$ corregidas de sesgo $\log\chi^2$ vía $\psi(\nu/2)$ y varianza trigamma $\psi_1(\nu/2)$).

---

## 3. Certificación Primal-Dual Paralela y Guiada por GP (`GP-p-Balance`)

En `PRISM-BO`, la regla secuencial `cuts` ahorraba un $12{,}3\%$ de CPU pero **perdía tiempo real (makespan)** en cuanto existían $p \ge 2$ trabajadores paralelos (`-7,4 %` con $p=2$, `-45,4 %` con $p=4$, `-114,7 %` con $p=8$), mientras que comprar el certificado optimista completo en paralelo (`rounds`) tenía **razón competitiva infinita al refutar** (`Prism.prop10e`: gasta $M+1$ frente a $R^*=1$).

Introducimos **`GP-p-Balance`** ([`bifrost/parallel_prism.py`](../bifrost/parallel_prism.py), formalizado como `WaveRun` en [`formal/ParallelBalance.lean`](../formal/ParallelBalance.lean)):

1. **Empaquetado especulativo válido de testigos (`Prism.optimistic_batch_witness`)**: En un estado pendiente $U$, sea $W_1$ el testigo de refutación más barato por precio original ($c(W_1) \le R^*$). Tras reducir saldos en $W_1$ y encolar en el lote paralelo $Q \subseteq U$ los vértices cuyo saldo llega a cero, mientras $|Q| < p$ buscamos un nuevo testigo $W_k \subseteq U \setminus Q$ fijando temporalmente $Q$ a sus extremos favorables `P.fav`. Demostramos en Lean 4 (`optimistic_batch_witness`, usando únicamente `propext`) que **todo testigo $W_k$ así obtenido es un `BWitness` genuino del estado real no revelado $(U, x)$**.
2. **Salvaguarda bilateral de refutación (`Prism.p_balance_refute_ratio`)**: Solo se admite $W_k$ en la misma oleada paralela si $c(W_k) \le \rho_{\mathrm{cap}}\,c(W_1)$ ($\rho_{\mathrm{cap}} \ge 1$). Si no existe tal $W_k$ (bien porque $Q$ en valores favorables ya certifica el panel, bien porque supera el tope), la oleada $Q$ se despacha inmediatamente en paralelo a los $p$ trabajadores.
3. **Priorización *Learning-Augmented* con `axisforge_bo.ExactGP` (`Prism.p_balance_authorize`)**: Dentro de cada testigo, los empates de saldo cero se ordenan según la probabilidad posterior del GP (`gp_witness_priority`) de cruzar la frontera de decisión. Como `WaveRun` en Lean 4 permite despachar **cualquier** subconjunto libre de duplicados $Q \subseteq U$ con $r_v = c_v$, la guía bayesiana mejora el caso medio sin alterar jamás las cotas deterministas de peor caso:
   - **Al autorizar (`Prism.p_balance_authorize`):** $\mathrm{sp} \le 2(h+1)\,C^*(x, h)$ (óptima por el Teorema 9).
   - **Al refutar (`Prism.p_balance_refute_ratio`):** $\mathrm{sp} \le 2 n \rho_{\mathrm{cap}}\,R^*(x, h)$ ($2n R^*$ para $\rho_{\mathrm{cap}}=1$).
   - **Profundidad en oleadas (`Prism.p_balance_wave_bound`):** Si cada oleada despacha al menos $b$ consultas, el número de oleadas paralelas $w$ cumple $b \cdot w \le 2n$.

---

## 4. Consistencia de Ciclo Ida–Vuelta en $SE(3)$ para Odometría Densa Abierta

Cuando $d_S(T_{\mathrm{cand},0}, T_{\mathrm{inc},0}) > \eta$ en odometría visual/RGB-D pura sin cierre de bucle ni *bundle adjustment* global (p. ej. `Open3D` RGB-D frame-a-frame), una configuración puede acumular una deriva suave a velocidad constante que no provoca picos de velocidad instantánea en $\mathfrak{se}(3)$ ni pérdida de cobertura.

Resolvemos esta frontera con **cero *ground truth*** añadiendo un segundo nivel perezoso (*Stage 2*) que ejecuta únicamente **2 replays nominales hacia atrás** ($599 \to 300$) sobre las unidades tentativamente autorizadas por `QM-BA-GTF` con $d_S(T_{\mathrm{cand},0}, T_{\mathrm{inc},0}) > \eta$:

1. **Cota inferior sin *Ground Truth* por histéresis ida–vuelta (`Prism.cycle_hysteresis_lower_bound` en [`formal/CycleConsistency.lean`](../formal/CycleConsistency.lean)):**  
   Sea $T_{\mathrm{fwd}}(\theta)$ la trayectoria nominal hacia delante y $T_{\mathrm{bwd}}^{\mathrm{rev}}(\theta)$ la trayectoria nominal integrada hacia atrás y reindexada por fotograma global. En cualquier pseudométrica cociente $d_S$, para toda trayectoria real desconocida $T^*$:
   $$d_S\!\big(T_{\mathrm{fwd}}(\theta),\, T_{\mathrm{bwd}}^{\mathrm{rev}}(\theta)\big) \;\le\; d_S\!\big(T_{\mathrm{fwd}}(\theta), T^*\big) + d_S\!\big(T_{\mathrm{bwd}}^{\mathrm{rev}}(\theta), T^*\big).$$
   Por tanto, observar $d_S(T_{\mathrm{fwd}}, T_{\mathrm{bwd}}^{\mathrm{rev}}) \ge 2\delta$ **certifica matemáticamente sin *ground truth*** que al menos una de las dos integraciones nominales comete un error geométrico verdadero $\mathrm{ATE} \ge \delta$.

2. **Visibilidad de derivas suaves invisibles para `GTF-ATE` (`Prism.cycle_detects_smooth_drift` en [`formal/CycleConsistency.lean`](../formal/CycleConsistency.lean)):**  
   Bajo un sesgo direccional/escala suave $b(\theta)$ donde la integración directa acumula $\Delta^* + b(\theta) + \mathrm{sens}(\xi)$ y la integración inversa reindexada acumula $\Delta^* - b(\theta)$, el residuo `GTF-ATE` centrado en la nominal cancela $b(\theta)$ a `0`, mientras que el residuo de ciclo ida–vuelta vale exactamente $2\,b(\theta) = 2M$. En `Open3D Test` ($N = 11$, `Open3D 0.20.0` C++ real), esta puerta sin parámetros ajustados ($\Delta d_{\mathrm{hyst}} > \eta$ o $\Delta e_{\mathrm{loop}} > 2\eta$) reduce las falsas autorizaciones en la ventana auditada de `3/8` a **`1/8`**.
