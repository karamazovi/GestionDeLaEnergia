"""
t17_modelo_v2.py - T17 (E1b): cuanto cambia el despacho optimo el modelo de bateria corregido?

Se optimiza con cada variante del modelo y las soluciones se REEVALUAN con el modelo v2 (la referencia):
  v2                   SoC terminal ciclico + rainflow/Woehler + calendario (el del articulo)
  sin_terminal         v2 sin SoC terminal (terminal="none")
  lineal               v2 con degradacion lineal en DoD (battery_model="linear")
  sin_terminal_lineal  las dos simplificaciones
  v1                   objectives_v2.LEGACY (SoC_min 0.10, sin terminal, lineal, C_rep fijo, sin restricciones)
Todas sobre networks_v2 (datos corregidos en T01), dia de prueba, NSGA-II+DE con los hiperparametros ajustados
(E4\\best_params_final.csv), 10 semillas seed_of(0..9), 60 000 evaluaciones.
NSGA-II es invariante a escalas afines por objetivo (dominancia + crowding normalizado por frente), de modo que se usa
la misma normalizacion (norm\\<red>_final.csv) en todas las variantes.

Metricas por variante (reevaluadas con v2; la reparacion del SoC terminal de v2 puede cambiar el despacho):
  - HV del frente reevaluado (normalizacion de E3) / HV del frente v2 de la misma semilla.
  - Solucion TOPSIS (pesos iguales, sobre los F declarados por la variante): OF1..OF4 declarados y reales, energia
    procesada por las baterias y deficit de energia al final del dia (sum_b E_b * (SoC_0 - SoC_24)) segun la variante.

Uso:    python python\\t17_modelo_v2.py --workers 4       (reanudable: un .npz por unidad en E1b\\parts)
Salida: results_v2\\E1b\\unidades_<red>.csv, resumen_<red>.csv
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
OUT = os.path.join(R2, "E1b")
NETS = ["medellin", "capurgana"]
ALGO, OP = "nsga2", "de"
N_SEEDS = 10
N_EVAL = 60_000
OF = ["OF1", "OF2", "OF3", "OF4"]


def variants():
    import objectives_v2 as ov2
    v2 = ov2.ModelConfig(current_limit="base_case")
    return {"v2": v2,
            "sin_terminal": dataclasses.replace(v2, terminal="none"),
            "lineal": dataclasses.replace(v2, battery_model="linear"),
            "sin_terminal_lineal": dataclasses.replace(v2, terminal="none", battery_model="linear"),
            "v1": ov2.LEGACY}


def topsis(F):
    """Indice de la solucion TOPSIS (minimizacion, pesos iguales, normalizacion vectorial)."""
    F = np.asarray(F, float)
    n = np.linalg.norm(F, axis=0)
    V = F / np.where(n > 0, n, 1.0)
    best, worst = V.min(axis=0), V.max(axis=0)
    dp, dm = np.linalg.norm(V - best, axis=1), np.linalg.norm(V - worst, axis=1)
    return int(np.argmax(dm / np.where(dp + dm > 0, dp + dm, 1.0)))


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
    np.savez(part.replace(".npz", ".tmp.npz"), X=X, tiempo_s=r["tiempo_s"])
    os.replace(part.replace(".npz", ".tmp.npz"), part)
    return part


def analyze(red):
    import run_v2 as rv
    from objectives_v2_vec import evaluate_batch
    from pymoo.indicators.hv import HV
    from pymoo.util.nds.non_dominated_sorting import NonDominatedSorting
    inst = importlib.import_module(f"networks_v2.{red}")
    args = (inst.NETWORK, inst.PV_PROFILE_PU, inst.DEMAND_PROFILE_PU, inst.COST_PROFILE_PU)
    E = np.array([p * t for (_, _, p, t, _) in inst.NETWORK["batteries"]])
    ideal, nadir = rv.read_norm(R2, red, "E3")
    V = variants()
    rows = []
    for run in range(N_SEEDS):
        hv_v2 = None
        for var in V:     # v2 primero (orden del dict)
            X = np.load(os.path.join(OUT, "parts", f"{red}_{var}_r{run}.npz"))["X"]
            dec = evaluate_batch(X, *args, V[var])           # lo que cree la variante
            true = evaluate_batch(X, *args, V["v2"])         # lo que pasa segun v2
            Fn = (true["F"] - ideal) / (nadir - ideal)
            ok = (true["G"] <= rv.TOL_G).all(axis=1)
            Fo = Fn[ok]
            hv = float(HV(ref_point=np.full(4, rv.HV_REF))(
                Fo[NonDominatedSorting().do(Fo, only_non_dominated_front=True)])) if ok.any() else 0.0
            hv_v2 = hv if var == "v2" else hv_v2
            for rep, k in (("topsis", topsis(dec["F"])), ("min_costo", int(np.argmin(dec["F"][:, 0]))),
                           ("min_perdidas", int(np.argmin(dec["F"][:, 1])))):
                row = dict(red=red, variante=var, representante=rep, seed=rv.seed_of(run), n_front=len(X),
                           frac_factible_v2=float(ok.mean()), hv_v2eval=hv, hv_rel_v2=hv / hv_v2,
                           throughput_kwh=float(np.abs(dec["P"][k]).sum()),
                           throughput_v2_kwh=float(np.abs(true["P"][k]).sum()),
                           deficit_soc_kwh=float((E * (dec["soc"][k, :, 0] - dec["soc"][k, :, 24])).sum()))
                row.update({f"{o}_declarado": float(dec["F"][k, i]) for i, o in enumerate(OF)})
                row.update({f"{o}_real": float(true["F"][k, i]) for i, o in enumerate(OF)})
                rows.append(row)
    u = pd.DataFrame(rows)
    u.to_csv(os.path.join(OUT, f"unidades_{red}.csv"), index=False)
    num = [c for c in u.columns if c not in ("red", "variante", "representante", "seed")]
    s = u.groupby(["representante", "variante"], sort=False)[num].mean()
    for rep in s.index.get_level_values(0).unique():
        ref = s.loc[(rep, "v2")]
        for o in OF:
            s.loc[rep, f"{o}_error_declarado_pct"] = (100 * (s.loc[rep, f"{o}_declarado"] - s.loc[rep, f"{o}_real"])
                                                      / s.loc[rep, f"{o}_real"]).to_numpy()
            s.loc[rep, f"{o}_real_vs_v2_pct"] = (100 * (s.loc[rep, f"{o}_real"] - ref[f"{o}_real"])
                                                 / ref[f"{o}_real"]).to_numpy()
        s.loc[rep, "throughput_vs_v2_pct"] = ((100 * (s.loc[rep, "throughput_kwh"] - ref["throughput_kwh"])
                                               / ref["throughput_kwh"]).to_numpy()
                                              if ref["throughput_kwh"] > 0 else np.nan)
    s.reset_index().to_csv(os.path.join(OUT, f"resumen_{red}.csv"), index=False)
    return s


def soc_topsis(red):
    """SoC agregado (energia almacenada / energia instalada, h = 0..24) de la solucion TOPSIS de cada variante y
    semilla, segun el modelo de la propia variante. Salida: E1b\\soc_topsis_<red>.csv (para la figura de T12)."""
    import run_v2 as rv
    from objectives_v2_vec import evaluate_batch
    inst = importlib.import_module(f"networks_v2.{red}")
    args = (inst.NETWORK, inst.PV_PROFILE_PU, inst.DEMAND_PROFILE_PU, inst.COST_PROFILE_PU)
    E = np.array([p * t for (_, _, p, t, _) in inst.NETWORK["batteries"]])
    rows = []
    for var, cfg in variants().items():
        for run in range(N_SEEDS):
            X = np.load(os.path.join(OUT, "parts", f"{red}_{var}_r{run}.npz"))["X"]
            ev = evaluate_batch(X, *args, cfg)
            k = topsis(ev["F"])
            soc = (E[:, None] * ev["soc"][k]).sum(axis=0) / E.sum()      # (25,)
            rows += [dict(red=red, variante=var, seed=rv.seed_of(run), h=h, soc=float(s)) for h, s in enumerate(soc)]
    pd.DataFrame(rows).to_csv(os.path.join(OUT, f"soc_topsis_{red}.csv"), index=False)


def main():
    ap = argparse.ArgumentParser(description="T17: efecto del modelo de bateria corregido")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    jobs = [(red, var, run) for red in NETS for var in variants() for run in range(N_SEEDS)]
    with mp.get_context("spawn").Pool(a.workers) as pool:
        for i, p in enumerate(pool.imap_unordered(unit, jobs), 1):
            print(f"[E1b {i}/{len(jobs)}] {os.path.basename(p)}", flush=True)
    for red in NETS:
        s = analyze(red)
        print(red, s[["hv_rel_v2", "frac_factible_v2", "throughput_kwh", "deficit_soc_kwh", "OF1_error_declarado_pct",
                      "OF4_error_declarado_pct", "OF1_real_vs_v2_pct"]].round(3).to_string(), flush=True)


if __name__ == "__main__":
    main()
