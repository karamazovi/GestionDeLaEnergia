"""T04 etapa B: métricas del frente exacto. Uso: python python\\t04_metricas.py --network all [--dir <carpeta base>]
Guarda <dir>\\<red>\\metricas.csv (HV con normalización final y ref 1.1, % del piloto dominado,
gap máx/mediana/p95, certificados, validación de 5 puntos |OF-f|/f < 0.5 %)."""
import argparse
import glob
import os
import sys

import numpy as np
import pandas as pd
from pymoo.indicators.hv import HV

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import exact_front as ef  # noqa: E402

OF = ["OF1", "OF2", "OF3", "OF4"]
ROOT = ef._ROOT


def pilot_F(red, exps=("pilot", "E3")):
    """F físicas factibles de los MOEA (piloto y/o E3). Arreglo (0, 4) si todavía no hay corridas."""
    out = [np.empty((0, 4))]
    for exp in exps:
        for fF in sorted(glob.glob(os.path.join(ROOT, "results_v2", exp, red, "*_F.csv"))):
            F = pd.read_csv(fF).to_numpy(float)
            G = pd.read_csv(fF[:-6] + "_G.csv").to_numpy(float)
            out.append(F[(G <= 1e-9).all(axis=1)])
    return np.vstack(out)


def metricas(red, base=None):
    d = os.path.join(base or os.path.join(ROOT, "results_v2", "E2"), red)
    raw = pd.read_csv(os.path.join(d, "exact_grid_raw.csv"))
    fr = pd.read_csv(os.path.join(d, "exact_front.csv"))
    fin = pd.read_csv(os.path.join(ROOT, "results_v2", "norm", f"{red}_final.csv")).set_index("tipo")
    ideal, nadir = fin.loc["ideal", OF].to_numpy(float), fin.loc["nadir", OF].to_numpy(float)
    F = fr[OF].to_numpy(float)
    Fn = (F - ideal) / (nadir - ideal)
    r = dict(red=red, n_puntos=len(raw), n_relax_infactible=int(raw.estado_relax.isin(["infeasible", "infeasible_inaccurate"]).sum()),
             n_nlp_ok=int((raw.estado_nlp == "ok").sum()), n_sin_factible=int((raw.estado_nlp == "sin_factible").sum()),
             n_frente=len(fr))
    r["hv_exacto"] = float(HV(ref_point=np.full(4, 1.1))(Fn[(Fn < 1.1).all(axis=1)])) if len(Fn) else 0.0
    r["min_norm_exacto"] = float(Fn.min())
    r["bajo_ideal_final"] = bool((Fn < -1e-9).any())     # si True: actualizar el ideal con t03_normalizacion_final.py
    P = pilot_F(red)[:, :3]
    E = F[:, :3]
    for tag, tol in (("0", 0.0), ("1e-6", 1e-6)):
        dom = [(np.all(E <= p * (1 + tol) + 0.0, axis=1)).any() for p in P]
        r[f"pct_piloto_dominado_tol{tag}"] = 100.0 * float(np.mean(dom)) if len(P) else float("nan")
    r["n_piloto"] = len(P)
    ok = raw[raw.estado_nlp == "ok"]
    g = ok.gap.to_numpy(float)
    r.update(gap_max=float(g.max()), gap_mediana=float(np.median(g)), gap_p95=float(np.percentile(g, 95)),
             n_certificados_1e6=int((np.abs(g) < 1e-6).sum()), n_gap_ok=len(g))
    # validación de 5 puntos del frente: |OF - f| / f en f1..f3
    pick = fr.iloc[np.unique(np.linspace(0, len(fr) - 1, 5).round().astype(int))]
    errs = [abs(pick[f"OF{i}"] - pick[f"f{i}"]) / pick[f"f{i}"] for i in (1, 2, 3)]
    r["val5_max_err_rel"] = float(pd.concat(errs).max())
    r["val5_ok_0.5pct"] = bool(r["val5_max_err_rel"] < 5e-3)
    r["t_relax_medio"] = float(raw.t_relax.mean()); r["t_nlp_medio"] = float(raw.t_nlp.mean())
    pd.DataFrame([r]).to_csv(os.path.join(d, "metricas.csv"), index=False)
    return r


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--network", default="all")
    ap.add_argument("--dir", default=None)
    a = ap.parse_args()
    for red in (["medellin", "capurgana"] if a.network == "all" else [a.network]):
        print(red, metricas(red, a.dir))
