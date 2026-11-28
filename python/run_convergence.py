# -*- coding: utf-8 -*-
"""
run_convergence.py — Experimento de CONVERGENCIA (E3) con tracking de HV por generación,
config actual (DEX, 60k FEs, normalización corregida). NO sobrescribe los frentes
definitivos de results/raw (usa run_single directamente). Guarda curvas en
results/convergence/<algo>_<net>_run<i>_conv.csv y genera fig_convergence_<net>.png.

Uso: python run_convergence.py            (ambas redes, 10 runs, 300 gen, freq=10)
"""
import os, sys, glob, shutil
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(__file__)
sys.path.insert(0, HERE)
import run_experiments as R
from convergence_tracker import ConvergenceTracker

ROOT = os.path.join(HERE, "..")
CONV = os.path.join(ROOT, "results", "convergence")
FIG  = os.path.join(ROOT, "results", "figures")
TPL  = os.path.join(ROOT, "Template_2023")
os.makedirs(CONV, exist_ok=True)

N_RUNS = 10
N_GEN  = 300
FREQ   = 10
POP    = 200
ALGOS  = ["NSGA-II", "NSGA-III", "MOEAD", "RVEA", "MOPSO"]
COLORS = {"NSGA-II":"#1f77b4","NSGA-III":"#ff7f0e","MOEAD":"#2ca02c",
          "RVEA":"#d62728","MOPSO":"#9467bd"}
NET_LABEL = {"medellin":"Medellín 33-node DC microgrid",
             "capurgana":"Capurganá 27-node autonomous microgrid"}


def run_net(net):
    net_obj = R.NETWORKS[net]
    ref_raw = net_obj[4]                      # [1.5]^4 en espacio normalizado
    for algo in ALGOS:
        for i in range(N_RUNS):
            seed = i * 42 + 7
            np.random.seed(seed)
            problem = R.EMSProblem(*net_obj[:4])
            alg = R.ALGORITHMS[algo]()
            if alg is None:
                continue
            tracker = ConvergenceTracker(ref_point_raw=ref_raw, freq=FREQ)
            if R.HAS_MOPSO and isinstance(alg, R.MOPSO_EMS):
                alg._store_n_gen_total(N_GEN)
            from pymoo.optimize import minimize
            minimize(problem, alg, ("n_gen", N_GEN), seed=seed,
                     verbose=False, callback=tracker)
            df = tracker.to_dataframe()
            tag = f"{algo.replace('-','').lower()}_{net}_run{i:02d}_conv.csv"
            df.to_csv(os.path.join(CONV, tag), index=False)
            print(f"  [conv] {net} {algo} run {i+1}/{N_RUNS}: "
                  f"HV_final={df['hv_raw'].iloc[-1]:.3f}", flush=True)


def plot_net(net):
    fig, ax = plt.subplots(figsize=(8.0, 4.8), dpi=300)
    ax.set_facecolor("#FFFFFF")
    fig.patch.set_facecolor("white")
    
    colors_conv = {"NSGA-II":"#0055B8", "NSGA-III":"#FF7F0E", "MOEAD":"#2CA02C", "RVEA":"#D62728", "MOPSO":"#9467BD"}
    labels_conv = {"NSGA-II":"NSGA-II", "NSGA-III":"NSGA-III", "MOEAD":"MOEA/D (DEX)", "RVEA":"RVEA", "MOPSO":"MOPSO"}

    for algo in ALGOS:
        key = algo.replace('-','').lower()
        files = sorted(glob.glob(os.path.join(CONV, f"{key}_{net}_run*_conv.csv")))
        if key == "nsgaii":
            files = [f for f in files if "nsgaiii" not in os.path.basename(f)]
        if not files:
            continue
        curves = [pd.read_csv(f) for f in files]
        gens = curves[0]["gen"].values
        M = np.vstack([c.set_index("gen").reindex(gens)["hv_raw"].values for c in curves])
        med = np.nanmedian(M, axis=0)
        q1  = np.nanpercentile(M, 25, axis=0)
        q3  = np.nanpercentile(M, 75, axis=0)
        fes = gens * POP
        ax.plot(fes, med, "-", color=colors_conv[algo], lw=2.2, label=labels_conv[algo])
        ax.fill_between(fes, q1, q3, color=colors_conv[algo], alpha=0.12)
        
    ax.set_xlabel("Function Evaluations (FEs)", fontsize=10.5, fontweight="500")
    ax.set_ylabel("Hypervolume (HV) [ref = [1.5]⁴]", fontsize=10.5, fontweight="500")
    ax.set_title(f"Convergence Trajectory (Median $\\pm$ IQR across Runs)\n({NET_LABEL[net]})",
                 fontsize=12, fontweight="bold", pad=12)
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(fontsize=9.5, frameon=True, facecolor="white", edgecolor="#E0E0E0", loc="lower right")
    
    plt.tight_layout()
    out = os.path.join(FIG, f"convergence_{net}.png")
    plt.savefig(out, dpi=300, bbox_inches="tight", facecolor="white"); plt.close()
    sfx = "" if net == "medellin" else "_cap"
    shutil.copy(out, os.path.join(TPL, f"fig_convergence{sfx}.png"))
    print(f"  [fig] convergencia {net} -> fig_convergence{sfx}.png", flush=True)


if __name__ == "__main__":
    for net in ["medellin", "capurgana"]:
        print(f"\n==== CONVERGENCIA {net} ====", flush=True)
        run_net(net)
        plot_net(net)
    print("\n[DONE-CONV] curvas de convergencia completas para ambas redes.", flush=True)
