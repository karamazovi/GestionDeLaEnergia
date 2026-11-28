# Métricas de Calidad del Frente de Pareto y Análisis de Convergencia

**Referencia estándar:** Zitzler et al. (2003), Deb et al. (2002), Coello et al. (2007)

---

## 1. Preprocesamiento: normalización de objetivos

Antes de calcular cualquier indicador, los objetivos se normalizan para que sean comparables entre sí y entre redes distintas.

### Frente de referencia acumulado (PF_ref)

```
PF_ref = Non-Dominated(⋃_{algoritmos} ⋃_{runs} PF_{algo,run})
```

Se construye tomando la unión de todos los frentes de Pareto finales de todos los algoritmos y todos los runs, y extrayendo las soluciones no dominadas.

### Punto ideal e nadir

```
ideal[k] = min_{x ∈ PF_ref} f_k(x)    k = 1,...,4
nadir[k]  = max_{x ∈ PF_ref} f_k(x)    k = 1,...,4
```

### Normalización

```
f̃_k(x) = (f_k(x) - ideal[k]) / (nadir[k] - ideal[k])   ∈ [0, 1]
```

Todos los indicadores se calculan sobre el espacio normalizado **f̃** salvo indicación contraria.

---

## 2. Indicadores de calidad del frente de Pareto

### 2.1 Hipervolumen (HV)

**Definición:** Volumen del espacio objetivo dominado por el frente de Pareto PF con respecto al punto de referencia r.

```
HV(PF, r) = λ⁴( ⋃_{x ∈ PF} [f̃(x), r] )
```

donde λ⁴ es la medida de Lebesgue en ℝ⁴.

**Punto de referencia:**
```
r = [1.1, 1.1, 1.1, 1.1]   (en espacio normalizado)
```

**Propiedades:**
- Mayor HV = mejor (el frente cubre más volumen del espacio objetivo)
- Indicador de convergencia Y diversidad simultáneamente
- Computacionalmente costoso en 4D → usar WFG algorithm (O(n · 2^m))
- Implementado en `python/metrics.py` mediante `pymoo.indicators.hv.HV`

**Interpretación:**
```
HV = 1.0  →  frente perfecto que alcanza el punto ideal en todas las dimensiones
HV = 0.0  →  frente no domina ningún volumen (por encima del punto de referencia)
```

---

### 2.2 Distancia Generacional Invertida (IGD)

**Definición:** Distancia promedio desde cada punto del frente de referencia al punto más cercano del frente evaluado.

```
IGD(PF, PF_ref) = (1/|PF_ref|) · Σ_{y ∈ PF_ref} min_{x ∈ PF} d(f̃(x), f̃(y))
```

donde `d(·,·)` es la distancia euclidiana en espacio normalizado.

**Propiedades:**
- Menor IGD = mejor
- Mide convergencia AL frente de referencia Y diversidad (cobertura del frente)
- Sensible al tamaño del PF_ref

---

### 2.3 IGD Plus (IGD+)

**Definición:** Variante de IGD que respeta la relación de dominancia de Pareto (Ishibuchi et al., 2015).

```
IGD+(PF, PF_ref) = (1/|PF_ref|) · Σ_{y ∈ PF_ref} min_{x ∈ PF} d⁺(f̃(x), f̃(y))

d⁺(x, y) = sqrt( Σ_k max(0, f̃_k(x) - f̃_k(y))² )
```

**Ventaja:** no penaliza puntos que dominan al frente de referencia (como haría la distancia euclidiana estándar).

---

### 2.4 Distancia Generacional (GD)

**Definición:** Distancia promedio desde cada punto del frente evaluado al punto más cercano del frente de referencia.

```
GD(PF, PF_ref) = (1/|PF|) · Σ_{x ∈ PF} min_{y ∈ PF_ref} d(f̃(x), f̃(y))
```

**Propiedad:** Mide solo CONVERGENCIA, no diversidad. Un frente pequeño concentrado en el óptimo tendrá GD = 0 aunque no sea diverso.

---

### 2.5 Espaciado (Spacing, SP)

**Definición:** Medida de la uniformidad de la distribución de los puntos en el frente de Pareto.

```
SP(PF) = sqrt( (1/(|PF|-1)) · Σ_{x ∈ PF} (d̄ - d_i)² )

donde:
  d_i = min_{y ∈ PF, y≠x} Σ_k |f̃_k(x) - f̃_k(y)|   (distancia Manhattan al vecino más cercano)
  d̄   = (1/|PF|) · Σ_i d_i
```

**Propiedad:** SP = 0 indica distribución perfectamente uniforme. Mayor SP = mayor irregularidad.

---

### 2.6 Extensión del frente (Spread, Δ)

Para cada objetivo k:
```
range_k(PF) = max_{x ∈ PF} f̃_k(x) - min_{x ∈ PF} f̃_k(x)
```

Extensión promedio: `Δ_mean = mean_k(range_k)`.

---

### 2.7 Número de soluciones no dominadas (|PF|)

Conteo directo de soluciones en el frente de Pareto final. Relevante para evaluar la riqueza del frente.

---

## 3. Análisis de convergencia

### 3.1 Curva HV vs. generación

Para cada ejecución (run r, algoritmo A, red N):
```
HV_curve[r,A,N](g) = HV(PF_acumulado_hasta_gen_g, r)     g = 5, 10, ..., 200
```

El frente acumulado hasta la generación g incluye todas las soluciones no dominadas encontradas desde la generación 0 hasta g.

**Formato de almacenamiento:** `results/convergence/A_N_run_r.csv`
```
gen, hv_raw, hv_norm, n_pareto, spacing
5,  1234.5, 0.312, 47, 0.089
10, 1456.3, 0.368, 63, 0.071
...
```

### 3.2 HV normalizado por la mejor ejecución

Para comparar curvas de convergencia entre algoritmos que pueden tener escalas distintas:
```
HV_norm(g) = HV(g) / max_{A'} HV_final(A')
```

### 3.3 Generación de convergencia (T₉₅)

```
T₉₅ = min { g : HV_norm(g) ≥ 0.95 }
```

Se reporta como media ± std sobre las 10 runs del experimento E3.

### 3.4 Tasa de mejora relativa (RIR)

```
RIR(g) = [HV(g) - HV(g - Δg)] / HV(g - Δg) × 100%    con Δg = 5
```

**Criterio de estancamiento:** algoritmo considerado convergido en gen g si `RIR(g) < 0.1%` durante las últimas 4 mediciones consecutivas (20 generaciones).

---

## 4. Comparación entre algoritmos: protocolo de visualización

### 4.1 Box plots (experimento E2, 30 runs)

Para cada indicador I ∈ {HV, IGD, GD, SP}:
- Un box plot por algoritmo × red
- Subplots: fila = indicador, columna = red
- Notch = IC95% de la mediana (permite comparación visual de significancia)

### 4.2 Proyecciones del frente de Pareto

Para el mejor run de cada algoritmo (mayor HV):
- 6 subplots: proyección en los 6 pares de objetivos (OF1,OF2), (OF1,OF3), (OF1,OF4), (OF2,OF3), (OF2,OF4), (OF3,OF4)
- Overlay de los 4 algoritmos en el mismo subplot
- Punto estrella: solución compromiso seleccionada por Topsis

### 4.3 Curvas de convergencia

Media HV vs. generación con banda ±std, un subplot por red.

---

## 5. Selección de la solución compromiso (Método Topsis)

Del frente de Pareto del mejor algoritmo:

```
1. Normalizar cada objetivo: r_ij = f_ij / sqrt(Σ_i f_ij²)
2. Aplicar pesos iguales: w = [0.25, 0.25, 0.25, 0.25]
3. Calcular solución ideal A+ = min_i (w_j · r_ij) y anti-ideal A- = max
4. Calcular distancias:  D+_i = sqrt(Σ_j (w_j·r_ij - A+_j)²)
                         D-_i = sqrt(Σ_j (w_j·r_ij - A-_j)²)
5. Score: C_i = D-_i / (D+_i + D-_i)
6. Elegir i* = argmax C_i
```

La solución i* se usa para visualizar los perfiles de potencia de las baterías.

---

## 6. Implementación en Python

```python
# Referencia rápida de funciones disponibles en python/metrics.py

from metrics import (
    compute_hypervolume,      # HV normalizado dado frente y punto ref
    compute_igd,              # IGD dado frente y frente de referencia
    compute_igd_plus,         # IGD+ (respeta dominancia)
    compute_gd,               # GD
    compute_spacing,          # SP
    build_reference_front,    # Une frentes y extrae no dominadas
    normalize_front,          # Normaliza a [0,1] con ideal/nadir dados
    topsis,                   # Selección solución compromiso
)
```

---

## 7. Implementación en MATLAB (validación cruzada)

```matlab
% Referencia rápida de funciones en matlab/

hypervolume_wfg(PF, ref_point)     % HV usando WFG algorithm
igd_metric(PF, PF_ref)              % IGD
spacing_metric(PF)                  % SP
build_reference_front(all_fronts)   % Une y filtra no dominadas
normalize_front(PF, ideal, nadir)   % Normalización
```
