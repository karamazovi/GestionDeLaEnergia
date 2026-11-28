"""
diagnostico_modelo.py -- reproduce los diagnósticos D1 (SoC terminal), D3 (violaciones V/I) y D4 (redundancia de objetivos)
sobre los frentes guardados en results/raw. Ejecutar desde articulo_H1_GestionDeLaEnergia/python:
    python diagnostico_modelo.py
Solo lee archivos; no escribe nada en la carpeta del proyecto.
"""
import os, sys, math, collections
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path[:0] = [os.path.join(ROOT, "ems_phd"), os.path.join(ROOT, "ems_phd", "networks"), HERE]
import power_flow as pf, objectives as ob
import medellin as M, capurgana as C

RAW = os.path.join(HERE, "..", "results", "raw")

def repaired_power(net, soc):
    caps = [p * t for (_, _, p, t, _) in net["batteries"]]
    eta = math.sqrt(ob.ETA)
    out = []
    for t in range(24):
        Pb = {}
        for b, (node, *_ ) in enumerate(net["batteries"]):
            d = soc[b][t] - soc[b][t + 1]
            Pb[node] = Pb.get(node, 0.0) + (d * caps[b] * eta if d >= 0 else d * caps[b] / eta)
        out.append(Pb)
    return out

def run(net, mod, tag, algo="nsgaii", run_id=0, n=60):
    X = pd.read_csv(os.path.join(RAW, f"{algo}_{tag}_run{run_id:02d}_X.csv")).values[:n]
    rows, viol = [], collections.Counter()
    for x in X:
        (f1, f2, f3, f4), soc, _ = ob.evaluate(x, net, mod.PV_PROFILE_PU, mod.DEMAND_PROFILE_PU, mod.COST_PROFILE_PU)
        nv = 0
        for t, Pb in enumerate(repaired_power(net, soc)):
            Pn = ob._build_P_net(net, mod.PV_PROFILE_PU, mod.DEMAND_PROFILE_PU, t, Pb)
            V, I, *_ = pf.run(net, Pn)
            v = pf.check_constraints(net, V, I); nv += len(v)
            for s in v: viol[s.split(":")[0]] += 1
        rows.append(dict(f1=f1, f2=f2, f3=f3, f4=f4, soc_end_min=min(s[-1] for s in soc), n_viol=nv))
    df = pd.DataFrame(rows)
    print(f"\n=== {tag} ({algo} run{run_id:02d}, {len(df)} soluciones) ===")
    print("D1  SoC final  min/medio:", round(df.soc_end_min.min(), 3), round(df.soc_end_min.mean(), 3), " (SOC_INIT =", ob.SOC_INIT, ")")
    print("D3  violaciones rama/nodo-hora por solución  media/min:", round(df.n_viol.mean(), 1), df.n_viol.min())
    print("    más frecuentes:", viol.most_common(5))
    print("D4  correlación de objetivos en el frente:\n", df[["f1", "f2", "f3", "f4"]].corr().round(2).to_string())

if __name__ == "__main__":
    run(M.NETWORK, M, "medellin")
    run(C.NETWORK, C, "capurgana")
