"""
metrics.py — Indicadores de calidad del frente de Pareto.

Funciones disponibles:
    build_reference_front(list_of_fronts)
    normalize_front(F, ideal, nadir) → F_norm, ideal, nadir
    compute_hypervolume(F_norm, ref_point=None)
    compute_igd(F_norm, PF_ref_norm)
    compute_igd_plus(F_norm, PF_ref_norm)
    compute_gd(F_norm, PF_ref_norm)
    compute_spacing(F_norm)
    compute_all(F_norm, PF_ref_norm) → dict
    topsis(F, weights=None)
"""

import numpy as np
from pymoo.indicators.hv import HV as _HV


REF_POINT_NORM = np.array([1.5, 1.5, 1.5, 1.5])  # 50% más allá del nadir normalizado


# ─── Frente de referencia ─────────────────────────────────────────────────────

def build_reference_front(list_of_fronts):
    """
    Une varios frentes de Pareto y devuelve el conjunto de soluciones no dominadas.

    Parameters
    ----------
    list_of_fronts : list de np.ndarray (n_i, 4)

    Returns
    -------
    PF_ref : np.ndarray (m, 4)
    """
    combined = np.vstack(list_of_fronts)
    return _non_dominated_filter(combined)


def normalize_front(F, ideal=None, nadir=None):
    """
    Normaliza F a [0,1] usando ideal y nadir.
    Si no se pasan, se calculan del propio F.

    Returns
    -------
    F_norm : np.ndarray  (n, 4)
    ideal  : np.ndarray  (4,)
    nadir  : np.ndarray  (4,)
    """
    if ideal is None:
        ideal = F.min(axis=0)
    if nadir is None:
        nadir = F.max(axis=0)
    denom = nadir - ideal
    denom[denom == 0] = 1.0
    return (F - ideal) / denom, ideal, nadir


# ─── Indicadores ──────────────────────────────────────────────────────────────

def compute_hypervolume(F_norm, ref_point=None):
    """
    Hipervolumen del frente normalizado F_norm.

    Parameters
    ----------
    F_norm    : np.ndarray (n, 4)  frente normalizado a [0,1]
    ref_point : np.ndarray (4,) o None  (default: [1.1, 1.1, 1.1, 1.1])

    Returns
    -------
    hv : float  ≥ 0
    """
    if ref_point is None:
        ref_point = REF_POINT_NORM
    if len(F_norm) == 0:
        return 0.0
    # Filtrar puntos que no dominan al ref_point (de otro modo HV = 0)
    mask = np.all(F_norm < ref_point, axis=1)
    if not np.any(mask):
        return 0.0
    ind = _HV(ref_point=ref_point)
    return float(ind(F_norm[mask]))


def compute_igd(F_norm, PF_ref_norm):
    """
    Inverted Generational Distance (IGD).
    Distancia promedio desde cada punto del frente de referencia al más cercano en F.

    Menor IGD = mejor convergencia y diversidad.
    """
    if len(F_norm) == 0:
        return float("inf")
    dists = np.array([
        np.min(np.linalg.norm(F_norm - y, axis=1))
        for y in PF_ref_norm
    ])
    return float(dists.mean())


def compute_igd_plus(F_norm, PF_ref_norm):
    """
    IGD+ (Ishibuchi et al. 2015): distancia modificada que respeta dominancia.

    d+(x, y) = sqrt( Σ_k max(0, x_k - y_k)² )
    """
    if len(F_norm) == 0:
        return float("inf")
    dists = []
    for y in PF_ref_norm:
        d_plus = np.sqrt(np.sum(np.maximum(0, F_norm - y) ** 2, axis=1))
        dists.append(d_plus.min())
    return float(np.mean(dists))


def compute_gd(F_norm, PF_ref_norm):
    """
    Generational Distance (GD): mide solo convergencia.
    Distancia promedio desde cada punto de F al más cercano en el frente de referencia.
    """
    if len(F_norm) == 0:
        return float("inf")
    dists = np.array([
        np.min(np.linalg.norm(PF_ref_norm - x, axis=1))
        for x in F_norm
    ])
    return float(dists.mean())


def compute_spacing(F_norm):
    """
    Spacing (SP): uniformidad de distribución del frente.
    SP = 0 indica distribución perfectamente uniforme.
    """
    n = len(F_norm)
    if n < 2:
        return 0.0
    d_min = np.empty(n)
    for i in range(n):
        dists = np.sum(np.abs(F_norm - F_norm[i]), axis=1)
        dists[i] = np.inf
        d_min[i] = dists.min()
    d_bar = d_min.mean()
    return float(np.sqrt(np.sum((d_min - d_bar) ** 2) / (n - 1)))


def compute_all(F_norm, PF_ref_norm, ref_point=None):
    """
    Calcula todos los indicadores y los devuelve como dict.

    Returns
    -------
    dict con claves: hv, igd, igd_plus, gd, spacing, n_pareto
    """
    return {
        "hv":       compute_hypervolume(F_norm, ref_point),
        "igd":      compute_igd(F_norm, PF_ref_norm),
        "igd_plus": compute_igd_plus(F_norm, PF_ref_norm),
        "gd":       compute_gd(F_norm, PF_ref_norm),
        "spacing":  compute_spacing(F_norm),
        "n_pareto": len(F_norm),
    }


# ─── Selección de solución compromiso ─────────────────────────────────────────

def topsis(F, weights=None):
    """
    TOPSIS sobre el frente F para seleccionar la solución compromiso.

    Parameters
    ----------
    F       : np.ndarray (n, 4)  frente de Pareto (sin normalizar)
    weights : np.ndarray (4,) o None  (default: pesos iguales 0.25 cada uno)

    Returns
    -------
    best_idx   : int   índice de la mejor solución en F
    scores     : np.ndarray (n,)  score TOPSIS (mayor = mejor)
    """
    if weights is None:
        weights = np.ones(4) / 4.0
    weights = np.array(weights) / np.sum(weights)

    # Normalización vectorial
    norm_sq = np.sqrt((F ** 2).sum(axis=0))
    norm_sq[norm_sq == 0] = 1.0
    R = F / norm_sq

    # Matriz de decisión ponderada
    V = R * weights

    # Solución ideal A+ (mínimos) y anti-ideal A- (máximos)
    A_pos = V.min(axis=0)
    A_neg = V.max(axis=0)

    # Distancias
    D_pos = np.sqrt(((V - A_pos) ** 2).sum(axis=1))
    D_neg = np.sqrt(((V - A_neg) ** 2).sum(axis=1))

    denom = D_pos + D_neg
    denom[denom == 0] = 1e-12
    scores = D_neg / denom

    return int(np.argmax(scores)), scores


# ─── Utilidad interna ─────────────────────────────────────────────────────────

def _non_dominated_filter(F):
    """Filtra soluciones no dominadas. O(n²) — suficiente para n < 5000."""
    n = len(F)
    dominated = np.zeros(n, dtype=bool)
    for i in range(n):
        if dominated[i]:
            continue
        for j in range(n):
            if i == j or dominated[j]:
                continue
            if np.all(F[j] <= F[i]) and np.any(F[j] < F[i]):
                dominated[i] = True
                break
    return F[~dominated]
