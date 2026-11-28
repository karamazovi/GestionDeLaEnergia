"""
t16_cobertura_v2.py - T16: el frente exacto (malla epsilon de 10^3 puntos) no es una cota superior del HV en 4 objetivos.

Para las 30 semillas de AGE-MOEA-II + DE ajustado (E4, dia de prueba, 60 000 evaluaciones) se mide:
  dom4   fraccion de los puntos factibles no dominados del MOEA que algun punto exacto domina debilmente en (OF1..OF4)
  dom123 lo mismo solo en (OF1, OF2, OF3), donde la malla resuelve min f1 dados f2, f3
  union  HV(exacto U MOEA) / HV(exacto): cuanto HV aporta el MOEA en huecos de la malla
  inv4   fraccion de puntos exactos que el MOEA domina debilmente en 4 objetivos
Normalizacion y punto de referencia de E3. Salida: results_v2\\E10\\cobertura_<red>.csv
"""
import os
import sys

import numpy as np
import pandas as pd

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
R2 = os.path.join(_HERE, "..", "results_v2")
OF = ["OF1", "OF2", "OF3", "OF4"]
ALGO, OP, EXP = "agemoea2", "de", "E4"


def nd(F):
    from pymoo.util.nds.non_dominated_sorting import NonDominatedSorting
    return F[NonDominatedSorting().do(F, only_non_dominated_front=True)]


def wdom(A, B, cols, tol=1e-9):
    """Fraccion de filas de B debilmente dominadas por alguna fila de A en las columnas cols."""
    a, b = A[:, cols], B[:, cols]
    return float((a[None, :, :] <= b[:, None, :] + tol).all(axis=2).any(axis=1).mean())


def cobertura(red):
    import run_v2 as rv
    from pymoo.indicators.hv import HV
    ideal, nadir = rv.read_norm(R2, red, "E3")
    hv = HV(ref_point=np.full(4, rv.HV_REF))
    E = nd((pd.read_csv(os.path.join(R2, "E2", red, "exact_front.csv"))[OF].to_numpy() - ideal) / (nadir - ideal))
    hv_ex = hv(E)
    rows = []
    for seed in pd.read_csv(os.path.join(R2, EXP, red, "metrics.csv")).query("algo == @ALGO and op == @OP").seed:
        base = os.path.join(R2, EXP, red, f"{ALGO}_{OP}_s{seed}")
        F, G = pd.read_csv(base + "_F.csv").to_numpy(), pd.read_csv(base + "_G.csv").to_numpy()
        M = nd((F[(G <= rv.TOL_G).all(axis=1)] - ideal) / (nadir - ideal))
        rows.append(dict(red=red, seed=int(seed), n_exacto=len(E), n_moea=len(M), hv_rel=hv(M) / hv_ex,
                         union=hv(nd(np.vstack([E, M]))) / hv_ex, dom4=wdom(E, M, [0, 1, 2, 3]),
                         dom123=wdom(E, M, [0, 1, 2]), inv4=wdom(M, E, [0, 1, 2, 3])))
    d = pd.DataFrame(rows)
    d.to_csv(os.path.join(R2, "E10", f"cobertura_{red}.csv"), index=False)
    return d


if __name__ == "__main__":
    for red in ("medellin", "capurgana"):
        d = cobertura(red)
        print(red, d[["hv_rel", "union", "dom4", "dom123", "inv4"]].describe().loc[["mean", "min", "max"]]
              .round(3).to_string(), flush=True)
