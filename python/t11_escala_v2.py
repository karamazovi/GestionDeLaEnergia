"""
t11_escala_v2.py - T11 (E9) pasos 2-3: escalabilidad con n_bat en {3, 6, 9} (72, 144 y 216 variables).

Por red y n_bat (instancia exact_front._load_net('<red>#n'), dia de prueba):
  1. Tabla de pagos con el NLP -> normalizacion del escenario (ideal/nadir = min/max por columna).
  2. 5 configuraciones ajustadas (las de T16) x 10 semillas seed_of(0..9), 60 000 evaluaciones (presupuesto fijo).
  3. Frente exacto: malla 10^3 (exact_front.run_grid, como T04), arranques en caliente desde los MOEA del escenario.
Metricas: HV relativo por configuracion; tiempo por corrida MOEA y por punto NLP (t_nlp, t_relax); ranking de las 5
configuraciones por HV medio y su tau de Kendall frente a n_bat = 3.
Los hiperparametros se ajustaron con n_bat = 3 y no se reajustan (se declara).
Los tiempos se miden con WORKERS procesos en paralelo y sin otras corridas (esta etapa va sola y al final).
Delta t = 15 min (288 variables) queda fuera: el horizonte de 24 pasos esta fijo en objectives_v2, objectives_v2_vec,
ems_problem_v2 y el modelo Pyomo.

Uso:    python python\\t11_escala_v2.py --workers 4      (reanudable)
Salida: results_v2\\E9\\<red>#n\\ ..., escala_<red>.csv, ranking_<red>.csv
"""
import os
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import argparse
import json
import multiprocessing as mp
import sys

import numpy as np
import pandas as pd

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

R2 = os.path.join(_ROOT, "results_v2")
E9 = os.path.join(R2, "E9")
NETS = ["medellin", "capurgana"]
NBATS = [3, 6, 9]
PAIRS = [("moead", "de"), ("agemoea2", "de"), ("nsga2", "de"), ("nsga2", "sbx"), ("mopso", "na")]
N_SEEDS = 10
N_EVAL = 60_000
N_GRID = 10
OF = ["OF1", "OF2", "OF3", "OF4"]


def norm_of(name):
    import exact_front as ef
    import tune_v2 as tv
    d = os.path.join(E9, name)
    p = os.path.join(d, "payoff_nlp.csv")
    if not os.path.exists(p):
        os.makedirs(d, exist_ok=True)
        ef.payoff_table(ef._load_net(name), tv.default_cfg()).to_csv(p + ".tmp", index=False)
        os.replace(p + ".tmp", p)
    pay = pd.read_csv(p)[OF].to_numpy(float)
    return pay.min(axis=0), pay.max(axis=0)


def moea_unit(args):
    name, algo, op, run = args
    import exact_front as ef
    import run_v2 as rv
    import tune_v2 as tv
    tag = os.path.join(E9, name, f"{algo}_{op}_s{rv.seed_of(run)}")
    if os.path.exists(tag + "_F.csv"):
        return tag
    ideal, nadir = norm_of(name)
    r = tv.run_unit_inst(algo, op, rv.tuned_params(R2, algo, op), ef._load_net(name), ideal, nadir,
                         rv.seed_of(run), N_EVAL, R2)
    pd.DataFrame(r["X"]).add_prefix("x").to_csv(tag + "_X.csv", index=False)
    pd.DataFrame(r["G"], columns=["G0", "G1"]).to_csv(tag + "_G.csv", index=False)
    json.dump(dict(algo=algo, op=op, seed=rv.seed_of(run), hv=r["hv"], tiempo_s=r["tiempo_s"],
                   n_feasible=r["n_feasible"]), open(tag + "_meta.json", "w"))
    pd.DataFrame(r["Fn"] * (nadir - ideal) + ideal, columns=OF).to_csv(tag + "_F.csv.tmp", index=False)
    os.replace(tag + "_F.csv.tmp", tag + "_F.csv")
    return tag


def scenario_metrics(red, nb):
    import run_v2 as rv
    from t08_anual_v2 import hv_norm
    name = f"{red}#{nb}"
    d = os.path.join(E9, name)
    ideal, nadir = norm_of(name)
    Fe = pd.read_csv(os.path.join(d, "exact_front.csv"))[OF].to_numpy(float)
    raw = pd.read_csv(os.path.join(d, "exact_grid_raw.csv"))
    hv_e = hv_norm(Fe, ideal, nadir)
    rows = []
    for algo, op in PAIRS:
        for run in range(N_SEEDS):
            tag = os.path.join(d, f"{algo}_{op}_s{rv.seed_of(run)}")
            meta = json.load(open(tag + "_meta.json"))
            rows.append(dict(red=red, n_bat=nb, n_var=24 * nb, algo=algo, op=op, seed=meta["seed"],
                             hv_rel=meta["hv"] / hv_e, tiempo_s=meta["tiempo_s"], n_feasible=meta["n_feasible"]))
    ok = raw[raw.estado_nlp == "ok"]
    ex = dict(red=red, n_bat=nb, n_var=24 * nb, algo="exacto", op="nlp", hv_exacto=hv_e, n_exacto=len(Fe),
              n_nlp_ok=len(ok), t_nlp_mediana_s=float(ok.t_nlp.median()), t_nlp_p95_s=float(ok.t_nlp.quantile(0.95)),
              t_relax_mediana_s=float(raw.t_relax.median()),
              t_total_cpu_s=float(raw.t_nlp.sum() + raw.t_relax.sum()), gap_max=float(ok.gap.max()))
    return pd.DataFrame(rows), ex


def main():
    ap = argparse.ArgumentParser(description="T11: escalabilidad con n_bat")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    import exact_front as ef
    import run_v2 as rv
    import tune_v2 as tv
    from scipy.stats import kendalltau
    rv.cached_refdirs(R2, 200)
    names = [(red, nb, f"{red}#{nb}") for red in NETS for nb in NBATS]
    for _, _, name in names:
        norm_of(name)
    jobs = [(name, al, op, run) for _, _, name in names for al, op in PAIRS for run in range(N_SEEDS)]
    with mp.get_context("spawn").Pool(a.workers) as pool:
        for i, t in enumerate(pool.imap_unordered(moea_unit, jobs), 1):
            print(f"[E9 moea {i}/{len(jobs)}] {os.path.relpath(t, E9)}", flush=True)
    for _, _, name in names:
        d = os.path.join(E9, name)
        if not os.path.exists(os.path.join(d, "exact_front.csv")):
            ef.run_grid(ef._load_net(name), tv.default_cfg(), n=N_GRID, workers=a.workers, out=d)
    for red in NETS:
        units, exs = [], []
        for nb in NBATS:
            u, ex = scenario_metrics(red, nb)
            units.append(u)
            exs.append(ex)
        u = pd.concat(units)
        u.to_csv(os.path.join(E9, f"unidades_{red}.csv"), index=False)
        s = u.groupby(["n_bat", "n_var", "algo", "op"]).agg(hv_rel_media=("hv_rel", "mean"), hv_rel_sd=("hv_rel", "std"),
                                                            tiempo_s_media=("tiempo_s", "mean")).reset_index()
        pd.concat([s, pd.DataFrame(exs)], ignore_index=True).to_csv(os.path.join(E9, f"escala_{red}.csv"), index=False)
        piv = s.pivot_table(index=["algo", "op"], columns="n_bat", values="hv_rel_media")
        rk = pd.DataFrame([dict(red=red, n_bat=nb, tau_vs_3=kendalltau(piv[3], piv[nb])[0],
                                orden=" > ".join(f"{a}+{o}" for a, o in piv[nb].sort_values(ascending=False).index))
                           for nb in NBATS])
        rk.to_csv(os.path.join(E9, f"ranking_{red}.csv"), index=False)
        print(pd.concat([s, pd.DataFrame(exs)]).round(4).to_string(), "\n", rk.to_string(), flush=True)


if __name__ == "__main__":
    main()
