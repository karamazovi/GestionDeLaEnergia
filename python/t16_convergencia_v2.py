"""
t16_convergencia_v2.py - T16 (E10): convergencia de los MOEAs. Se estancan por debajo del frente exacto o les faltaba
presupuesto?

Diseno:
  - 5 configuraciones representativas con hiperparametros ajustados (E4\\best_params_final.csv): AGE-MOEA-II+DE (mejor
    en Medellin), NSGA-II+DE (mejor en Capurgana), MOEA/D+DE (descomposicion), NSGA-II+SBX (operador SBX) y MOPSO.
    SMS-EMOA queda fuera por costo (~1400 s por cada 60 000 evaluaciones con SBX).
  - Dia de prueba (perfil base de networks_v2), mismo modelo, normalizacion (norm\\<red>_final.csv) y HV (ref 1.1) que E3.
  - 5 semillas (seed_of(0..4) = las 5 primeras de E3/E4), 300 000 evaluaciones (5 x el presupuesto estandar).
  - Cada EVERY generaciones: HV del conjunto factible no dominado de la poblacion (archivo externo en MOPSO), con
    F y G reevaluados con el modelo v2; HV relativo = HV / HV del frente exacto (E2\\<red>\\metricas.csv).
ponytail: el registro reevalua la poblacion cada EVERY generaciones (+1/EVERY del costo); no cambia la trayectoria
  porque evaluate_batch no usa numeros aleatorios. MOPSO si cambia: su inercia baja lineal hasta n_gen_total, que
  ahora es 1500 y no 300, de modo que su curva no pasa por el resultado de E4 en 60 000.

Uso:    python python\\t16_convergencia_v2.py --workers 4      (reanudable: un CSV por unidad en E10\\parts)
Salida: results_v2\\E10\\conv_<red>.csv (curvas) y resumen_<red>.csv
"""
import os
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import argparse
import importlib
import multiprocessing as mp
import sys

import numpy as np
import pandas as pd

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from pymoo.core.callback import Callback   # noqa: E402

R2 = os.path.join(_ROOT, "results_v2")
OUT = os.path.join(R2, "E10")
PAIRS = [("agemoea2", "de"), ("nsga2", "de"), ("moead", "de"), ("nsga2", "sbx"), ("mopso", "na")]
NETS = ["medellin", "capurgana"]
N_SEEDS = 5
N_EVAL = 300_000
EVERY = 10
CHECK = (20_000, 60_000, 120_000, 300_000)


def hv_exact(red):
    return float(pd.read_csv(os.path.join(R2, "E2", red, "metricas.csv")).loc[0, "hv_exacto"])


def front_hv(X, inst, cfg, ideal, scale):
    """HV del subconjunto factible no dominado de X (normalizado, ref 1.1)."""
    import run_v2 as rv
    from objectives_v2_vec import evaluate_batch
    from pymoo.indicators.hv import HV
    from pymoo.util.nds.non_dominated_sorting import NonDominatedSorting
    r = evaluate_batch(X, inst.NETWORK, inst.PV_PROFILE_PU, inst.DEMAND_PROFILE_PU, inst.COST_PROFILE_PU, cfg)
    F = (r["F"] - ideal) / scale
    ok = (r["G"] <= rv.TOL_G).all(axis=1)
    if not ok.any():
        return 0.0, 0
    F = F[ok]
    F = F[NonDominatedSorting().do(F, only_non_dominated_front=True)]
    return float(HV(ref_point=np.full(4, rv.HV_REF))(F)), int(len(F))


class Recorder(Callback):
    def __init__(self, algo, inst, cfg, ideal, scale):
        super().__init__()
        self.algo, self.inst, self.cfg, self.ideal, self.scale, self.rows = algo, inst, cfg, ideal, scale, []

    def notify(self, algorithm):
        if algorithm.n_gen % EVERY:
            return
        if self.algo == "mopso":
            arch = getattr(algorithm, "_archive", None)
            X = None if arch is None else arch._X
        else:
            X = algorithm.pop.get("X")
        if X is None or len(X) == 0:
            return
        hv, n = front_hv(np.asarray(X), self.inst, self.cfg, self.ideal, self.scale)
        self.rows.append(dict(n_gen=int(algorithm.n_gen), n_eval=int(algorithm.evaluator.n_eval), hv=hv, n_front=n))


def unit(args):
    algo, op, red, run = args
    part = os.path.join(OUT, "parts", f"{red}_{algo}_{op}_r{run}.csv")
    if os.path.exists(part):
        return pd.read_csv(part)
    import run_v2 as rv
    import tune_v2 as tv
    inst = importlib.import_module(f"networks_v2.{red}")
    cfg = tv.default_cfg()
    ideal, nadir = rv.read_norm(R2, red, "E3")
    rec = Recorder(algo, inst, cfg, ideal, nadir - ideal)
    seed = rv.seed_of(run)
    r = tv.run_unit_inst(algo, op, rv.tuned_params(R2, algo, op), inst, ideal, nadir, seed, N_EVAL, R2,
                         cfg=cfg, callback=rec)
    rows = rec.rows + [dict(n_gen=-1, n_eval=r["n_eval"], hv=r["hv"], n_front=r["n_feasible"])]   # -1 = final
    df = pd.DataFrame(rows).assign(algo=algo, op=op, red=red, seed=seed, tiempo_s=r["tiempo_s"])
    df["hv_rel"] = df["hv"] / hv_exact(red)
    os.makedirs(os.path.dirname(part), exist_ok=True)
    df.to_csv(part + ".tmp", index=False)
    os.replace(part + ".tmp", part)
    return df


def at_budget(curve, b):
    """HV relativo del ultimo registro con n_eval <= b (curva de una unidad)."""
    c = curve[(curve.n_gen >= 0) & (curve.n_eval <= b)]
    return float(c.hv_rel.iloc[-1]) if len(c) else np.nan


def summarize(conv):
    rows = []
    for (red, algo, op), g in conv.groupby(["red", "algo", "op"], sort=False):
        per = {b: [at_budget(u, b) for _, u in g.groupby("seed")] for b in CHECK}
        inc = np.array(per[300_000]) - np.array(per[60_000])
        row = dict(red=red, algo=algo, op=op, n_seeds=g.seed.nunique())
        row.update({f"hv_rel_{b // 1000}k": float(np.mean(v)) for b, v in per.items()})
        row.update(inc_60_300_media=float(inc.mean()), inc_60_300_min=float(inc.min()),
                   inc_60_300_max=float(inc.max()), seeds_mejoran=int((inc > 1e-4).sum()),
                   brecha_300k=1.0 - float(np.mean(per[300_000])))
        rows.append(row)
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser(description="T16: convergencia de los MOEAs")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    import run_v2 as rv
    rv.cached_refdirs(R2, 200)
    # las unidades lentas primero (MOEA/D, AGE-MOEA-II) para no dejar un proceso solo al final
    jobs = [(al, op, red, run) for al, op in [PAIRS[2], PAIRS[0], PAIRS[1], PAIRS[3], PAIRS[4]]
            for red in NETS for run in range(N_SEEDS)]
    out = []
    with mp.get_context("spawn").Pool(a.workers) as pool:
        for i, df in enumerate(pool.imap_unordered(unit, jobs), 1):
            out.append(df)
            f = df[df.n_gen == -1].iloc[0]
            print(f"[E10 {i}/{len(jobs)}] {f.red} {f.algo}/{f.op} s{f.seed} HVrel={f.hv_rel:.4f} "
                  f"{f.tiempo_s:.0f}s", flush=True)
    conv = pd.concat(out, ignore_index=True)
    for red in NETS:
        c = conv[conv.red == red]
        c.to_csv(os.path.join(OUT, f"conv_{red}.csv"), index=False)
        summarize(c).to_csv(os.path.join(OUT, f"resumen_{red}.csv"), index=False)
    print(summarize(conv).round(4).to_string(), flush=True)


if __name__ == "__main__":
    main()
