"""
stats_hvdir.py — Calcula HV DIRECTO (ref=[1.5]^4 en espacio EMSProblem, sin segunda
normalización) por corrida para cada algoritmo y ejecuta el protocolo estadístico
completo (Friedman, Wilcoxon+Holm-Bonferroni, Vargha-Delaney). Exporta CSV consistentes
con las figuras (que usan HV directo).

Uso: python stats_hvdir.py --network medellin --runs 30
"""
import os, sys, argparse
import numpy as np, pandas as pd

HERE = os.path.dirname(__file__)
sys.path.insert(0, HERE)

from plot_results import load_fronts, hv_direct, ALGO_NAMES
from statistical_tests import (friedman_test, wilcoxon_pairwise, holm_bonferroni,
                               vargha_delaney_matrix)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--network", default="medellin")
    ap.add_argument("--runs", type=int, default=30)
    args = ap.parse_args()

    STAT = os.path.join(HERE, "..", "results", "statistical")
    os.makedirs(STAT, exist_ok=True)
    net = args.network

    fronts = load_fronts(net, args.runs)
    hv = hv_direct(fronts)                      # dict name -> array(runs,)
    data = {n: hv[n] for n in ALGO_NAMES if len(hv[n]) > 0}

    # Resumen
    rows = []
    for n, v in data.items():
        m, s = v.mean(), v.std()
        rows.append(dict(algo=n, n=len(v), mean=m, std=s,
                         cv_pct=100*s/m if m > 0 else float("nan"),
                         median=np.median(v), min=v.min(), max=v.max(),
                         ic95=1.96*s/np.sqrt(len(v))))
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(STAT, f"summary_hvdir_{net}.csv"), index=False)
    print("== Summary HV directo ==")
    print(df.to_string(index=False))

    # Friedman → (stat, p, ranks_dict)
    stat, pval, ranks = friedman_test(data)
    fr = pd.DataFrame([dict(stat=stat, p_value=pval, **ranks)])
    fr.to_csv(os.path.join(STAT, f"friedman_hvdir_{net}.csv"), index=False)
    print(f"\n== Friedman ==\n chi2={stat:.4f}  p={pval:.3e}  ranks={ranks}")

    # Wilcoxon + Holm
    wx = wilcoxon_pairwise(data)
    wx = holm_bonferroni(wx)
    wx.to_csv(os.path.join(STAT, f"wilcoxon_hvdir_{net}.csv"), index=False)
    print("\n== Wilcoxon+Holm =="); print(wx.to_string(index=False))

    # Vargha-Delaney → (pivot_A, pivot_mag)
    vd_A, vd_mag = vargha_delaney_matrix(data, higher_is_better=True)
    vd_A.to_csv(os.path.join(STAT, f"vargha_hvdir_{net}.csv"))
    print("\n== Vargha-Delaney A (fila i vence a columna j) =="); print(vd_A.to_string())

if __name__ == "__main__":
    main()
