"""
t18_sensibilidad_v2.py - T18 (E11): sensibilidad del despacho a los parametros de la bateria, uno a la vez alrededor
del modelo v2: c_pack in {100, 200, 300} USD/kWh, k_p in {1.0, 1.5, 2.0}, SoC_min in {0.10, 0.20, 0.30}.

Mismo protocolo que T17: NSGA-II+DE ajustado, 10 semillas seed_of(0..9), 60 000 evaluaciones, dia de prueba,
networks_v2. Cada variante se evalua con su PROPIO modelo (aqui no hay modelo "verdadero").
Por variante: soluciones TOPSIS y de minimo costo -> OF1..OF4, energia procesada por las baterias y ciclos
equivalentes completos (energia / (2 * sum E_b)); y los extremos del frente (min OF1, min OF4).
Cambios en % frente a la base (c_pack 200, k_p 1.5, SoC_min 0.20).

Uso:    python python\\t18_sensibilidad_v2.py --workers 4      (reanudable: un .npz por unidad en E11\\parts)
Salida: results_v2\\E11\\unidades_<red>.csv, resumen_<red>.csv
"""
import os
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import argparse
import dataclasses
import importlib
import multiprocessing as mp
import sys

import numpy as np
import pandas as pd

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

R2 = os.path.join(_ROOT, "results_v2")
OUT = os.path.join(R2, "E11")
NETS = ["medellin", "capurgana"]
ALGO, OP = "nsga2", "de"
N_SEEDS = 10
N_EVAL = 60_000
OF = ["OF1", "OF2", "OF3", "OF4"]
GRID = {"c_pack_usd_kwh": (100.0, 300.0), "k_p": (1.0, 2.0), "soc_min": (0.10, 0.30)}


def variants():
    import objectives_v2 as ov2
    base = ov2.ModelConfig(current_limit="base_case")
    v = {"base": base}
    for par, vals in GRID.items():
        for x in vals:
            v[f"{par}={x:g}"] = dataclasses.replace(base, **{par: x})
    return v


def unit(args):
    red, var, run = args
    part = os.path.join(OUT, "parts", f"{red}_{var}_r{run}.npz")
    if os.path.exists(part):
        return part
    import run_v2 as rv
    import tune_v2 as tv
    inst = importlib.import_module(f"networks_v2.{red}")
    ideal, nadir = rv.read_norm(R2, red, "E3")
    r = tv.run_unit_inst(ALGO, OP, rv.tuned_params(R2, ALGO, OP), inst, ideal, nadir, rv.seed_of(run), N_EVAL, R2,
                         cfg=variants()[var])
    X = r["X"][r["feas"]] if r["feas"].any() else r["X"]
    os.makedirs(os.path.dirname(part), exist_ok=True)
    np.savez(part.replace(".npz", ".tmp.npz"), X=X)
    os.replace(part.replace(".npz", ".tmp.npz"), part)
    return part


def analyze(red):
    import run_v2 as rv
    from objectives_v2_vec import evaluate_batch
    from t17_modelo_v2 import topsis
    inst = importlib.import_module(f"networks_v2.{red}")
    args = (inst.NETWORK, inst.PV_PROFILE_PU, inst.DEMAND_PROFILE_PU, inst.COST_PROFILE_PU)
    e_tot = sum(p * t for (_, _, p, t, _) in inst.NETWORK["batteries"])
    rows = []
    for var, cfg in variants().items():
        for run in range(N_SEEDS):
            X = np.load(os.path.join(OUT, "parts", f"{red}_{var}_r{run}.npz"))["X"]
            ev = evaluate_batch(X, *args, cfg)
            F = ev["F"]
            for rep, k in (("topsis", topsis(F)), ("min_costo", int(np.argmin(F[:, 0]))),
                           ("min_perdidas", int(np.argmin(F[:, 1])))):
                thr = float(np.abs(ev["P"][k]).sum())
                row = dict(red=red, variante=var, representante=rep, seed=rv.seed_of(run), n_front=len(X),
                           throughput_kwh=thr, ciclos_eq=thr / (2 * e_tot),
                           min_OF1=float(F[:, 0].min()), min_OF4=float(F[:, 3].min()))
                row.update({o: float(F[k, i]) for i, o in enumerate(OF)})
                rows.append(row)
    u = pd.DataFrame(rows)
    u.to_csv(os.path.join(OUT, f"unidades_{red}.csv"), index=False)
    cols = OF + ["throughput_kwh", "ciclos_eq", "min_OF1", "min_OF4"]
    s = u.groupby(["representante", "variante"], sort=False)[cols].mean()
    for rep in s.index.get_level_values(0).unique():
        ref = s.loc[(rep, "base")]
        for c in cols:
            s.loc[rep, f"{c}_vs_base_pct"] = ((100 * (s.loc[rep, c] - ref[c]) / ref[c]).to_numpy()
                                              if ref[c] != 0 else np.nan)
    s.reset_index().to_csv(os.path.join(OUT, f"resumen_{red}.csv"), index=False)
    return s


def main():
    ap = argparse.ArgumentParser(description="T18: sensibilidad a c_pack, k_p y SoC_min")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    jobs = [(red, var, run) for red in NETS for var in variants() for run in range(N_SEEDS)]
    with mp.get_context("spawn").Pool(a.workers) as pool:
        for i, p in enumerate(pool.imap_unordered(unit, jobs), 1):
            print(f"[E11 {i}/{len(jobs)}] {os.path.basename(p)}", flush=True)
    for red in NETS:
        s = analyze(red)
        print(red, s[["OF1", "OF4", "throughput_kwh", "ciclos_eq", "OF1_vs_base_pct", "OF4_vs_base_pct",
                      "throughput_kwh_vs_base_pct"]].round(3).to_string(), flush=True)


if __name__ == "__main__":
    main()
