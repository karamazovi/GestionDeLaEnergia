"""
run_e4b.py — Calibración solo MOEAD (220 dirs) y RVEA, 10 runs × 200 gen.

Ejecuta únicamente los algoritmos que no pasaron o no se corrieron en E4:
  - MOEAD con n_partitions=9 (220 dirs, equiv. pop~200)
  - RVEA (primera calibración)

Guarda los HV en results/statistical/hv_runs_medellin_e4b.csv para combinar
con los resultados previos de NSGA-II, NSGA-III, MOPSO.
"""

import os, sys, time
import numpy as np
import pandas as pd

_HERE    = os.path.dirname(__file__)
_H1_ROOT = os.path.join(_HERE, "..")
_EMS_PHD = os.path.join(_H1_ROOT, "..", "ems_phd")
for p in [_HERE, _EMS_PHD]:
    if p not in sys.path:
        sys.path.insert(0, p)

from networks.medellin import NETWORK as MED, PV_PROFILE_PU as MED_PV, \
                              DEMAND_PROFILE_PU as MED_DEM, COST_PROFILE_PU as MED_COST
from ems_problem       import EMSProblem, REF_POINT_NORM_EMS
from metrics           import build_reference_front, normalize_front, compute_all

from run_experiments   import build_moead, build_rvea, RESULTS_DIR
from pymoo.optimize    import minimize

N_RUNS = 10
N_GEN  = 200
NET    = "medellin"

raw_dir  = os.path.join(RESULTS_DIR, "raw")
stat_dir = os.path.join(RESULTS_DIR, "statistical")
os.makedirs(raw_dir,  exist_ok=True)
os.makedirs(stat_dir, exist_ok=True)

ALGOS = {"MOEAD": build_moead, "RVEA": build_rvea}

all_fronts = []
hv_per_algo = {}

for algo_name, builder in ALGOS.items():
    print(f"\n[E4b] {algo_name} | {NET} | {N_RUNS} runs")
    fronts = []
    for run_idx in range(N_RUNS):
        seed = run_idx * 42 + 7
        np.random.seed(seed)
        problem = EMSProblem(MED, MED_PV, MED_DEM, MED_COST)
        algo    = builder()
        t0 = time.perf_counter()
        res = minimize(problem, algo, ("n_gen", N_GEN), seed=seed, verbose=False)
        wall_s = time.perf_counter() - t0
        F = res.opt.get("F") if res.opt is not None and len(res.opt) > 0 else res.F
        X = res.opt.get("X") if res.opt is not None and len(res.opt) > 0 else res.X
        print(f"  run {run_idx+1:02d}/{N_RUNS} → {len(F)} sol | {wall_s:.1f}s")
        tag = f"{algo_name.replace('-','').lower()}_{NET}_run{run_idx:02d}"
        pd.DataFrame(F, columns=["OF1","OF2","OF3","OF4"]).to_csv(
            os.path.join(raw_dir, f"{tag}_pareto.csv"), index=False)
        pd.DataFrame(X).to_csv(
            os.path.join(raw_dir, f"{tag}_X.csv"), index=False)
        fronts.append(F)
        all_fronts.append(F)
    hv_per_algo[algo_name] = fronts

# Cargar frentes anteriores (NSGA-II, NSGA-III, MOPSO) para construir frente unificado
prev_hv_csv = os.path.join(stat_dir, "hv_runs_medellin.csv")
prev_hv_df  = pd.read_csv(prev_hv_csv) if os.path.exists(prev_hv_csv) else pd.DataFrame()

print(f"\n[E4b] Construyendo frente de referencia unificado ({NET})...")
# Cargar frentes crudos previos de raw/
for algo in ["nsgaii", "nsgaiii", "mopso"]:
    for r in range(N_RUNS):
        fpath = os.path.join(raw_dir, f"{algo}_{NET}_run{r:02d}_pareto.csv")
        if os.path.exists(fpath):
            all_fronts.append(pd.read_csv(fpath).values)

PF_ref = build_reference_front(all_fronts)
_, ideal, nadir = normalize_front(PF_ref)
print(f"  ideal = {np.round(ideal, 4)}")
print(f"  nadir = {np.round(nadir, 4)}")
PF_ref_norm, _, _ = normalize_front(PF_ref, ideal, nadir)

new_hv_data = {}
for algo_name, fronts in hv_per_algo.items():
    hvs = []
    for run_idx, F in enumerate(fronts):
        F_norm, _, _ = normalize_front(F, ideal, nadir)
        m = compute_all(F_norm, PF_ref_norm)
        hvs.append(m["hv"])
        tag = f"{algo_name.replace('-','').lower()}_{NET}_run{run_idx:02d}"
        pd.DataFrame([m]).to_csv(
            os.path.join(raw_dir, f"{tag}_metrics.csv"), index=False)
    arr = np.array(hvs)
    cv = arr.std() / arr.mean() * 100 if arr.mean() > 0 else float("nan")
    print(f"\n[E4b] {algo_name}: mean={arr.mean():.4f}, std={arr.std():.4f}, CV%={cv:.2f}")
    new_hv_data[algo_name] = arr

# Guardar CSV combinado para análisis posterior
if not prev_hv_df.empty:
    combined = prev_hv_df.copy()
    for k, v in new_hv_data.items():
        combined[k] = list(v)
else:
    combined = pd.DataFrame(new_hv_data)

combined.to_csv(os.path.join(stat_dir, "hv_runs_medellin_e4b.csv"), index=False)
print(f"\n[DONE] E4b completado → {stat_dir}/hv_runs_medellin_e4b.csv")
