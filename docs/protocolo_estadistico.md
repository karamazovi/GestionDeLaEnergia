# Protocolo de Validación Estadística — H1

**Referencia:** García et al. (2010) "Advanced nonparametric tests for multiple comparisons
in the design of experiments in computational intelligence and data mining"  
*Information Sciences*, 180(10), 2044–2064.

---

## 1. Justificación del enfoque no paramétrico

Los indicadores de calidad del frente de Pareto (HV, IGD, GD, SP) evaluados sobre 30 ejecuciones independientes no garantizan distribución normal:

- La HV puede ser bimodal si el algoritmo converge a regiones distintas del frente
- La variance entre runs puede ser heterogénea entre algoritmos (Levene test)

Por tanto, se usa **análisis estadístico no paramétrico** como recomiendan García et al. (2010) y Derrac et al. (2011).

---

## 2. Parámetros globales del protocolo

| Parámetro | Valor |
|-----------|:-----:|
| Nivel de significancia α | 0.05 |
| Número de runs por configuración | n = 30 |
| Número de algoritmos K | 4 |
| Corrección de multiplicidad | Bonferroni-Holm |
| Métrica principal para rankings | HV normalizado |

---

## 3. Flujo de análisis estadístico

```
Paso 1: Verificar normalidad (Shapiro-Wilk, n=30)
Paso 2: Si todos normales → ANOVA + Tukey HSD
         Si alguno no normal → continuar con no paramétrico
Paso 3: Test Friedman (comparación K algoritmos)
Paso 4: Si Friedman significativo → post-hoc Wilcoxon pareado
Paso 5: Corrección Bonferroni-Holm para C(4,2)=6 comparaciones
Paso 6: Tamaño del efecto: Vargha-Delaney Â
Paso 7: Reportar: tabla de rankings, p-valores, Â
```

---

## 4. Test de normalidad: Shapiro-Wilk

```python
from scipy.stats import shapiro

stat, p_value = shapiro(hv_values_algo_i)  # n=30
is_normal = p_value > 0.05
```

Si todos los k=4 grupos pasan Shapiro-Wilk (p > 0.05): usar tests paramétricos (ANOVA one-way + Tukey HSD). En caso contrario: tests no paramétricos.

---

## 5. Test de Friedman (comparación global K=4 algoritmos)

El test de Friedman es la alternativa no paramétrica al ANOVA de medidas repetidas.

**Hipótesis:**
- H₀: Los 4 algoritmos producen distribuciones equivalentes de HV
- H₁: Al menos un algoritmo es significativamente diferente

**Estadístico:**
```
χ²_F = (12 / (n·K·(K+1))) · Σ_j R_j² - 3·n·(K+1)

donde:
  n = 30 (número de runs)
  K = 4  (número de algoritmos)
  R_j = suma de rangos del algoritmo j sobre los n runs
```

**Decisión:** Rechazar H₀ si χ²_F > χ²_(α, K-1) = χ²_(0.05, 3) = 7.815

```python
from scipy.stats import friedmanchisquare

stat, p_value = friedmanchisquare(hv_nsga2, hv_nsga3, hv_moead, hv_mopso)
```

**Ranking de Friedman:** El algoritmo con mayor rango medio es el mejor.

---

## 6. Test post-hoc: Wilcoxon firmado en pares

Si Friedman resulta significativo, se realizan C(4,2)=6 comparaciones pareadas con el test de Wilcoxon de rangos con signo.

**Hipótesis por par (A_i vs A_j):**
- H₀: A_i y A_j tienen distribución idéntica de HV
- H₁: Existe diferencia significativa

```python
from scipy.stats import wilcoxon

stat, p_raw = wilcoxon(hv_algo_i, hv_algo_j, alternative='two-sided')
```

**Comparaciones realizadas (6 pares):**

| Par | Comparación |
|-----|-------------|
| 1 | NSGA-II vs NSGA-III |
| 2 | NSGA-II vs MOEA/D |
| 3 | NSGA-II vs MOPSO |
| 4 | NSGA-III vs MOEA/D |
| 5 | NSGA-III vs MOPSO |
| 6 | MOEA/D vs MOPSO |

---

## 7. Corrección de multiplicidad: Bonferroni-Holm

Con 6 comparaciones simultáneas, se ajustan los p-valores para controlar el FWER (Family-Wise Error Rate).

**Procedimiento Holm (más potente que Bonferroni clásico):**

```
1. Ordenar los 6 p-valores en orden ascendente: p_(1) ≤ p_(2) ≤ ... ≤ p_(6)
2. Para cada k = 1,...,6:
   - Si p_(k) ≤ α / (6 - k + 1) → rechazar H₀_(k) y continuar
   - En cuanto NO se rechaza → aceptar todos los H₀ restantes
```

```python
from statsmodels.stats.multitest import multipletests

p_values_raw = [p12, p13, p14, p23, p24, p34]  # 6 p-valores crudos
reject, p_corrected, _, _ = multipletests(p_values_raw, method='holm')
```

---

## 8. Tamaño del efecto: Vargha-Delaney Â

El estadístico Â₁₂ cuantifica la probabilidad de que el algoritmo A₁ produzca HV mayor que A₂.

```
Â₁₂ = P(HV_A1 > HV_A2) + 0.5 · P(HV_A1 = HV_A2)
```

**Estimación empírica:**
```python
def vargha_delaney_A(x, y):
    """Estima Â_12 = prob(X > Y) + 0.5*prob(X = Y)."""
    n, m = len(x), len(y)
    count = sum(
        (1 if xi > yj else 0.5 if xi == yj else 0)
        for xi in x for yj in y
    )
    return count / (n * m)
```

**Interpretación (Vargha & Delaney, 2000):**

| Â | Tamaño del efecto |
|:---:|:----------------:|
| 0.56 – 0.64 | Pequeño |
| 0.64 – 0.71 | Mediano |
| 0.71 – 1.00 | Grande |
| 0.44 – 0.56 | Negligible |

Â = 0.5 → los algoritmos son equivalentes.  
Â > 0.5 → A1 supera a A2 con probabilidad (Â - 0.5)×2.

---

## 9. Formato de tablas para el artículo

### Tabla de estadísticas descriptivas (por red)

| Algoritmo | Media HV | Std HV | CV% | Mediana | Min | Max | IC95% |
|-----------|:--------:|:------:|:---:|:-------:|:---:|:---:|:-----:|
| NSGA-II   | ... | ... | ... | ... | ... | ... | [±] |
| NSGA-III  | ... | ... | ... | ... | ... | ... | [±] |
| MOEA/D    | ... | ... | ... | ... | ... | ... | [±] |
| MOPSO     | ... | ... | ... | ... | ... | ... | [±] |

### Tabla de test Wilcoxon (comparaciones pareadas, p-valores corregidos)

| | NSGA-II | NSGA-III | MOEA/D | MOPSO |
|--|:-------:|:--------:|:------:|:-----:|
| **NSGA-II**  | — | p₁₂† | p₁₃† | p₁₄† |
| **NSGA-III** | — | — | p₂₃† | p₂₄† |
| **MOEA/D**   | — | — | — | p₃₄† |

† p-valor corregido Holm. Negrita = rechaza H₀ con α=0.05.

### Tabla de tamaño del efecto Â (mejor algoritmo en fila vs. columna)

| | NSGA-II | NSGA-III | MOEA/D | MOPSO |
|--|:-------:|:--------:|:------:|:-----:|
| **NSGA-II**  | — | Â₁₂ | Â₁₃ | Â₁₄ |
| **NSGA-III** | — | — | Â₂₃ | Â₂₄ |
| **MOEA/D**   | — | — | — | Â₃₄ |

---

## 10. Reporte del coeficiente de variación (CV) y criterio de calidad

Para cada indicador I y algoritmo A:
```
CV(A, I) = std(I_A) / mean(I_A) × 100%
```

**Criterio de robustez:**
- CV < 5%: algoritmo muy robusto (reproducible)
- 5% ≤ CV < 15%: robustez aceptable
- CV ≥ 15%: comportamiento inestable (no publicable sin análisis adicional)

Este criterio es consistente con el benchmark estadístico ya implementado en `ems_phd/benchmark_week1.py`.

---

## 11. Reporte final del artículo

**Texto estándar para la sección de estadísticas (plantilla):**

> "Los cuatro algoritmos se ejecutaron 30 veces de forma independiente para cada red (Medellín y Capurganá), siguiendo las recomendaciones de García et al. [ref]. La comparación global se realizó mediante el test de Friedman (χ²F = X.XX, p < 0.05 / p = X.XX). Las comparaciones pareadas post-hoc se efectuaron con el test de Wilcoxon de rangos con signo, con corrección de multiplicidad Holm para las 6 comparaciones simultáneas. El tamaño del efecto se cuantificó mediante el estadístico Â de Vargha-Delaney [ref]. Todas las figuras reportan media ± desviación estándar sobre las 30 ejecuciones."
