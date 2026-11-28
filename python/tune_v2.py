"""
tune_v2.py - T06 (E4): ajuste de hiperparametros con optuna (TPE) por algoritmo y operador.

Uso (desde la raiz del proyecto):
    python python\\tune_v2.py --algo nsga2 --op sbx --trials 150 --n-eval 20000 --workers 4 --out results_v2\\E4

Diseno:
  - Instancias de entrenamiento: 3 dias tipo (results_v2\\E6\\dias_entrenamiento_<red>.csv, perfil PV en p.u. STC)
    x 2 redes = 6. Cada una es la red de networks_v2 con PV_PROFILE_PU reemplazado por el del dia; demanda y
    costo son los de la red base (supuesto declarado en T08). El dia de prueba (perfil base de Montano) no se usa.
  - Trial n corre UNA unidad de --n-eval evaluaciones en la instancia n mod 6 (red = n%2, dia = n//2 % 3),
    semilla 1000+n, inicializacion mixta y manejo de restricciones de run_v2. Valor = HV del frente factible
    normalizado con ideal/nadir de ESA instancia (tabla de pagos del NLP exacto, exact_front), ref 1.1. Se maximiza.
  - Estudio persistente en SQLite (<out>\\optuna_<algo>_<op>.db): reanudable; --workers = procesos sobre el mismo estudio.
  - Al terminar, actualiza <out>\\best_params.csv (una fila por algo/op).
ponytail: TPESampler(seed=0) por proceso haria que todos los workers propongan los mismos puntos de arranque;
  la semilla es worker_id + 7919*trials_ya_completos (un solo worker y estudio nuevo: seed=0).
  El ruido entre instancias (6 distintas) lo promedia TPE; no se repite cada config en las 6.
"""
# un hilo BLAS por proceso (antes de importar numpy)
import os
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import argparse
import datetime
import json
import math
import multiprocessing as mp
import sys
import time
import types

import numpy as np
import pandas as pd

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import optuna                                                      # noqa: E402
from pymoo.algorithms.moo.age2 import AGEMOEA2                     # noqa: E402
from pymoo.algorithms.moo.moead import MOEAD                       # noqa: E402
from pymoo.algorithms.moo.nsga2 import NSGA2                       # noqa: E402
from pymoo.algorithms.moo.nsga3 import NSGA3                       # noqa: E402
from pymoo.algorithms.moo.rvea import RVEA                         # noqa: E402
from pymoo.algorithms.moo.sms import SMSEMOA                       # noqa: E402
from pymoo.core.population import Population                       # noqa: E402
from pymoo.indicators.hv import HV                                 # noqa: E402
from pymoo.operators.crossover.dex import DEX                      # noqa: E402
from pymoo.operators.crossover.sbx import SBX                      # noqa: E402
from pymoo.operators.mutation.pm import PM                         # noqa: E402
from pymoo.optimize import minimize                                # noqa: E402
from pymoo.util.nds.non_dominated_sorting import NonDominatedSorting   # noqa: E402

import run_v2 as rv                                                # noqa: E402  (no ejecuta main)
import objectives_v2 as ov2                                        # noqa: E402
from ems_problem_v2 import EMSProblemV2Batch                       # noqa: E402
from objectives_v2_vec import evaluate_batch                       # noqa: E402

OF = rv.OF
NETS = rv.NETS
POP = 200                      # fijo, no se ajusta
N_INST = 6
ALGOS = ["nsga2", "nsga3", "moead", "rvea", "agemoea2", "smsemoa", "mopso"]
OPS = ["sbx", "de", "na"]
PM_RANGE = (0.5 / 72, 5 / 72)


# ------------------------------------------------------------------ instancias
def make_instance(red, idx_dia):
    """Modulo-like (NETWORK, PV_PROFILE_PU, DEMAND_PROFILE_PU, COST_PROFILE_PU, STRUCTURAL_OVERCURRENT) de la
    red `red` con el PV del dia de entrenamiento `idx_dia` (0..2); demanda y costo, los base de la red."""
    import importlib
    base = importlib.import_module(f"networks_v2.{red}")
    df = pd.read_csv(os.path.join(_ROOT, "results_v2", "E6", f"dias_entrenamiento_{red}.csv"))
    pv = [float(df.loc[idx_dia, f"pv_h{h:02d}"]) for h in range(24)]
    m = types.ModuleType(f"networks_v2.{red}_d{idx_dia}")
    m.NETWORK = base.NETWORK
    m.PV_PROFILE_PU = pv
    m.DEMAND_PROFILE_PU = list(base.DEMAND_PROFILE_PU)
    m.COST_PROFILE_PU = list(base.COST_PROFILE_PU)
    m.STRUCTURAL_OVERCURRENT = getattr(base, "STRUCTURAL_OVERCURRENT", {})
    return m


def instance_of_trial(n):
    """trial -> (red, dia): alterna redes y recorre los 3 dias."""
    k = n % N_INST
    return NETS[k % 2], k // 2


def default_cfg():
    return ov2.ModelConfig(current_limit="base_case")


def norm_for(red, idx_dia, norm_dir):
    """(ideal, nadir) de la instancia; tabla de pagos del NLP exacto (4 minimizaciones), en cache de disco.
    OF reevaluados con objectives_v2.evaluate (payoff_table ya lo hace). Ideal/nadir = min/max por columna."""
    p = os.path.join(norm_dir, f"{red}_d{idx_dia}.csv")
    if not os.path.exists(p):
        import exact_front as ef
        df = ef.payoff_table(make_instance(red, idx_dia), default_cfg())
        pay = df[OF].to_numpy(float)
        rows = [dict(tipo=f"pago_{r.min_f}", **{o: r[o] for o in OF}, G0=r.G0, G1=r.G1)
                for _, r in df.iterrows()]
        rows.append(dict(tipo="ideal", **dict(zip(OF, pay.min(axis=0)))))
        rows.append(dict(tipo="nadir", **dict(zip(OF, pay.max(axis=0)))))
        os.makedirs(norm_dir, exist_ok=True)
        tmp = f"{p}.{os.getpid()}.tmp"
        pd.DataFrame(rows).to_csv(tmp, index=False)
        os.replace(tmp, p)
    d = pd.read_csv(p).set_index("tipo")
    return d.loc["ideal", OF].to_numpy(float), d.loc["nadir", OF].to_numpy(float)


# ------------------------------------------------------------------ algoritmos
def suggest(trial, algo, op):
    """Espacio de busqueda (T06). Devuelve dict de hiperparametros."""
    p = {}
    if algo == "mopso":
        p["w_max"] = trial.suggest_float("w_max", 0.5, 1.0)
        p["w_min"] = trial.suggest_float("w_min", 0.1, 0.5)   # <= 0.5 <= w_max, luego w_min <= w_max
        p["c1"] = trial.suggest_float("c1", 0.5, 2.5)
        p["c2"] = trial.suggest_float("c2", 0.5, 2.5)
        return p
    if op == "sbx":
        p["eta_c"] = trial.suggest_float("eta_c", 5, 30)
        p["p_c"] = trial.suggest_float("p_c", 0.6, 1.0)
    elif op == "de":
        p["F"] = trial.suggest_float("F", 0.2, 0.9)
        p["CR"] = trial.suggest_float("CR", 0.1, 1.0)
    else:
        raise ValueError(op)
    p["eta_m"] = trial.suggest_float("eta_m", 5, 50)
    p["p_m"] = trial.suggest_float("p_m", *PM_RANGE)
    if algo == "moead":
        p["n_neighbors"] = trial.suggest_categorical("n_neighbors", [10, 20, 30, 50])
        p["prob_neighbor_mating"] = trial.suggest_float("prob_neighbor_mating", 0.7, 1.0)
    return p


def build_algo(algo, op, p, xu, seed, outdir, n_eval):
    """Misma construccion que run_v2.build_algo_e3 pero con los hiperparametros p (pop fija = POP)."""
    smp = lambda n: Population.new("X", rv.make_x0(n, xu, seed))
    if algo == "mopso":
        alg = rv.MOPSOMixed(rv.make_x0(POP, xu, seed), pop_size=POP, archive_size=POP,
                            w_init=p["w_max"], w_final=p["w_min"], c1=p["c1"], c2=p["c2"])
        alg._store_n_gen_total(int(np.ceil(n_eval / POP)))
        return alg
    pm = PM(eta=p["eta_m"], prob=p["p_m"])
    cx = SBX(eta=p["eta_c"], prob=p["p_c"]) if op == "sbx" else DEX(F=p["F"], CR=p["CR"], variant="bin", n_diffs=1)
    if algo == "nsga2":
        return NSGA2(pop_size=POP, sampling=smp(POP), crossover=cx, mutation=pm, eliminate_duplicates=True)
    if algo == "agemoea2":
        return AGEMOEA2(pop_size=POP, sampling=smp(POP), crossover=cx, mutation=pm, eliminate_duplicates=True)
    if algo == "smsemoa":
        return SMSEMOA(pop_size=POP, sampling=smp(POP), crossover=cx, mutation=pm, eliminate_duplicates=True)
    rds = rv.cached_refdirs(outdir, POP)
    n = len(rds)
    if algo == "nsga3":
        return NSGA3(ref_dirs=rds, pop_size=n, sampling=smp(n), crossover=cx, mutation=pm,
                     eliminate_duplicates=True)
    if algo == "rvea":
        return RVEA(ref_dirs=rds, sampling=smp(n), crossover=cx, mutation=pm, eliminate_duplicates=True)
    if algo == "moead":
        return MOEAD(ref_dirs=rds, n_neighbors=int(p["n_neighbors"]), decomposition=None,
                     prob_neighbor_mating=p["prob_neighbor_mating"], sampling=smp(n), crossover=cx, mutation=pm)
    raise ValueError(algo)


def run_unit(algo, op, p, red, dia, seed, n_eval, norm_dir, cache_dir):
    """Una unidad en un dia de entrenamiento; devuelve (hv, n_feasible, n_sol, tiempo_s)."""
    ideal, nadir = norm_for(red, dia, norm_dir)
    r = run_unit_inst(algo, op, p, make_instance(red, dia), ideal, nadir, seed, n_eval, cache_dir)
    return r["hv"], r["n_feasible"], r["n_sol"], r["tiempo_s"]


def run_unit_inst(algo, op, p, inst, ideal, nadir, seed, n_eval, cache_dir, cfg=None, callback=None):
    """Una unidad en cualquier instancia (modulo-like con NETWORK y perfiles). Replica run_v2.unit_task (E3).
    Devuelve dict con Fn (normalizado), X, G, feas, hv, n_feasible, n_sol, tiempo_s."""
    net, pv, dem, cost = inst.NETWORK, inst.PV_PROFILE_PU, inst.DEMAND_PROFILE_PU, inst.COST_PROFILE_PU
    cfg = cfg or default_cfg()
    scale = nadir - ideal
    prob = EMSProblemV2Batch(net, pv, dem, cost, cfg, ideal, scale)
    alg = build_algo(algo, op, p, prob.xu, seed, cache_dir, n_eval)
    term = ("n_eval", n_eval + (alg.pop_size if algo == "rvea" else 0))   # RVEA cuenta la inicial como generacion
    np.random.seed(seed)
    t0 = time.perf_counter()
    kw = dict(seed=seed, verbose=False, **({"callback": callback} if callback is not None else {}))
    if algo in rv.PENALIZED:
        res = minimize(rv.PenalizedProblemBatch(prob), alg, term, **kw)
        Xp = res.algorithm._archive._X if algo == "mopso" else res.pop.get("X")
        r = evaluate_batch(Xp, net, pv, dem, cost, cfg)
        Fn, G, X = (r["F"] - ideal) / scale, r["G"], Xp
        ok = (G <= rv.TOL_G).all(axis=1)
        if ok.any():
            idx = np.where(ok)[0]
            idx = idx[NonDominatedSorting().do(Fn[idx], only_non_dominated_front=True)]
            Fn, G, X = Fn[idx], G[idx], X[idx]
    else:
        res = minimize(prob, alg, term, **kw)
        opt = res.opt if res.opt is not None else res.pop
        Fn, G, X = opt.get("F"), opt.get("G"), opt.get("X")
        if G is None or G.size == 0:
            G = np.zeros((len(Fn), 2))
        if algo == "rvea":
            ok = (G <= rv.TOL_G).all(axis=1)
            if ok.any():
                idx = np.where(ok)[0]
                idx = idx[NonDominatedSorting().do(Fn[idx], only_non_dominated_front=True)]
                Fn, G, X = Fn[idx], G[idx], X[idx]
    dt = time.perf_counter() - t0
    feas = (G <= rv.TOL_G).all(axis=1)
    hv = float(HV(ref_point=np.full(4, rv.HV_REF))(Fn[feas])) if feas.any() else 0.0
    return dict(Fn=Fn, X=X, G=G, feas=feas, hv=hv, n_feasible=int(feas.sum()), n_sol=int(len(Fn)), tiempo_s=dt,
                n_eval=int(res.algorithm.evaluator.n_eval))


# ------------------------------------------------------------------ optuna
def study_paths(out, algo, op):
    return os.path.join(out, f"optuna_{algo}_{op}.db")


def make_storage(out, algo, op):
    url = "sqlite:///" + study_paths(out, algo, op).replace("\\", "/")
    return optuna.storages.RDBStorage(url, engine_kwargs={"connect_args": {"timeout": 120}})


def worker(args):
    algo, op, out, norm_dir, n_eval, n_trials, wid, seed0 = args
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    study = optuna.load_study(study_name=f"{algo}_{op}", storage=make_storage(out, algo, op),
                              sampler=optuna.samplers.TPESampler(seed=seed0 + wid))
    cache_dir = os.path.join(out, "cache")

    def objective(trial):
        p = suggest(trial, algo, op)
        red, dia = instance_of_trial(trial.number)
        t0 = time.perf_counter()
        hv, nf, ns, dt = run_unit(algo, op, p, red, dia, 1000 + trial.number, n_eval, norm_dir, cache_dir)
        trial.set_user_attr("instancia", f"{red}_d{dia}")
        trial.set_user_attr("n_feasible", nf)
        trial.set_user_attr("n_sol", ns)
        trial.set_user_attr("tiempo_s", dt)
        print(f"[{algo}/{op}] trial {trial.number} {red}_d{dia} HV={hv:.4f} feas={nf}/{ns} {dt:.0f}s "
              f"(total {time.perf_counter() - t0:.0f}s)", flush=True)
        return hv

    if n_trials > 0:
        study.optimize(objective, n_trials=n_trials, catch=(Exception,))


def update_best(out, algo, op):
    study = optuna.load_study(study_name=f"{algo}_{op}", storage=make_storage(out, algo, op))
    done = [t for t in study.trials if t.state == optuna.trial.TrialState.COMPLETE]
    if not done:
        return None
    b = study.best_trial
    row = dict(algo=algo, op=op, params=json.dumps(b.params, sort_keys=True), valor=b.value,
               n_trials=len(done), fecha=datetime.date.today().isoformat())
    f = os.path.join(out, "best_params.csv")
    df = pd.read_csv(f) if os.path.exists(f) else pd.DataFrame(columns=list(row))
    df = df[~((df.algo == algo) & (df.op == op))]
    df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
    tmp = f + ".tmp"
    df.to_csv(tmp, index=False)
    os.replace(tmp, f)
    return row


def tune(algo, op, trials, n_eval, workers, out, norm_dir=None):
    if algo == "mopso":
        op = "na"
    elif op == "na":
        raise SystemExit("ERROR: op 'na' solo para mopso")
    out = os.path.abspath(out)
    norm_dir = os.path.abspath(norm_dir or os.path.join(out, "norm"))
    os.makedirs(out, exist_ok=True)
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    # normas de las 6 instancias, una vez y en el proceso principal (evita que los workers repitan IPOPT)
    for k in range(N_INST):
        red, dia = instance_of_trial(k)
        norm_for(red, dia, norm_dir)
    rv.cached_refdirs(os.path.join(out, "cache"), POP) if algo in ("nsga3", "moead", "rvea") else None
    study = optuna.create_study(study_name=f"{algo}_{op}", storage=make_storage(out, algo, op),
                                direction="maximize", load_if_exists=True,
                                sampler=optuna.samplers.TPESampler(seed=0))
    n_done = sum(t.state == optuna.trial.TrialState.COMPLETE for t in study.trials)
    remaining = max(0, trials - n_done)
    seed0 = 7919 * n_done
    shares = [remaining // workers + (i < remaining % workers) for i in range(workers)]
    jobs = [(algo, op, out, norm_dir, n_eval, shares[i], i, seed0) for i in range(workers)]
    print(f"[{algo}/{op}] completos={n_done} restan={remaining} workers={workers}", flush=True)
    if workers <= 1:
        worker(jobs[0])
    else:
        with mp.get_context("spawn").Pool(workers) as pool:
            pool.map(worker, jobs, chunksize=1)
    row = update_best(out, algo, op)
    print(f"[{algo}/{op}] best: {row}", flush=True)
    return row


def main():
    ap = argparse.ArgumentParser(description="Ajuste de hiperparametros (T06/E4)")
    ap.add_argument("--algo", choices=ALGOS, required=True)
    ap.add_argument("--op", choices=OPS, required=True, help="sbx | de | na (solo mopso)")
    ap.add_argument("--trials", type=int, default=150)
    ap.add_argument("--n-eval", dest="n_eval", type=int, default=20000)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--out", default=os.path.join(_ROOT, "results_v2", "E4"))
    ap.add_argument("--norm-dir", default=None, help="por defecto <out>\\norm")
    a = ap.parse_args()
    tune(a.algo, a.op, a.trials, a.n_eval, a.workers, a.out, a.norm_dir)


if __name__ == "__main__":
    main()
