"""T11/E9: aceleración de evaluate_batch frente a objectives_v2.evaluate (un solo proceso).
    python python\\t11_bench.py
Escribe results_v2/E9/bench_vectorizado.csv y imprime el reparto del tiempo de evaluate_batch.
"""
import csv
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from networks_v2 import medellin as M2, capurgana as C2   # noqa: E402
import objectives_v2 as v2                                # noqa: E402
import objectives_v2_vec as vec                           # noqa: E402
import power_flow_vec as pfv                              # noqa: E402

CFG = v2.ModelConfig(current_limit="base_case")
NOTA = "CPU ocupada por la corrida T03 (4 nucleos): medida relativa"


def mixed_x(net, n, rng):
    pr = np.repeat([p for (_, _, p, _, _) in net["batteries"]], 24).astype(float)
    return rng.choice([0.0, 0.05, -0.05, 1.0, -1.0], size=(n, pr.size)) * pr


def best(f, reps=3):
    ts = []
    for _ in range(reps):
        t0 = time.perf_counter()
        f()
        ts.append(time.perf_counter() - t0)
    return min(ts)


def main():
    rows = []
    rng = np.random.default_rng(0)
    for mod, tag in ((M2, "medellin"), (C2, "capurgana")):
        net = mod.NETWORK
        prof = (mod.PV_PROFILE_PU, mod.DEMAND_PROFILE_PU, mod.COST_PROFILE_PU)
        X200 = mixed_x(net, 200, rng)
        X50 = X200[:50]
        vec.evaluate_batch(X50[:2], net, *prof, CFG)           # calienta caches
        t_sc = best(lambda: [v2.evaluate(x, net, *prof, CFG) for x in X50]) / 50 * 1e3
        rows.append([tag, "escalar_v2", 50, t_sc, 1.0, NOTA])
        for n, X in ((50, X50), (200, X200)):
            t = best(lambda: vec.evaluate_batch(X, net, *prof, CFG)) / n * 1e3
            rows.append([tag, "vectorizado", n, t, t_sc / t, NOTA])

        # reparto del tiempo en un lote de 200
        prep = pfv.prepare(net)
        import cProfile, pstats, io
        pr = cProfile.Profile()
        pr.enable()
        vec.evaluate_batch(X200, net, *prof, CFG)
        pr.disable()
        s = io.StringIO()
        pstats.Stats(pr, stream=s).sort_stats("cumulative").print_stats(14)
        print(f"--- perfil evaluate_batch(200) {tag} ---")
        print(s.getvalue()[:3500])
        # tiempos parciales
        Xr = X200.reshape(200, len(net["batteries"]), 24)
        caps = [p * t for (_, _, p, t, _) in net["batteries"]]
        t_rep = best(lambda: [v2._repair_battery(Xr[i, b], net["batteries"][b][2], caps[b], CFG)
                              for i in range(200) for b in range(len(caps))], 1)
        P = np.zeros((200 * 24, prep["n_nodes"]))
        t_pf = best(lambda: pfv.run_batch(prep, P), 1)
        socs = np.stack([np.stack([v2._repair_battery(Xr[i, b], net["batteries"][b][2], caps[b], CFG)[1]
                                   for b in range(len(caps))]) for i in range(200)])
        t_deg = best(lambda: [v2._deg_parts(socs[i, b], caps[b], CFG) for i in range(200)
                              for b in range(len(caps))], 1)
        print(f"{tag}: reparacion {t_rep*1e3:.0f} ms | run_batch(4800, P=0) {t_pf*1e3:.0f} ms | "
              f"rainflow/OF4 {t_deg*1e3:.0f} ms | (lote de 200)")

    out = os.path.join(HERE, "..", "results_v2", "E9", "bench_vectorizado.csv")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["red", "metodo", "lote", "ms_por_eval", "aceleracion", "nota_cpu_ocupada"])
        for r in rows:
            w.writerow([r[0], r[1], r[2], f"{r[3]:.3f}", f"{r[4]:.2f}", r[5]])
    for r in rows:
        print(r[:5])


if __name__ == "__main__":
    main()
