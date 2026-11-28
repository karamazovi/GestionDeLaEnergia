"""
t03_resumen.py - Resumen del piloto (T03): HV por (red, algo, op), verificacion de aceptacion y
diagnostico de la reparacion ciclica.

Uso: python python\\t03_resumen.py [--out results_v2] [--exp pilot]
Escribe <out>\\<exp>\\resumen.csv y <out>\\<exp>\\diagnostico_reparacion.csv.
"""
import argparse
import glob
import json
import os
import sys

import numpy as np
import pandas as pd

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import objectives_v2 as ov2   # noqa: E402
from run_v2 import load_net, TOL_G   # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(_HERE, "..", "results_v2"))
    ap.add_argument("--exp", default="pilot")
    a = ap.parse_args()
    base = os.path.abspath(os.path.join(a.out, a.exp))

    metas = []
    for f in glob.glob(os.path.join(base, "*", "*_meta.json")):
        metas.append(json.load(open(f)))
    if not metas:
        raise SystemExit(f"No hay *_meta.json en {base}")
    m = pd.DataFrame(metas)

    g = m.groupby(["red", "algo", "op"])
    res = g.agg(n_runs=("seed", "count"), hv_media=("hv", "mean"), hv_std=("hv", "std"),
                n_sol=("n_sol", "sum"), n_feasible=("n_feasible", "sum"),
                n_soc_terminal_viol=("n_soc_terminal_viol", "sum"),
                tiempo_medio_s=("tiempo_s", "mean")).reset_index()
    res.to_csv(os.path.join(base, "resumen.csv"), index=False)
    print(res.to_string(index=False))

    # aceptacion: 0 violaciones de SoC terminal y todas factibles
    mal = m[(m.n_soc_terminal_viol > 0) | (m.n_feasible < m.n_sol)]
    if mal.empty:
        print("ACEPTACION OK")
    else:
        print("ACEPTACION FALLA en:")
        print(mal[["red", "algo", "op", "seed", "n_sol", "n_feasible", "n_soc_terminal_viol"]].to_string(index=False))

    # diagnostico de la reparacion ciclica sobre las soluciones factibles
    rows = []
    cache = {}
    for (red, algo, op), grp in g:
        pct, p23, p23abs = [], [], []
        for _, r in grp.iterrows():
            if red not in cache:
                cache[red] = load_net(red, r["cfg"])
            net, pv, dem, cost, cfg = cache[red]
            tag = os.path.join(base, red, f"{algo}_{op}_s{int(r['seed'])}")
            X = pd.read_csv(tag + "_X.csv").to_numpy()
            G = pd.read_csv(tag + "_G.csv").to_numpy()
            for x in X[(G <= TOL_G).all(axis=1)]:
                P = ov2.evaluate(x, net, pv, dem, cost, cfg)["P"]     # (n_bat, 24), P<0 = carga
                ch = np.maximum(-P, 0.0)
                if ch.sum() > 0:
                    pct.append(100.0 * ch[:, 20:24].sum() / ch.sum())
                p23.append(P[:, 23].mean())
                p23abs.append(np.abs(P[:, 23]).mean())
        rows.append(dict(red=red, algo=algo, op=op, n_factibles=len(p23),
                         pct_carga_h20_23=np.mean(pct) if pct else np.nan,
                         p_media_h23_kw=np.mean(p23) if p23 else np.nan,
                         p_abs_media_h23_kw=np.mean(p23abs) if p23abs else np.nan))
    d = pd.DataFrame(rows)
    d.to_csv(os.path.join(base, "diagnostico_reparacion.csv"), index=False)
    print(d.to_string(index=False))


if __name__ == "__main__":
    main()
