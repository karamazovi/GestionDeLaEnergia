"""
run_experiments.py — Experimento H1: comparación de NSGA-II, NSGA-III, MOEA/D y MOPSO.

Uso:
    python run_experiments.py --experiment E4 --network medellin --runs 10
    python run_experiments.py --experiment E2 --network all --runs 30
    python run_experiments.py --experiment E0           # smoke test 3 runs / 30 gen

Salidas (valores normalizados ≈ [0,1]; para unidades físicas: F_raw = F_norm*scale + ideal):
    results/raw/{algo}_{net}_run{i:02d}_pareto.csv
    results/raw/{algo}_{net}_run{i:02d}_X.csv
    results/raw/{algo}_{net}_run{i:02d}_metrics.csv
    results/convergence/{algo}_{net}_run{i:02d}_hv_curve.csv
    results/statistical/summary_hv_{net}.csv
    results/statistical/friedman_hv_{net}.csv
    results/statistical/wilcoxon_hv_{net}.csv
"""

import os
import sys
import time
import argparse
import numpy as np
import pandas as pd

# Añadir paths
_HERE    = os.path.dirname(__file__)
_H1_ROOT = os.path.join(_HERE, "..")
_EMS_PHD = os.path.join(_H1_ROOT, "..", "ems_phd")
for p in [_HERE, _EMS_PHD]:
    if p not in sys.path:
        sys.path.insert(0, p)

# Redes
from networks.medellin  import NETWORK as MED, PV_PROFILE_PU as MED_PV, \
                                DEMAND_PROFILE_PU as MED_DEM, COST_PROFILE_PU as MED_COST
from networks.capurgana import NETWORK as CAP, PV_PROFILE_PU as CAP_PV, \
                                DEMAND_PROFILE_PU as CAP_DEM, COST_PROFILE_PU as CAP_COST

# Módulos H1
from ems_problem         import EMSProblem, REF_POINT_NORM_EMS
from convergence_tracker import ConvergenceTracker
from metrics             import (build_reference_front, normalize_front,
                                 compute_all, topsis, _non_dominated_filter)
from statistical_tests   import print_report, export_tables

# pymoo
from pymoo.algorithms.moo.nsga2  import NSGA2
from pymoo.algorithms.moo.nsga3  import NSGA3
from pymoo.algorithms.moo.moead  import MOEAD
from pymoo.algorithms.moo.rvea   import RVEA
from pymoo.util.ref_dirs         import get_reference_directions
from pymoo.operators.crossover.sbx  import SBX
from pymoo.operators.mutation.pm    import PM
from pymoo.operators.sampling.rnd   import FloatRandomSampling
from pymoo.optimize                  import minimize

# DEX crossover para MOEAD (pymoo.operators.crossover.dex — disponible en 0.6.x)
try:
    from pymoo.operators.crossover.dex import DEX as _DE_cls
    _HAS_DE = True
except ImportError:
    _HAS_DE = False

try:
    from mopso import MOPSO_EMS
    HAS_MOPSO = True
except ImportError:
    HAS_MOPSO = False
    print("[WARN] mopso.py no disponible — MOPSO se omitirá en este experimento.")


# ─── Configuración global ────────────────────────────────────────────────────

POP_SIZE  = 200   # aumentado 100→200 para cobertura en 72D
N_GEN     = 300   # aumentado 200→300; E2 definitivo
CONV_FREQ = 5

# Punto de referencia en espacio NORMALIZADO (≈[0,1] por objetivo).
# Los objetivos se normalizan dentro de EMSProblem, por lo que todos los algoritmos
# trabajan en [0,1]^4. ref_point=1.5 está por encima del nadir normalizado ≈ 1.0.
REF_POINT_MEDELLIN  = REF_POINT_NORM_EMS  # [1.5, 1.5, 1.5, 1.5]
REF_POINT_CAPURGANA = REF_POINT_NORM_EMS  # idem (escala normalizada)

RESULTS_DIR = os.path.join(_H1_ROOT, "results")

NETWORKS = {
    "medellin":  (MED, MED_PV, MED_DEM, MED_COST, REF_POINT_MEDELLIN),
    "capurgana": (CAP, CAP_PV, CAP_DEM, CAP_COST, REF_POINT_CAPURGANA),
}


# ─── Construcción de algoritmos ──────────────────────────────────────────────

def build_nsga2():
    return NSGA2(
        pop_size=POP_SIZE,
        sampling=FloatRandomSampling(),
        crossover=SBX(eta=15, prob=0.9),   # eta 20→15: más exploratorio en 72D
        mutation=PM(eta=20, prob=1.0 / 72),
        eliminate_duplicates=True,
    )


# Direcciones de referencia "energy" con EXACTAMENTE POP_SIZE puntos.
# Garantiza presupuesto idéntico (pop = POP_SIZE) para NSGA-III, MOEA/D y RVEA,
# de modo que los 5 algoritmos ejecuten el mismo MaxFEs = POP_SIZE*N_GEN.
def _ref_dirs_equal():
    return get_reference_directions("energy", 4, POP_SIZE, seed=1)


def build_nsga3():
    ref_dirs = _ref_dirs_equal()        # 200 dirs (energy) → pop=200
    return NSGA3(
        ref_dirs=ref_dirs,
        pop_size=POP_SIZE,
        sampling=FloatRandomSampling(),
        crossover=SBX(eta=20, prob=1.0),
        mutation=PM(eta=20, prob=1.0 / 72),
        eliminate_duplicates=True,
    )


def build_moead():
    # MaxFEs idéntico: MOEA/D usa pop = n_ref_dirs, por lo que se fijan POP_SIZE direcciones
    ref_dirs = _ref_dirs_equal()        # 200 dirs (energy) → pop=200

    # DEX (DE/rand/1/bin) es el operador estándar para MOEAD; SBX como fallback
    if _HAS_DE:
        cx = _DE_cls(F=0.5, CR=1.0, n_diffs=1)  # rand/1/bin
        mt = None  # DE es operador completo, no necesita PM adicional
    else:
        cx = SBX(eta=20, prob=1.0)
        mt = PM(eta=20, prob=1.0 / 72)

    kwargs = dict(
        ref_dirs=ref_dirs,
        n_neighbors=20,              # vecindario estándar MOEA/D (~10% de 200)
        decomposition=None,          # Tchebycheff por defecto en pymoo 0.6
        prob_neighbor_mating=0.9,    # valor estándar MOEA/D
        sampling=FloatRandomSampling(),
        crossover=cx,
    )
    if mt is not None:
        kwargs["mutation"] = mt

    return MOEAD(**kwargs)


def build_rvea():
    ref_dirs = _ref_dirs_equal()        # 200 dirs (energy) → pop=200
    return RVEA(
        ref_dirs=ref_dirs,
        pop_size=POP_SIZE,
        sampling=FloatRandomSampling(),
        crossover=SBX(eta=20, prob=1.0),
        mutation=PM(eta=20, prob=1.0 / 72),
    )


def build_mopso():
    if not HAS_MOPSO:
        return None
    return MOPSO_EMS(
        pop_size=POP_SIZE,
        archive_size=POP_SIZE,
        w_init=0.9, w_final=0.4,
        c1=2.0, c2=2.0,
        mutation_prob=1.0 / 72,
    )


ALGORITHMS = {
    "NSGA-II":  build_nsga2,
    "NSGA-III": build_nsga3,
    "MOEAD":    build_moead,
    "RVEA":     build_rvea,
    "MOPSO":    build_mopso,
}


# ─── Ejecución de un run ──────────────────────────────────────────────────────

def run_single(algo_name, network_name, run_idx, n_gen=N_GEN, track_convergence=False):
    """
    Ejecuta un único run. Devuelve F en espacio normalizado [0,1]^4.
    """
    seed = run_idx * 42 + 7
    np.random.seed(seed)

    net, pv, dem, cost, ref_raw = NETWORKS[network_name]
    problem = EMSProblem(net, pv, dem, cost)

    algo_fn = ALGORITHMS[algo_name]
    algo    = algo_fn()
    if algo is None:
        return None, None, None, 0.0

    tracker = None
    if track_convergence:
        tracker = ConvergenceTracker(ref_point_raw=ref_raw, freq=CONV_FREQ)

    # Pasa total de generaciones a MOPSO (para inercia decreciente)
    if HAS_MOPSO and isinstance(algo, MOPSO_EMS):
        algo._store_n_gen_total(n_gen)

    t0 = time.perf_counter()
    minimize_kwargs = dict(seed=seed, verbose=False)
    if tracker is not None:
        minimize_kwargs["callback"] = tracker

    res = minimize(problem, algo, ("n_gen", n_gen), **minimize_kwargs)
    wall_s = time.perf_counter() - t0

    # MOPSO devuelve el archivo externo como frente óptimo
    F = res.opt.get("F") if res.opt is not None and len(res.opt) > 0 else res.F
    X = res.opt.get("X") if res.opt is not None and len(res.opt) > 0 else res.X

    return F, X, tracker, wall_s


# ─── Experimento principal ───────────────────────────────────────────────────

def run_experiment(experiment, networks, n_runs, n_gen=N_GEN, only_algos=None):
    if "all" in networks:
        networks = list(NETWORKS.keys())

    track_convergence = experiment in ("E3",)
    algo_names = [a for a in ALGORITHMS if ALGORITHMS[a]() is not None]
    if only_algos:
        sel = {a.strip().upper() for a in only_algos}
        algo_names = [a for a in algo_names if a.upper() in sel]
        print(f"[filtro --algos] solo se ejecutarán: {algo_names}")

    for net_name in networks:
        raw_dir  = os.path.join(RESULTS_DIR, "raw")
        conv_dir = os.path.join(RESULTS_DIR, "convergence")
        stat_dir = os.path.join(RESULTS_DIR, "statistical")
        for d in [raw_dir, conv_dir, stat_dir]:
            os.makedirs(d, exist_ok=True)

        all_fronts   = []
        hv_per_algo  = {}

        for algo_name in algo_names:
            hv_list = []
            print(f"\n[{experiment}] {algo_name} | {net_name} | {n_runs} runs")

            for run_idx in range(n_runs):
                print(f"  run {run_idx+1:02d}/{n_runs}", end=" ", flush=True)
                F, X, tracker, wall_s = run_single(
                    algo_name, net_name, run_idx,
                    n_gen=n_gen,
                    track_convergence=track_convergence,
                )
                if F is None:
                    print("SKIP (algoritmo no disponible)")
                    continue
                n_sol = len(F)
                print(f"→ {n_sol} sol | {wall_s:.1f}s")

                tag = f"{algo_name.replace('-','').lower()}_{net_name}_run{run_idx:02d}"
                pd.DataFrame(F, columns=["OF1","OF2","OF3","OF4"]).to_csv(
                    os.path.join(raw_dir, f"{tag}_pareto.csv"), index=False
                )
                pd.DataFrame(X).to_csv(
                    os.path.join(raw_dir, f"{tag}_X.csv"), index=False
                )

                if tracker is not None:
                    tracker.to_dataframe().to_csv(
                        os.path.join(conv_dir, f"{tag}_hv_curve.csv"), index=False
                    )

                all_fronts.append(F)
                hv_list.append(F)

            hv_per_algo[algo_name] = hv_list

        # ── Análisis estadístico post-experimento ─────────────────────────────
        print(f"\n[Estadístico] Construyendo frente de referencia ({net_name})...")
        PF_ref = build_reference_front(all_fronts)
        _, ideal, nadir = normalize_front(PF_ref)
        print(f"  ideal = {np.round(ideal, 4)}")
        print(f"  nadir = {np.round(nadir, 4)}")

        PF_ref_norm, _, _ = normalize_front(PF_ref, ideal, nadir)

        hv_data  = {}
        igd_data = {}
        sp_data  = {}

        for algo_name, fronts in hv_per_algo.items():
            hvs, igds, sps = [], [], []
            for run_idx, F in enumerate(fronts):
                F_norm, _, _ = normalize_front(F, ideal, nadir)
                m = compute_all(F_norm, PF_ref_norm)
                hvs.append(m["hv"])
                igds.append(m["igd_plus"])   # IGD+ reemplaza a IGD (Pareto-compliant)
                sps.append(m["spacing"])

                tag = f"{algo_name.replace('-','').lower()}_{net_name}_run{run_idx:02d}"
                pd.DataFrame([m]).to_csv(
                    os.path.join(raw_dir, f"{tag}_metrics.csv"), index=False
                )

            hv_data[algo_name]  = np.array(hvs)
            igd_data[algo_name] = np.array(igds)
            sp_data[algo_name]  = np.array(sps)

        pd.DataFrame(hv_data).to_csv(
            os.path.join(stat_dir, f"hv_runs_{net_name}.csv"), index=False
        )

        if n_runs >= 10:
            print_report(hv_data,  "HV",   net_name, higher_is_better=True)
            export_tables(hv_data,  "HV",   net_name, stat_dir, higher_is_better=True)
            export_tables(igd_data, "IGD+", net_name, stat_dir, higher_is_better=False)
            export_tables(sp_data,  "SP",   net_name, stat_dir, higher_is_better=False)
        else:
            print(f"  [Info] n_runs={n_runs} < 10: tests estadísticos omitidos.")

    print("\n[DONE] Experimento completado.")


# ─── CLI ────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="H1 — Comparación multiobjetivo EMS")
    parser.add_argument("--experiment", default="E1",
                        choices=["E0","E1","E2","E3","E4"],
                        help="Experimento a ejecutar")
    parser.add_argument("--network", default="medellin",
                        help="'medellin', 'capurgana' o 'all'")
    parser.add_argument("--runs", type=int, default=None,
                        help="Número de runs (override)")
    parser.add_argument("--ngen", type=int, default=None,
                        help="Número de generaciones (override)")
    parser.add_argument("--algos", default=None,
                        help="Lista separada por comas (ej. 'NSGA-III,MOEAD,RVEA'); por defecto todos")
    args = parser.parse_args()

    # Config por experimento
    cfg = {
        "E0": dict(runs=3,  ngen=30,   networks=["medellin"]),              # smoke test
        "E1": dict(runs=5,  ngen=100,  networks=["medellin","capurgana"]),
        "E2": dict(runs=30, ngen=N_GEN, networks=["medellin","capurgana"]),  # definitivo
        "E3": dict(runs=10, ngen=N_GEN, networks=["medellin","capurgana"]),  # convergencia
        "E4": dict(runs=10, ngen=200,  networks=["medellin"]),              # calibración CV%
    }[args.experiment]

    n_runs   = args.runs if args.runs  is not None else cfg["runs"]
    n_gen    = args.ngen if args.ngen  is not None else cfg["ngen"]
    if args.network == "all":
        networks = ["medellin", "capurgana"]
    else:
        networks = [args.network]            # red única exacta (sin expansión implícita)

    only = args.algos.split(",") if args.algos else None
    run_experiment(args.experiment, networks, n_runs, n_gen, only_algos=only)
