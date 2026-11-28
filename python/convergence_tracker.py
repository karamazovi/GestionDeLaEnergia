"""
convergence_tracker.py — Callback de pymoo para registrar HV por generación.

Uso:
    tracker = ConvergenceTracker(ref_point=np.array([1.1,1.1,1.1,1.1]),
                                  freq=5, ideal=None, nadir=None)
    res = minimize(problem, algo, ..., callback=tracker)
    df = tracker.to_dataframe()
"""

import numpy as np
import pandas as pd
from pymoo.core.callback import Callback
from pymoo.indicators.hv import HV


class ConvergenceTracker(Callback):
    """
    Registra métricas del frente de Pareto cada `freq` generaciones.

    Atributos registrados:
      - gen         : número de generación
      - hv_raw      : hipervolumen en espacio original (no normalizado)
      - hv_norm     : hipervolumen normalizado (requiere ideal/nadir, si se pasan)
      - n_pareto    : número de soluciones en el frente
      - spacing     : uniformidad del frente (SP)
    """

    def __init__(self, ref_point_raw, freq=5, ideal=None, nadir=None):
        """
        Parameters
        ----------
        ref_point_raw : np.ndarray (4,)  punto de referencia en espacio ORIGINAL
                        Debe dominar a todas las soluciones esperadas.
                        Sugerencia: [nadir_i * 1.1] ó valores fijos por dominio.
        freq          : int  registrar cada `freq` generaciones (default 5)
        ideal         : np.ndarray (4,) o None  para normalización
        nadir         : np.ndarray (4,) o None  para normalización
        """
        super().__init__()
        self.ref_point_raw = np.array(ref_point_raw, dtype=float)
        self.freq     = freq
        self.ideal    = np.array(ideal, dtype=float) if ideal is not None else None
        self.nadir    = np.array(nadir, dtype=float) if nadir is not None else None
        self._records = []
        self._archive = None   # frente acumulado (F values)

    def notify(self, algorithm):
        gen = algorithm.n_gen

        # Actualizar archivo acumulado de soluciones no dominadas
        F_current = algorithm.opt.get("F")   # frente de la generación actual
        if F_current is None or len(F_current) == 0:
            return

        if self._archive is None:
            self._archive = F_current.copy()
        else:
            combined = np.vstack([self._archive, F_current])
            self._archive = _non_dominated_filter(combined)

        if gen % self.freq != 0 and gen != 1:
            return

        F_nd = self._archive

        # HV en espacio original
        try:
            hv_ind = HV(ref_point=self.ref_point_raw)
            hv_raw = hv_ind(F_nd)
        except Exception:
            hv_raw = float("nan")

        # HV normalizado (si hay ideal/nadir)
        hv_norm = float("nan")
        if self.ideal is not None and self.nadir is not None:
            F_n = _normalize(F_nd, self.ideal, self.nadir)
            ref_norm = np.ones(4) * 1.1
            try:
                hv_ind_n = HV(ref_point=ref_norm)
                hv_norm = hv_ind_n(F_n)
            except Exception:
                pass

        # Spacing
        sp = _spacing(F_nd) if len(F_nd) > 1 else float("nan")

        self._records.append({
            "gen":      gen,
            "hv_raw":   hv_raw,
            "hv_norm":  hv_norm,
            "n_pareto": len(F_nd),
            "spacing":  sp,
        })

    def to_dataframe(self):
        return pd.DataFrame(self._records)

    def update_normalization(self, ideal, nadir):
        """Permite actualizar ideal/nadir después de conocer el frente de referencia."""
        self.ideal = np.array(ideal, dtype=float)
        self.nadir = np.array(nadir, dtype=float)
        # Recalcular hv_norm en todos los registros con el archivo
        # (solo se puede hacer si se guardaron los F_nd, aquí simplificado)


# ─── Utilidades ───────────────────────────────────────────────────────────────

def _non_dominated_filter(F):
    """Filtra soluciones no dominadas de un conjunto F (n, m)."""
    n = len(F)
    is_dominated = np.zeros(n, dtype=bool)
    for i in range(n):
        if is_dominated[i]:
            continue
        for j in range(n):
            if i == j or is_dominated[j]:
                continue
            # j domina a i si es mejor en todos los objetivos y estrictamente mejor en alguno
            if np.all(F[j] <= F[i]) and np.any(F[j] < F[i]):
                is_dominated[i] = True
                break
    return F[~is_dominated]


def _normalize(F, ideal, nadir):
    """Normaliza F a [0,1] usando ideal y nadir. Evita división por cero."""
    denom = nadir - ideal
    denom[denom == 0] = 1.0
    return (F - ideal) / denom


def _spacing(F):
    """Spacing (SP): uniformidad de distribución. Distancia Manhattan al vecino más cercano."""
    n, m = F.shape
    if n < 2:
        return 0.0
    d_min = np.empty(n)
    for i in range(n):
        dists = np.sum(np.abs(F - F[i]), axis=1)
        dists[i] = np.inf
        d_min[i] = np.min(dists)
    d_bar = d_min.mean()
    return float(np.sqrt(np.sum((d_min - d_bar) ** 2) / (n - 1)))
