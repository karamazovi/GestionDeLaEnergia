# Plan Experimental — H1
## Comparación estadística de NSGA-II, NSGA-III, MOEA/D y MOPSO para EMS multiobjetivo en microrredes DC con 4 funciones objetivo

**Investigador:** Jose Mena Palomeque  
**Institución:** IU Digital de Antioquia  
**Fecha:** 2026-06-25  
**Revista objetivo:** *Energies* (MDPI, Q3) → *Journal of Energy Storage* (Elsevier, Q1)

---

## 1. Declaración del problema

### 1.1 Pregunta de investigación

¿Existen diferencias estadísticamente significativas en la calidad del frente de Pareto (hipervolumen, IGD, espaciado) obtenido por NSGA-II, NSGA-III, MOEA/D y MOPSO al resolver el problema de despacho óptimo de baterías en microrredes DC con cuatro funciones objetivo simultáneas (costo operativo, pérdidas de red, emisiones CO₂ y costo de degradación de baterías), y varía esta jerarquía entre contextos urbano-interconectado (Medellín) y rural-autónomo (Capurganá)?

### 1.2 Variables de decisión

```
X ∈ ℝ^(n_bat × 24)  donde n_bat = 3

X[b, t] = P_B_b(t)   [kW],   b ∈ {0,1,2},  t ∈ {0,...,23}
```

**Convención de signo:** P_B > 0 → descarga (batería inyecta potencia); P_B < 0 → carga (batería absorbe potencia).

**Límites por batería (Medellín y Capurganá son idénticos en estructura):**

| Batería | Tipo | P_rated [kW] | Cap [kWh] | SoC_min | SoC_max |
|---------|------|:------------:|:---------:|:-------:|:-------:|
| b=0 | C | 2 000 | 10 000 | 0.10 | 0.90 |
| b=1 | A | 1 000 |  4 000 | 0.10 | 0.90 |
| b=2 | B | 1 500 |  6 000 | 0.10 | 0.90 |

**Dimensión:** n_var = 3 × 24 = **72 variables de decisión continuas**.

### 1.3 Funciones objetivo

Todas se minimizan. El vector objetivo es:

```
F(X) = [OF1(X), OF2(X), OF3(X), OF4(X)]^T
```

#### OF1 — Costo operativo diario [USD/día]

```
OF1 = Σ_t { C_e(t) · max[0, P_CG(t)] 
           + C_pv   · Σ_pv  P_PV(pv, t) 
           + C_bat  · Σ_b   |P_B(b, t)| }   · Δt

donde:
  C_e(t) = C_energy_usd_kwh × COST_PROFILE_PU[t]  (variable en Medellín; constante en Capurganá)
  C_pv   = C_maint_pv_usd_kwh
  C_bat  = C_maint_bat_usd_kwh
  Δt     = 1 h
```

- **Medellín:** C_energy = 0.1302 USD/kWh (tarifas EPM/XM), C_bat = 0.2913 USD/kWh
- **Capurganá:** C_energy = 0.2913 USD/kWh (costo diésel fijo), COST_PROFILE_PU = 1.0 constante

#### OF2 — Pérdidas resistivas diarias [kWh/día]

```
OF2 = Σ_t P_loss(t)      donde P_loss(t) = Σ_{ij∈E} R_ij · I_ij²(t)
```

Calculadas mediante flujo de potencia DC por barrido atrás-adelante (BFS).

#### OF3 — Emisiones CO₂ diarias [kg CO₂/día]

```
OF3 = Σ_t { κ · max[0, P_CG(t)] }

donde:
  κ = 0.1644 kg CO₂/kWh  (Medellín — red colombiana XM)
  κ = 0.2671 kg CO₂/kWh  (Capurganá — generador diésel IPSE)
```

#### OF4 — Costo de degradación diario [USD/día]

```
OF4 = Σ_b { Miner-Rainflow(SoC_b(t), C_rep) }

Regla de Miner + conteo rainflow ASTM E1049:
  OF4_b = Σ_ciclos_k { (DoD_k / DoD_ref) / N_vida } · C_rep
  
donde: DoD_ref = 0.8, N_vida = 2000, C_rep = 500 000 USD/pack
```

Implementado en `ems_phd/battery.py:degradation_cost()`.

### 1.4 Balance de potencia (restricción de igualdad)

```
P_CG(t) = P_demand(t) + P_loss(t) - P_PV(t) - Σ_b P_B(b,t)   ∀t
```

- **Medellín:** P_CG puede ser positivo (compra) o negativo (venta). Sin límite de exportación (simplificación).
- **Capurganá:** P_diesel(t) = max[0, P_CG(t)] ≥ 0. Excedente PV curtailed.

### 1.5 Restricciones de operación

```
SoC_min ≤ SoC_b(t) ≤ SoC_max   ∀b, ∀t    → manejado por reparación (clipping)
V_min   ≤ V_i(t)   ≤ V_max     ∀i, ∀t    → penalización cuadrática
|I_ij(t)| ≤ I_ij_max           ∀ij, ∀t   → penalización cuadrática

V_min = 0.9 pu, V_max = 1.1 pu
```

---

## 2. Diseño experimental

### 2.1 Matriz de experimentos

| Experimento | Propósito | Algoritmos | Redes | Runs |
|-------------|-----------|:----------:|:-----:|:----:|
| **E0** | Calibración de parámetros | NSGA-II | MED | 5 |
| **E1** | Exploración piloto | Los 4 | MED + CAP | 5 |
| **E2** | Experimento principal estadístico | Los 4 | MED + CAP | **30** |
| **E3** | Análisis de convergencia | Los 4 | MED + CAP | 10 |
| **E4** | Sensibilidad: tamaño de población | NSGA-II | MED | 5 |
| **E5** | Validación cruzada MATLAB | NSGA-II | MED + CAP | 10 |

**Total evaluaciones función objetivo:** ~480,000 (estimado)

### 2.2 Parámetros de los algoritmos

#### NSGA-II (Deb et al., IEEE TEC 2002)
```yaml
pop_size:     100
n_gen:        200
crossover:    SBX  (eta_c=20, prob=0.9)
mutation:     PolynomialMutation (eta_m=20, prob=1/n_var=1/72)
selection:    TournamentSelection (pressure=2)
eliminar_dups: True
```

#### NSGA-III (Deb & Jain, IEEE TEC 2014)
```yaml
ref_dirs:     Das-Dennis, n_partitions=6  →  84 puntos de referencia en ℝ⁴
pop_size:     84  (ajustado al número de ref. points)
n_gen:        200
crossover:    SBX  (eta_c=30, prob=1.0)   # NSGA-III usa parámetros más agresivos
mutation:     PolynomialMutation (eta_m=20, prob=1/n_var)
```

#### MOEA/D (Zhang & Li, IEEE TEC 2007)
```yaml
ref_dirs:     Das-Dennis, n_partitions=6  →  84 vectores de peso
decomp:       Tchebycheff   # alternativa: PBI (penalty=5.0)
pop_size:     84
n_gen:        200
n_neighbors:  15  (T = 15% de pop_size)
prob_neighbor: 0.9  (δ: prob de seleccionar de la vecindad)
crossover:    DifferentialEvolution (CR=1.0, F=0.5)
```

#### MOPSO — implementación propia (Coello et al., IEEE TEC 2004)
```yaml
pop_size:     100
n_gen:        200  (→ iterations en PSO)
archive_size: 100
w:            0.4   (inercia)
c1:           2.0   (cognitivo)
c2:           2.0   (social)
hypercube_div: 10   (divisiones por dimensión en hypercuboid)
mutation_prob: 1/n_var
```

### 2.3 Condición inicial

Todas las ejecuciones:
- `SoC_init = 0.50` para todas las baterías
- Semilla aleatoria reproducible: seeds[run_i] = run_i × 42 + 7
- La semilla se aplica a numpy y pymoo antes de cada run

### 2.4 Condición de parada

- Criterio primario: alcanzar `n_gen = 200` generaciones
- No se usa criterio de convergencia automática (para garantizar n_gen uniforme entre algoritmos)
- El análisis de convergencia se realiza a posteriori sobre las curvas HV vs. generación

---

## 3. Métricas de calidad del frente de Pareto

Ver `docs/metricas_convergencia.md` para las fórmulas matemáticas completas.

| Indicador | Sigla | Mejor | Mide |
|-----------|-------|:-----:|------|
| Hypervolume | HV | Mayor | Convergencia + diversidad |
| Inverted Generational Distance | IGD | Menor | Convergencia + diversidad |
| IGD Plus | IGD+ | Menor | IGD con respeto a dominancia |
| Generational Distance | GD | Menor | Convergencia pura |
| Spacing | SP | Menor | Distribución uniforme |

**Frente de referencia:** Frente de Pareto acumulado de todas las ejecuciones de todos los algoritmos (aproximación al Pareto verdadero).

**Normalización:** Antes de calcular HV e IGD, los objetivos se normalizan a [0,1] usando:
```
F_norm[k] = (F[k] - ideal[k]) / (nadir[k] - ideal[k])
```
donde ideal y nadir se obtienen del frente de referencia acumulado.

**Punto de referencia para HV:**
```
r = [1.1, 1.1, 1.1, 1.1]  (en espacio normalizado)
```

---

## 4. Protocolo de validación cruzada MATLAB

Ver `matlab/run_convergence.m` y `docs/protocolo_estadistico.md`.

**Objetivo:** Verificar que la implementación Python (pymoo) produce resultados consistentes con MATLAB (gamultiobj = NSGA-II).

**Criterio de aceptación:**
- Diferencia en HV final normalizado entre Python-NSGA-II y MATLAB-gamultiobj < **2%**
- Los frentes de Pareto finales tienen al menos 60% de soluciones mutuamente no dominadas

**Protocolo:**
1. Ejecutar NSGA-II en Python (pymoo) con seed fija: 10 runs × 2 redes
2. Ejecutar NSGA-II en MATLAB (gamultiobj) con las mismas seeds: 10 runs × 2 redes
3. Calcular HV normalizado en ambos → comparar con test de Wilcoxon
4. Exportar frentes finales a CSV y comparar visualmente

---

## 5. Análisis de convergencia

### 5.1 Curvas HV vs. generación

Para cada algoritmo × red × run:
1. Calcular HV normalizado del frente acumulado en cada generación (frecuencia: cada 5 gen)
2. Almacenar en `results/convergence_{algo}_{network}_{run}.csv`
3. Visualizar como media ± std sobre los 10 runs de E3

### 5.2 Generación de convergencia (T_conv)

Definición: primera generación donde el HV alcanza el 95% del HV final.

```python
T_conv = min{g : HV(g) ≥ 0.95 × HV(200)}
```

### 5.3 Tasa de mejora (RI)

```
RI(g) = [HV(g) - HV(g-5)] / HV(g-5) × 100%    (cada 5 generaciones)
```

**Criterio de estancamiento:** RI < 0.1% en las últimas 20 generaciones.

### 5.4 Diversidad del frente

Para cada generación g:
- Spacing (SP): uniformidad de distribución
- Número de soluciones no dominadas (|PF|)
- Extensión del frente (Δ): rango de cada objetivo en el frente

---

## 6. Estructura de archivos de resultados

```
H1_comparacion_multiobjetivo/results/
├── raw/
│   ├── {algo}_{network}_run{i:02d}_pareto.csv    # Frente Pareto final (F_raw)
│   ├── {algo}_{network}_run{i:02d}_X.csv         # Variables de decisión
│   └── {algo}_{network}_run{i:02d}_metrics.csv   # HV, IGD, GD, SP por run
├── convergence/
│   └── {algo}_{network}_run{i:02d}_hv_curve.csv  # HV por generación
├── statistical/
│   ├── summary_hv.csv                             # Media, std, CV, IC95% de HV
│   ├── friedman_test.csv                          # Test Friedman por red
│   ├── wilcoxon_pairwise.csv                      # Tests Wilcoxon pareados
│   └── vargha_delaney.csv                         # Tamaño del efecto Â
└── matlab_validation/
    ├── matlab_nsga2_{network}_run{i:02d}_pareto.csv
    └── crossvalidation_report.csv
```

---

## 7. Herramientas computacionales

| Herramienta | Versión recomendada | Uso |
|-------------|:-------------------:|-----|
| Python | 3.11+ | Experimentos principales |
| pymoo | 0.6.1+ | NSGA-II, NSGA-III, MOEA/D |
| numpy | 1.24+ | Álgebra lineal |
| scipy | 1.11+ | Tests estadísticos |
| matplotlib | 3.7+ | Visualización |
| rainflow | 3.2+ | Conteo de ciclos (OF4) |
| MATLAB | R2023a+ | Validación cruzada |
| Global Opt. Toolbox | R2023a | gamultiobj (NSGA-II MATLAB) |

**Instalación rápida:**
```bash
pip install pymoo numpy scipy matplotlib rainflow pandas
```

---

## 8. Entregables del artículo H1

| Figura/Tabla | Contenido | Generada por |
|-------------|-----------|:------------:|
| Fig. 1 | Topologías redes Medellín y Capurganá | Existente (tesis) |
| Fig. 2 | Perfiles PV y demanda 24h | Existente |
| Fig. 3 | Curvas HV vs. generación (convergencia) | `run_experiments.py` |
| Fig. 4 | Box plots HV × algoritmo × red | `statistical_tests.py` |
| Fig. 5 | Frentes de Pareto proyectados en pares de objetivos | `run_experiments.py` |
| Fig. 6 | Spider/radar de la mejor solución compromiso | Custom |
| Fig. 7 | Perfiles de potencia de baterías (mejor sol.) | `run_experiments.py` |
| Table 1 | Comparación bibliográfica (Estado del arte) | Manual |
| Table 2 | Parámetros de los algoritmos | Este doc |
| Table 3 | Estadísticas descriptivas HV, IGD, SP (30 runs) | `statistical_tests.py` |
| Table 4 | Test Friedman + Wilcoxon pairwise | `statistical_tests.py` |
| Table 5 | Tamaño del efecto Vargha-Delaney | `statistical_tests.py` |
| Table 6 | Resumen del mejor frente por algoritmo y red | `run_experiments.py` |
