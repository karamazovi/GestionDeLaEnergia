"""
t06_analisis_v2.py - T06 (E4): ajustados frente a valores por defecto, dia de prueba, 30 semillas pareadas.

E3 (results_v2\\E3\\<red>\\metrics.csv) = hiperparametros por defecto; E4 (results_v2\\E4\\<red>\\metrics.csv) = los
ajustados (E4\\best_params_final.csv). Mismas semillas, misma normalizacion (norm_source = final): la diferencia por
semilla es pareada. Por configuracion (algoritmo, operador) y red:
  Wilcoxon de rangos con signo (bilateral) sobre HV_E4 - HV_E3, Holm sobre las 13 configuraciones de cada red,
  A12 de Vargha-Delaney (P[HV_E4 > HV_E3]), HV relativo al frente exacto (E2\\<red>\\metricas.csv) y tiempo medio.
Salida: results_v2\\E4\\ajuste_vs_defecto_<red>.csv y ranking_<red>.csv (rango medio de HV antes y despues).
"""
import os

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

R2 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results_v2")
KEY = ["algo", "op", "seed"]


def a12(x, y):
    """Vargha-Delaney A12: P(X > Y) + 0.5 P(X = Y)."""
    x, y = np.asarray(x)[:, None], np.asarray(y)[None, :]
    return float((x > y).mean() + 0.5 * (x == y).mean())


def holm(p):
    p = np.asarray(p, float)
    o = np.argsort(p)
    adj = np.empty_like(p)
    adj[o] = np.minimum(1.0, np.maximum.accumulate(p[o] * (len(p) - np.arange(len(p)))))
    return adj


def analyze(red):
    hv_ex = float(pd.read_csv(os.path.join(R2, "E2", red, "metricas.csv")).loc[0, "hv_exacto"])
    d = pd.read_csv(os.path.join(R2, "E3", red, "metrics.csv"))
    t = pd.read_csv(os.path.join(R2, "E4", red, "metrics.csv"))
    m = d.merge(t, on=KEY, suffixes=("_def", "_aj"), validate="one_to_one")
    assert len(m) == len(t) == 390, (red, len(m), len(t))
    rows = []
    for (al, op), g in m.groupby(["algo", "op"]):
        diff = g.hv_aj - g.hv_def
        p = wilcoxon(g.hv_aj, g.hv_def).pvalue if (diff != 0).any() else 1.0
        rows.append(dict(red=red, algo=al, op=op, n=len(g),
                         hv_def=g.hv_def.mean(), hv_aj=g.hv_aj.mean(), delta=diff.mean(),
                         hv_rel_def=g.hv_def.mean() / hv_ex, hv_rel_aj=g.hv_aj.mean() / hv_ex,
                         hv_rel_aj_max=g.hv_aj.max() / hv_ex, sd_rel_aj=g.hv_aj.std() / hv_ex,
                         sd_def=g.hv_def.std(), sd_aj=g.hv_aj.std(), semillas_mejoran=int((diff > 0).sum()),
                         a12=a12(g.hv_aj, g.hv_def), p=p,
                         t_def=g.tiempo_s_def.mean(), t_aj=g.tiempo_s_aj.mean()))
    r = pd.DataFrame(rows)
    r["p_holm"] = holm(r.p)
    r["signo"] = np.where(r.p_holm < 0.05, np.where(r.delta > 0, "+", "-"), "=")
    r = r.sort_values("hv_aj", ascending=False)
    r.to_csv(os.path.join(R2, "E4", f"ajuste_vs_defecto_{red}.csv"), index=False)
    # rango medio por semilla (1 = mejor HV) entre las 13 configuraciones, antes y despues
    rk = {}
    for col in ("hv_def", "hv_aj"):
        rk[col] = (m.assign(cfg=m.algo + "_" + m.op).pivot(index="seed", columns="cfg", values=col)
                   .rank(axis=1, ascending=False).mean())
    k = pd.DataFrame({"rango_def": rk["hv_def"], "rango_aj": rk["hv_aj"]}).sort_values("rango_aj")
    k.to_csv(os.path.join(R2, "E4", f"ranking_{red}.csv"))
    return r, k, hv_ex


if __name__ == "__main__":
    pd.set_option("display.width", 200)
    for red in ("medellin", "capurgana"):
        r, k, hv_ex = analyze(red)
        print(f"\n== {red} (HV exacto {hv_ex:.4f})")
        print(r[["algo", "op", "hv_rel_def", "hv_rel_aj", "hv_rel_aj_max", "delta", "semillas_mejoran", "a12",
                 "p_holm", "signo", "t_def", "t_aj"]].round(4).to_string(index=False))
        print(k.round(2).to_string())
