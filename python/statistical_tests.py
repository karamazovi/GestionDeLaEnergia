"""
statistical_tests.py — Protocolo estadístico no paramétrico para comparar algoritmos.

Flujo:
    1. shapiro_wilk_all(data_dict)           → normalidad por grupo
    2. friedman_test(data_dict)              → comparación global K algoritmos
    3. wilcoxon_pairwise(data_dict)          → comparaciones pareadas
    4. holm_bonferroni(p_values, pairs)      → corrección de multiplicidad
    5. vargha_delaney(x, y)                 → tamaño del efecto
    6. summary_stats(values)                → media, std, CV, IC95%
    7. print_report(results_dict)           → tabla impresa en consola
    8. export_tables(results_dict, out_dir) → CSVs listos para el artículo
"""

import os
import itertools
import numpy as np
import pandas as pd
from scipy.stats import shapiro, wilcoxon, friedmanchisquare


ALPHA = 0.05
ALGO_NAMES = ["NSGA-II", "NSGA-III", "MOEAD", "MOPSO"]


# ─── 1. Normalidad ────────────────────────────────────────────────────────────

def shapiro_wilk_all(data_dict):
    """
    Aplica Shapiro-Wilk a cada grupo.

    Parameters
    ----------
    data_dict : dict  {algo_name: np.ndarray (30,)}  valores del indicador

    Returns
    -------
    df : pd.DataFrame  columnas = [algo, stat, p_value, is_normal]
    """
    rows = []
    for algo, values in data_dict.items():
        stat, p = shapiro(values)
        rows.append({
            "algo":      algo,
            "stat":      round(stat, 4),
            "p_value":   round(p, 4),
            "is_normal": p > ALPHA,
        })
    return pd.DataFrame(rows)


# ─── 2. Test de Friedman ──────────────────────────────────────────────────────

def friedman_test(data_dict):
    """
    Test de Friedman para K ≥ 3 algoritmos (no paramétrico).

    Parameters
    ----------
    data_dict : dict  {algo_name: np.ndarray (n,)}

    Returns
    -------
    stat    : float  estadístico chi²
    p_value : float
    ranks   : dict  {algo: rango_medio}
    """
    groups = list(data_dict.values())
    stat, p_value = friedmanchisquare(*groups)

    # Ranking de Friedman (usando scipy internamente)
    # Calculamos el rango medio manualmente
    n = len(groups[0])
    k = len(groups)
    data_matrix = np.column_stack(groups)    # (n_runs, k_algos)
    rank_matrix  = np.apply_along_axis(
        lambda row: _rank_row(row), axis=1, arr=data_matrix
    )
    mean_ranks = rank_matrix.mean(axis=0)

    algos = list(data_dict.keys())
    ranks = {algos[i]: round(float(mean_ranks[i]), 3) for i in range(k)}

    return float(stat), float(p_value), ranks


def _rank_row(row):
    """Asigna rangos a una fila (con manejo de empates por promedio)."""
    from scipy.stats import rankdata
    return rankdata(row)


# ─── 3. Wilcoxon pareado ──────────────────────────────────────────────────────

def wilcoxon_pairwise(data_dict):
    """
    Compara todos los pares de algoritmos con el test de Wilcoxon firmado.

    Returns
    -------
    df : pd.DataFrame  columnas = [algo_i, algo_j, stat, p_raw]
    """
    algos = list(data_dict.keys())
    pairs = list(itertools.combinations(algos, 2))
    rows  = []

    for (ai, aj) in pairs:
        xi = np.array(data_dict[ai])
        xj = np.array(data_dict[aj])
        try:
            stat, p_raw = wilcoxon(xi, xj, alternative="two-sided", zero_method="wilcox")
        except ValueError:
            # Todos los valores son idénticos → no hay diferencia
            stat, p_raw = 0.0, 1.0
        rows.append({
            "algo_i":  ai,
            "algo_j":  aj,
            "stat":    round(stat, 4),
            "p_raw":   round(p_raw, 6),
        })

    return pd.DataFrame(rows)


# ─── 4. Corrección Holm-Bonferroni ────────────────────────────────────────────

def holm_bonferroni(wilcoxon_df):
    """
    Aplica corrección Holm-Bonferroni al DataFrame de resultados Wilcoxon.

    Agrega columnas: p_corrected, reject_h0
    """
    try:
        from statsmodels.stats.multitest import multipletests
        p_raw = wilcoxon_df["p_raw"].values
        reject, p_corr, _, _ = multipletests(p_raw, method="holm")
    except ImportError:
        # Fallback: Bonferroni clásico
        n_tests = len(wilcoxon_df)
        p_corr  = np.minimum(wilcoxon_df["p_raw"].values * n_tests, 1.0)
        reject  = p_corr < ALPHA

    df = wilcoxon_df.copy()
    df["p_corrected"] = np.round(p_corr, 6)
    df["reject_h0"]   = reject
    df["significant"] = df["reject_h0"].map({True: "✓", False: "✗"})
    return df


# ─── 5. Tamaño del efecto ─────────────────────────────────────────────────────

def vargha_delaney(x, y):
    """
    Estadístico Â de Vargha-Delaney: P(X > Y) + 0.5·P(X = Y).

    Â > 0.5  →  X tiende a ser mayor que Y
    Â = 0.5  →  equivalentes
    Â < 0.5  →  Y tiende a ser mayor que X

    Para métricas donde MAYOR es MEJOR (HV): Â_ij > 0.5 significa que i es mejor.
    Para métricas donde MENOR es MEJOR (IGD, GD, SP): invertir interpretación.
    """
    x, y = np.array(x, dtype=float), np.array(y, dtype=float)
    n, m = len(x), len(y)
    count = 0.0
    for xi in x:
        for yj in y:
            if xi > yj:
                count += 1.0
            elif xi == yj:
                count += 0.5
    A = count / (n * m)

    magnitude = _effect_magnitude(abs(A - 0.5))
    return float(A), magnitude


def _effect_magnitude(a_minus_half):
    """Clasifica |Â - 0.5| según Vargha & Delaney (2000)."""
    v = a_minus_half
    if v < 0.06:
        return "negligible"
    elif v < 0.14:
        return "small"
    elif v < 0.21:
        return "medium"
    else:
        return "large"


def vargha_delaney_matrix(data_dict, higher_is_better=True):
    """
    Calcula la matriz Â para todos los pares de algoritmos.

    Returns
    -------
    df : pd.DataFrame  (pivot: filas = algo_i, columnas = algo_j)
    """
    algos = list(data_dict.keys())
    rows  = []

    for ai in algos:
        for aj in algos:
            if ai == aj:
                A, mag = 0.5, "—"
            else:
                xi = data_dict[ai]
                xj = data_dict[aj]
                if higher_is_better:
                    A, mag = vargha_delaney(xi, xj)
                else:
                    # Para IGD (menor es mejor): invertir → mayor valor es peor
                    A, mag = vargha_delaney([-v for v in xi], [-v for v in xj])
            rows.append({"algo_i": ai, "algo_j": aj, "A": round(A, 3), "magnitude": mag})

    df = pd.DataFrame(rows)
    pivot_A   = df.pivot(index="algo_i", columns="algo_j", values="A")
    pivot_mag = df.pivot(index="algo_i", columns="algo_j", values="magnitude")
    return pivot_A, pivot_mag


# ─── 6. Estadísticas descriptivas ────────────────────────────────────────────

def summary_stats(values, algo_name=""):
    """Calcula estadísticas descriptivas de un vector de n=30 valores."""
    v  = np.array(values, dtype=float)
    n  = len(v)
    mu = v.mean()
    sd = v.std(ddof=1)
    cv = (sd / mu * 100) if mu != 0 else float("nan")
    ic = 1.96 * sd / np.sqrt(n)
    return {
        "algo":   algo_name,
        "n":      n,
        "mean":   round(mu, 6),
        "std":    round(sd, 6),
        "cv_pct": round(cv, 2),
        "median": round(float(np.median(v)), 6),
        "min":    round(float(v.min()), 6),
        "max":    round(float(v.max()), 6),
        "ic95":   round(ic, 6),
    }


def summary_table(data_dict):
    """Aplica summary_stats a todos los algoritmos. Devuelve DataFrame."""
    rows = [summary_stats(v, algo) for algo, v in data_dict.items()]
    return pd.DataFrame(rows).set_index("algo")


# ─── 7. Reporte en consola ───────────────────────────────────────────────────

def print_report(data_dict, metric_name="HV", network_name="", higher_is_better=True):
    """Imprime un resumen completo en consola."""
    print(f"\n{'='*70}")
    print(f"  Análisis estadístico — {metric_name}  |  Red: {network_name}")
    print(f"{'='*70}")

    # Estadísticas descriptivas
    tbl = summary_table(data_dict)
    print("\n[1] Estadísticas descriptivas (n=30 runs):")
    print(tbl.to_string())

    # Shapiro-Wilk
    sw = shapiro_wilk_all(data_dict)
    print("\n[2] Test Shapiro-Wilk:")
    print(sw.to_string(index=False))
    all_normal = sw["is_normal"].all()
    print(f"    → Todos normales: {all_normal}")

    # Friedman
    fstat, fp, ranks = friedman_test(data_dict)
    print(f"\n[3] Test Friedman: χ²={fstat:.4f}, p={fp:.6f}")
    print(f"    Rangos medios: {ranks}")
    if fp < ALPHA:
        print(f"    → H0 rechazada (p < {ALPHA}): diferencias significativas")
    else:
        print(f"    → H0 NO rechazada: sin diferencias significativas")

    if fp < ALPHA:
        # Wilcoxon pareado con corrección Holm
        wdf = wilcoxon_pairwise(data_dict)
        wdf = holm_bonferroni(wdf)
        print("\n[4] Wilcoxon pairwise (Holm-Bonferroni corrected):")
        print(wdf[["algo_i","algo_j","p_raw","p_corrected","significant"]].to_string(index=False))

        # Vargha-Delaney
        vA, vMag = vargha_delaney_matrix(data_dict, higher_is_better=higher_is_better)
        print("\n[5] Â de Vargha-Delaney (fila = mejor que columna si Â > 0.5):")
        print(vA.to_string())

    print(f"\n{'='*70}\n")


# ─── 8. Exportar a CSV ───────────────────────────────────────────────────────

def export_tables(data_dict, metric_name, network_name, out_dir, higher_is_better=True):
    """
    Exporta todas las tablas estadísticas a archivos CSV.

    Genera:
      summary_{metric}_{network}.csv
      friedman_{metric}_{network}.csv
      wilcoxon_{metric}_{network}.csv
      vargha_delaney_{metric}_{network}.csv
    """
    os.makedirs(out_dir, exist_ok=True)
    tag = f"{metric_name.lower()}_{network_name.lower()}"

    # 1. Resumen descriptivo
    summary_table(data_dict).to_csv(os.path.join(out_dir, f"summary_{tag}.csv"))

    # 2. Friedman
    fstat, fp, ranks = friedman_test(data_dict)
    pd.DataFrame([{"stat": fstat, "p_value": fp, **ranks}]).to_csv(
        os.path.join(out_dir, f"friedman_{tag}.csv"), index=False
    )

    # 3. Wilcoxon + Holm
    wdf = holm_bonferroni(wilcoxon_pairwise(data_dict))
    wdf.to_csv(os.path.join(out_dir, f"wilcoxon_{tag}.csv"), index=False)

    # 4. Vargha-Delaney
    vA, _ = vargha_delaney_matrix(data_dict, higher_is_better=higher_is_better)
    vA.to_csv(os.path.join(out_dir, f"vargha_delaney_{tag}.csv"))

    print(f"  → Tablas exportadas a {out_dir}/  [tag: {tag}]")
