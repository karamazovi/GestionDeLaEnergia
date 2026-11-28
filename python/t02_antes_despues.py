"""t02_antes_despues.py — Tabla antes/después (LEGACY vs V2) y tiempo por evaluación. Ejecutar desde la raíz."""
import os
import sys
import time

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
EMS = os.path.abspath(os.path.join(ROOT, "ems_phd"))
for p in (os.path.join(ROOT, "python"), EMS, os.path.join(EMS, "networks")):
    if p not in sys.path:
        sys.path.insert(0, p)

import medellin as M      # noqa: E402
import capurgana as C     # noqa: E402
from objectives_v2 import evaluate, ModelConfig, LEGACY   # noqa: E402

OUT = os.path.join(ROOT, "results_v2", "T02")
os.makedirs(OUT, exist_ok=True)
pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 30)

tiempos = []
for tag, mod in (("medellin", M), ("capurgana", C)):
    net = mod.NETWORK
    prof = (mod.PV_PROFILE_PU, mod.DEMAND_PROFILE_PU, mod.COST_PROFILE_PU)
    X = pd.read_csv(os.path.join(ROOT, "results", "raw", f"nsgaii_{tag}_run00_X.csv")).values
    idx = np.linspace(0, len(X) - 1, 5).round().astype(int)
    rows = []
    for i in idx:
        for name, cfg in (("LEGACY", LEGACY), ("V2", ModelConfig())):
            r = evaluate(X[i], net, *prof, cfg)
            F, G, soc, info = r["F"], r["G"], r["soc"], r["info"]
            rows.append(dict(red=tag, fila_v1=int(i), modelo=name,
                             OF1_usd=F[0], OF2_kwh=F[1], OF3_kgco2=F[2], OF4_usd=F[3],
                             G0_corriente=G[0], G1_tension=G[1], n_viol=info["n_viol"],
                             soc_fin_b0=soc[0, -1], soc_fin_b1=soc[1, -1], soc_fin_b2=soc[2, -1],
                             deg_cycle_usd=sum(info["deg_cycle"]), deg_calendar_usd=sum(info["deg_calendar"])))
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(OUT, f"antes_despues_{tag}.csv"), index=False)
    print(f"\n=== {tag} ===")
    print(df.to_string(index=False, float_format=lambda v: f"{v:.4f}"))

    # tiempo medio de evaluate con la configuración por defecto
    ub = np.repeat([pr for (_, _, pr, _, _) in net["batteries"]], 24).astype(float)
    rng = np.random.default_rng(12345)
    Xr = rng.uniform(-ub, ub, size=(200, ub.size))
    cfg = ModelConfig()
    evaluate(Xr[0], net, *prof, cfg)  # calentamiento
    t0 = time.perf_counter()
    for x in Xr:
        evaluate(x, net, *prof, cfg)
    ms = (time.perf_counter() - t0) / len(Xr) * 1e3
    tiempos.append(dict(red=tag, ms_por_eval=ms, n_llamadas=len(Xr)))

dt = pd.DataFrame(tiempos)
dt.to_csv(os.path.join(OUT, "tiempo_eval_v2.csv"), index=False)
print("\n=== tiempo por evaluación (ModelConfig por defecto) ===")
print(dt.to_string(index=False))
