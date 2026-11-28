"""
t08_anual_v2.py - T08 (E6) pasos 4-5: evaluacion anual sobre los 8 dias tipo (k-medoids de NASA POWER 2015-2024).

Por red y dia tipo k (instancia exact_front._load_net('<red>@k'): PV del dia, demanda y costo base):
  1. Tabla de pagos con el NLP (4 minimizaciones) -> normalizacion del dia (ideal/nadir = min/max por columna).
  2. Mejor MOEA ajustado de la red (mayor HV medio en E4\\<red>\\metrics.csv), 10 semillas seed_of(0..9), 60 000 eval.
  3. Frente exacto: malla epsilon N_GRID^3 (exact_front.run_grid), con arranques en caliente desde el MOEA del dia.
  4. Solucion TOPSIS (t17_modelo_v2.topsis) del frente exacto y de la union no dominada del MOEA (10 semillas).
Anual = 365 * sum_k peso_k * OF(TOPSIS_k). Dispersion entre dias: min, max y desviacion ponderada.
Los 3 dias de mayor peso son los de entrenamiento del ajuste (T06): la brecha del MOEA se reporta aparte para ellos
(columna entrenamiento) y para los 5 restantes (fuera de muestra).
Malla 10^3, como T04 (con una malla rala el HV exacto baja y el HV relativo del MOEA puede pasar de 1).

Uso:    python python\\t08_anual_v2.py --workers 4      (reanudable)
Salida: results_v2\\E6\\<red>@k\\ (payoff, MOEA, frente exacto), dias_<red>.csv, annual_<red>.csv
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
E6 = os.path.join(R2, "E6")
NETS = ["medellin", "capurgana"]
N_SEEDS = 10
N_EVAL = 60_000
N_GRID = 10           # igual que T04 (~1.1 s por punto: ~5 min por dia con 4 procesos)
N_TRAIN = 3            # t08_dias_tipo.py: entrenamiento = los 3 medoides de mayor peso (filas 0..2)
OF = ["OF1", "OF2", "OF3", "OF4"]


def best_algo(red):
    m = pd.read_csv(os.path.join(R2, "E4", red, "metrics.csv"))
    s = m.groupby(["algo", "op"]).hv.mean().sort_values(ascending=False)
    return s.index[0]


def n_days(red):
    return len(pd.read_csv(os.path.join(E6, f"dias_tipo_{red}.csv")))


def norm_of_day(name):
    import exact_front as ef
    import tune_v2 as tv
    d = os.path.join(E6, name)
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
    tag = os.path.join(E6, name, f"{algo}_{op}_s{rv.seed_of(run)}")
    if os.path.exists(tag + "_F.csv"):
        return tag
    ideal, nadir = norm_of_day(name)
    r = tv.run_unit_inst(algo, op, rv.tuned_params(R2, algo, op), ef._load_net(name), ideal, nadir,
                         rv.seed_of(run), N_EVAL, R2)
    pd.DataFrame(r["X"]).add_prefix("x").to_csv(tag + "_X.csv", index=False)
    pd.DataFrame(r["G"], columns=["G0", "G1"]).to_csv(tag + "_G.csv", index=False)
    json.dump(dict(algo=algo, op=op, seed=rv.seed_of(run), hv=r["hv"], tiempo_s=r["tiempo_s"],
                   n_feasible=r["n_feasible"]), open(tag + "_meta.json", "w"))
    pd.DataFrame(r["Fn"] * (nadir - ideal) + ideal, columns=OF).to_csv(tag + "_F.csv.tmp", index=False)
    os.replace(tag + "_F.csv.tmp", tag + "_F.csv")
    return tag


def nd(F):
    from pymoo.util.nds.non_dominated_sorting import NonDominatedSorting
    return F[NonDominatedSorting().do(F, only_non_dominated_front=True)]


def hv_norm(F, ideal, nadir):
    from pymoo.indicators.hv import HV
    Fn = (F - ideal) / (nadir - ideal)
    Fn = Fn[(Fn < 1.1).all(axis=1)]
    return float(HV(ref_point=np.full(4, 1.1))(Fn)) if len(Fn) else 0.0


def day_metrics(red, k, algo, op):
    import exact_front as ef
    import run_v2 as rv
    from t17_modelo_v2 import topsis
    name = f"{red}@{k}"
    d = os.path.join(E6, name)
    ideal, nadir = norm_of_day(name)
    Fe = pd.read_csv(os.path.join(d, "exact_front.csv"))[OF].to_numpy(float)
    runs = []
    for run in range(N_SEEDS):
        tag = os.path.join(d, f"{algo}_{op}_s{rv.seed_of(run)}")
        F = pd.read_csv(tag + "_F.csv").to_numpy(float)
        G = pd.read_csv(tag + "_G.csv").to_numpy(float)
        runs.append(F[(G <= rv.TOL_G).all(axis=1)])
    Fm = nd(np.vstack(runs))
    hv_e = hv_norm(Fe, ideal, nadir)
    hv_runs = [hv_norm(nd(F), ideal, nadir) if len(F) else 0.0 for F in runs]
    nm = ef._load_net(name)
    row = dict(red=red, k=k, fecha=nm.FECHA, peso=nm.PESO, entrenamiento=k < N_TRAIN, algo=algo, op=op,
               energia_pv_pu_h=float(sum(nm.PV_PROFILE_PU)), n_exacto=len(Fe), hv_exacto=hv_e,
               hv_rel_media=float(np.mean(hv_runs)) / hv_e, hv_rel_sd=float(np.std(hv_runs, ddof=1)) / hv_e,
               hv_rel_union=hv_norm(Fm, ideal, nadir) / hv_e)
    for src, F in (("exacto", Fe), ("moea", Fm)):
        j = topsis(F)
        row.update({f"{o}_{src}": float(F[j, i]) for i, o in enumerate(OF)})
    return row


def annual(days):
    rows = []
    for red, g in days.groupby("red", sort=False):
        w = g.peso.to_numpy() / g.peso.sum()
        for src in ("exacto", "moea"):
            for o in OF:
                v = g[f"{o}_{src}"].to_numpy()
                mu = float((w * v).sum())
                rows.append(dict(red=red, fuente=src, objetivo=o, anual=365 * mu, diario_ponderado=mu,
                                 diario_min=float(v.min()), diario_max=float(v.max()),
                                 diario_sd_ponderada=float(np.sqrt((w * (v - mu) ** 2).sum()))))
        for sub, gg in (("entrenamiento", g[g.entrenamiento]), ("fuera_de_muestra", g[~g.entrenamiento]),
                        ("todos", g)):
            ww = gg.peso / gg.peso.sum()
            rows.append(dict(red=red, fuente="hv_rel_moea", objetivo=sub, anual=np.nan,
                             diario_ponderado=float((ww * gg.hv_rel_media).sum()),
                             diario_min=float(gg.hv_rel_media.min()), diario_max=float(gg.hv_rel_media.max())))
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser(description="T08: evaluacion anual con dias tipo")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    import exact_front as ef
    import run_v2 as rv
    import tune_v2 as tv
    rv.cached_refdirs(R2, 200)
    best = {red: best_algo(red) for red in NETS}
    print("mejor MOEA ajustado por red (E4):", best, flush=True)
    names = [(red, f"{red}@{k}") for red in NETS for k in range(n_days(red))]
    for _, name in names:                       # tablas de pagos, en el proceso principal
        norm_of_day(name)
    jobs = [(name, *best[red], run) for red, name in names for run in range(N_SEEDS)]
    with mp.get_context("spawn").Pool(a.workers) as pool:
        for i, t in enumerate(pool.imap_unordered(moea_unit, jobs), 1):
            print(f"[E6 moea {i}/{len(jobs)}] {os.path.relpath(t, E6)}", flush=True)
    for red, name in names:
        d = os.path.join(E6, name)
        if not os.path.exists(os.path.join(d, "exact_front.csv")):
            ef.run_grid(ef._load_net(name), tv.default_cfg(), n=N_GRID, workers=a.workers, out=d)
    days = pd.DataFrame([day_metrics(red, int(name.split("@")[1]), *best[red]) for red, name in names])
    for red in NETS:
        days[days.red == red].to_csv(os.path.join(E6, f"dias_{red}.csv"), index=False)
        annual(days[days.red == red]).to_csv(os.path.join(E6, f"annual_{red}.csv"), index=False)
    print(annual(days).round(4).to_string(), flush=True)


if __name__ == "__main__":
    main()
