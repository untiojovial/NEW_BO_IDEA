# Verificación formal en Lean 4 de BIFROST-BO

Este directorio contiene las demostraciones verificadas por máquina en **Lean 4.19.0** (solo biblioteca estándar, `-DwarningAsError=true`, cero `sorry`, y auditoría explícita de axiomas en [`BifrostFormal.lean`](BifrostFormal.lean)) tanto del núcleo de certificación `PRISM` como de los **ocho nuevos teoremas** que fundamentan **BIFROST-BO**:

1. **Certificado triangular en el espacio cociente $SE(3)$ y fallos estructurales del tuning GTF** ([`QuotientMetric.lean`](QuotientMetric.lean)):
   - `Prism.quotient_triangle_certificate`: Para toda pseudométrica cociente $d_S$ invariante por alineamiento rígido y toda trayectoria verdadera desconocida $T^*$, observar $d_S(T_{\mathrm{cand}}, T_{\mathrm{inc}}) \le \eta$ certifica determinísticamente $d_S(T_{\mathrm{cand}}, T^*) \le d_S(T_{\mathrm{inc}}, T^*) + \eta$ sin necesidad de *ground truth* ni hipótesis de linealidad.
   - `Prism.quotient_bound_sharp`: La cota $d_S(T_{\mathrm{cand}}, T_{\mathrm{inc}})$ es exacta (alcanzada en $T^* = T_{\mathrm{inc}}$, sin axiomas adicionales).
   - `Prism.gtf_bias_cancellation`: En cualquier modelo aditivo $T(\theta, \xi) = T^* + \mathrm{bias}(\theta) + \mathrm{sens}(\theta, \xi)$ con $\mathrm{sens}(\theta, 0) = 0$ (marco linealizado de Fontán & Civera, 2024/2025), el residuo centrado en la nominal $T(\theta, \xi) - T(\theta, 0)$ cancela idénticamente $\mathrm{bias}(\theta)$, siendo ciego a derivas sistemáticas arbitrariamente grandes $M$.
   - `Prism.cap_ceiling_blindness`: Toda pérdida truncada en un tope `cap` evalúa como `Safe` ($\nu = 0 \le h$) cualquier panel donde ambos brazos alcancen o superen `cap`, autorizando incondicionalmente divergencias arbitrarias `cap + M`.

2. **Certificación primal-dual paralela y guiada por GP (`p-Balance` / `GP-p-Balance`)** ([`ParallelBalance.lean`](ParallelBalance.lean)):
   - `Prism.optimistic_batch_witness`: Todo testigo de refutación $W \subseteq U \setminus Q$ calculado fijando de forma optimista a `P.fav` los vértices $Q$ ya encolados en la oleada paralela actual sigue siendo un `BWitness` válido del estado real no revelado $(U, x)$.
   - `Prism.p_balance_authorize`: Para cualquier prioridad inducida por el posterior GP de `axisforge_bo`, cualquier número de trabajadores paralelos $p \ge 1$, cualquier factor $\rho_{\mathrm{cap}}$ y cualquier certificado verdadero $O$, el trabajo total gastado satisface $\mathrm{sp} \le 2(h+1)\,C^*$, alcanzando la cota inferior determinista del Teorema 9.
   - `Prism.p_balance_refute_ratio`: Con la salvaguarda de precio $\rho_{\mathrm{cap}} \ge 1$ frente al testigo base más barato, para toda refutación verdadera $B$ el trabajo gastado al refutar satisface $\mathrm{sp} \le 2 n \rho_{\mathrm{cap}}\,R^*$ (exactamente $2n R^*$ para $\rho_{\mathrm{cap}} = 1$), eliminando la explosión no acotada $M+1$ de `rounds` (`Prism.prop10e`).
   - `Prism.p_balance_wave_bound`: Si cada oleada paralela despacha al menos $b \ge 1$ consultas, el número de oleadas $w$ cumple $b \cdot w \le 2n$, reduciendo la profundidad secuencial por factor $b$.

## Compilación

```sh
cd formal
lake build
```
