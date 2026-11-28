# -*- coding: utf-8 -*-
"""stats_quality.py — IGD+ y Spacing (resumen + Friedman + Wilcoxon), Shapiro-Wilk sobre HV,
y solución de compromiso TOPSIS en unidades físicas, para una red. Usa los frentes crudos
actuales (consistentes con 60k FEs). Solo lectura de datos ya generados.
Uso: python stats_quality.py --network medellin --runs 30
"""
import os, sys, argparse
import numpy as np, pandas as pd
HERE = os.path.dirname(__file__); sys.path.insert(0, HERE)
from plot_results import load_fronts, compute_metrics, hv_direct, ALGO_NAMES, ALGO_KEYS, OBJ_RAW_BY_NET
from metrics import topsis, build_reference_front, _non_dominated_filter
from statistical_tests import friedman_test, wilcoxon_pairwise, holm_bonferroni
from scipy.stats import shapiro

def summ(d):
    rows=[]
    for n,v in d.items():
        v=np.asarray(v); m,s=v.mean(),v.std()
        rows.append(dict(algo=n,mean=m,std=s,cv=100*s/m if m else float('nan'),median=np.median(v)))
    return pd.DataFrame(rows)

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--network",default="medellin"); ap.add_argument("--runs",type=int,default=30)
    a=ap.parse_args(); net=a.network
    fronts=load_fronts(net,a.runs)
    md=compute_metrics(fronts)          # llamar UNA sola vez (O(n^2))
    md=md[0] if isinstance(md,tuple) else md
    igd={n:np.asarray(md[n]["igd"]) for n in ALGO_NAMES if n in md}
    sp ={n:np.asarray(md[n]["sp"])  for n in ALGO_NAMES if n in md}
    hv =hv_direct(fronts)

    print("\n===== IGD+ (menor es mejor) ====="); print(summ(igd).to_string(index=False))
    s,p,r=friedman_test(igd); print(f"Friedman IGD+: chi2={s:.3f} p={p:.2e} ranks(menor rank=mejor? higher_is_better=False) {r}")
    wx=holm_bonferroni(wilcoxon_pairwise(igd)); print(wx.to_string(index=False))

    print("\n===== Spacing (menor es mejor) ====="); print(summ(sp).to_string(index=False))
    s,p,r=friedman_test(sp); print(f"Friedman SP: chi2={s:.3f} p={p:.2e} ranks {r}")
    wx=holm_bonferroni(wilcoxon_pairwise(sp)); print(wx.to_string(index=False))

    print("\n===== Shapiro-Wilk sobre HV (directo) por algoritmo =====")
    nrej=0
    for n in ALGO_NAMES:
        if n in hv and len(hv[n])>=3:
            W,pv=shapiro(hv[n]); rej = pv<0.05
            nrej+=rej; print(f"  {n:9s} W={W:.3f} p={pv:.3f} {'NO-normal' if rej else 'normal'}")
    print(f"  -> normalidad rechazada en {nrej}/{len(ALGO_NAMES)} series")

    print("\n===== TOPSIS solución de compromiso (unidades FÍSICAS) =====")
    raw=OBJ_RAW_BY_NET.get(net,OBJ_RAW_BY_NET["medellin"]); ideal=raw["ideal"]; scale=raw["scale"]
    units=["OF1 USD/día","OF2 kWh","OF3 kgCO2","OF4 USD"]
    print("algo       "+"  ".join(units))
    for key,name in zip(ALGO_KEYS,ALGO_NAMES):
        if not fronts.get(key): continue
        pool=np.vstack(fronts[key]); nd=_non_dominated_filter(pool)
        idx,_=topsis(nd); sol=nd[idx]*scale+ideal
        print(f"{name:9s} "+"  ".join(f"{sol[i]:10.1f}" for i in range(4)))

if __name__=="__main__": main()
