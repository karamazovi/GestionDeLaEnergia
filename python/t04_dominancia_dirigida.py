"""T04: prueba dirigida de dominancia del frente exacto sobre el piloto (un solo proceso).
Uso: python python\\t04_dominancia_dirigida.py --network all [--max 150]
Para las soluciones del piloto NO dominadas por exact_front.csv (misma tol 1e-6 relativa que t04_metricas),
resuelve min f1 s.a. f2<=OF2_p, f3<=OF3_p (eps4 inactivo) con multiarranque (cero, x del piloto, x del punto
mas cercano del frente en OF normalizado) y reevalua con objectives_v2.evaluate.
Escribe results_v2\\E2\\<red>\\dominancia_dirigida.csv. No modifica exact_front.py: lo importa."""
import argparse
import glob
import math
import os
import sys
import time

import numpy as np
import pandas as pd
import pyomo.environ as pyo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import exact_front as ef  # noqa: E402
import objectives_v2 as ov2  # noqa: E402

OF = ["OF1", "OF2", "OF3", "OF4"]
ROOT = ef._ROOT
TOL = 1e-6
# opciones de IPOPT para el reintento (solo si el arranque del piloto termino peor que el piloto)
RETRY = [dict(mu_strategy="monotone", mu_init=1e-2),
         dict(mu_strategy="monotone", mu_init=1e-6, bound_push=1e-6, bound_frac=1e-6),
         dict(mu_strategy="adaptive", mu_init=1e-4, bound_push=1e-4, bound_frac=1e-4)]


def solve_opts(m, opts=None):
    """Copia de ef.solve con opciones extra de IPOPT (ef.solve las fija y no se puede tocar)."""
    s = pyo.SolverFactory("ipopt")
    s.options["tol"] = 1e-8
    s.options["max_iter"] = 3000
    s.options["mu_strategy"] = "adaptive"
    for k, v in (opts or {}).items():
        s.options[k] = v
    t0 = time.perf_counter()
    r = s.solve(m, tee=False, load_solutions=False)
    term = str(r.solver.termination_condition)
    if r.solver.status == pyo.SolverStatus.ok or r.solver.termination_condition in (
            pyo.TerminationCondition.optimal, pyo.TerminationCondition.locallyOptimal):
        m.solutions.load_from(r)
    return dict(term=term, t=time.perf_counter() - t0, f2=pyo.value(m.f2), f3=pyo.value(m.f3))


def load_pilot(red, exp="E3", max_sol=None):
    """Factibles de results_v2/<exp>/<red> con su (archivo, fila original): X (n,72), F (n,4), archivo, idx.
    Devuelve None si no hay datos."""
    Xs, Fs, A, I = [], [], [], []
    for fx in sorted(glob.glob(os.path.join(ROOT, "results_v2", exp, red, "*_X.csv"))):
        b = fx[:-len("_X.csv")]
        try:
            X = pd.read_csv(fx).to_numpy(float)
            F = pd.read_csv(b + "_F.csv").to_numpy(float)
            G = pd.read_csv(b + "_G.csv").to_numpy(float)
        except Exception:
            continue  # unidad a medio escribir
        ok = np.flatnonzero((G <= 1e-9).all(axis=1))
        Xs.append(X[ok]); Fs.append(F[ok]); A += [os.path.basename(b)] * len(ok); I += list(ok)
    if not Xs or sum(len(f) for f in Fs) == 0:
        return None
    Xp, Fp, A, I = np.vstack(Xs), np.vstack(Fs), np.array(A), np.array(I)
    if max_sol and len(Fp) > max_sol:
        k = np.sort(np.random.default_rng(1).choice(len(Fp), max_sol, replace=False))
        Xp, Fp, A, I = Xp[k], Fp[k], A[k], I[k]
    return Xp, Fp, A, I


def wilson(k, n, z=1.96):
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def run(red, nmax, exp="E3", max_sol=None):
    cfg = ov2.ModelConfig(current_limit="base_case")
    nm = ef._load_net(red)
    d = os.path.join(ROOT, "results_v2", "E2", red)
    fr = pd.read_csv(os.path.join(d, "exact_front.csv"))
    npz = dict(np.load(os.path.join(d, "exact_X.npz")))
    fin = pd.read_csv(os.path.join(ROOT, "results_v2", "norm", f"{red}_final.csv")).set_index("tipo")
    ideal, nadir = fin.loc["ideal", OF].to_numpy(float), fin.loc["nadir", OF].to_numpy(float)
    Fe = fr[OF].to_numpy(float)
    Fen = (Fe - ideal) / (nadir - ideal)
    carga = load_pilot(red, exp, max_sol)
    if carga is None:
        print(f"[{red}] sin soluciones en results_v2/{exp}/{red}; se omite", flush=True)
        return
    Xp, Fp, A, I = carga
    E3 = Fe[:, :3]
    dom = np.array([(E3 <= p[:3] * (1 + TOL)).all(axis=1).any() for p in Fp])
    pct_malla = 100.0 * dom.mean()
    nd = np.flatnonzero(~dom)
    rng = np.random.default_rng(0)
    sel = np.sort(rng.choice(nd, nmax, replace=False)) if len(nd) > nmax else nd
    print(f"[{red}] piloto factible {len(Fp)}, dominado por malla {pct_malla:.2f} %, no dominados {len(nd)}, "
          f"muestra {len(sel)}", flush=True)

    m = ef.build_model(nm, cfg)
    ef.set_objective(m, 1)
    keys = [f"{a}_{b}_{c}" for a, b, c in zip(fr.i2, fr.i3, fr.i4)]
    rows = []
    t_all = time.perf_counter()

    def intento(x0, ep2, ep3, opts):
        """Un NLP; devuelve (OF reevaluado, factible) o None."""
        ef.warm_start(m, x0)
        r = solve_opts(m, opts)
        if not r["term"].endswith(("optimal", "Optimal")) and r["term"] not in ("optimal", "locallyOptimal"):
            return None
        x = ef.extract_x(m)
        ev = ef.reevaluate(x, nm, cfg)
        if np.any(ev["G"] > 1e-6):
            return None
        F = ev["F"]
        if not (F[1] <= ep2 * (1 + 2 * TOL) and F[2] <= ep3 * (1 + 2 * TOL)):
            return None
        return F, x

    for n_, j in enumerate(sel):
        t0 = time.perf_counter()
        p = Fp[j]
        ep2, ep3 = p[1], p[2]
        ef.set_eps(m, ep2, ep3, None)
        kn = int(np.argmin(np.linalg.norm(Fen - (p - ideal) / (nadir - ideal), axis=1)))
        starts = [("cero", None), ("piloto", Xp[j])]
        if keys[kn] in npz:
            starts.append(("vecino_frente", npz[keys[kn]]))

        def multiarranque(opts, tag_sfx=""):
            res = {}
            for tag, x0 in starts:
                res[tag + tag_sfx] = intento(x0, ep2, ep3, opts)
            return res
        res = multiarranque(None)
        of1 = {k: (v[0][0] if v else np.nan) for k, v in res.items()}
        pil_peor = bool(res["piloto"] is not None and res["piloto"][0][0] > p[0] * (1 + TOL))
        pil_fallo = res["piloto"] is None

        def mejor(res):
            ok = {k: v for k, v in res.items() if v is not None}
            return min(ok.items(), key=lambda kv: kv[1][0][0]) if ok else (None, None)
        gan, val = mejor(res)

        def domina(F):
            return F[0] <= p[0] * (1 + TOL) and F[1] <= p[1] * (1 + TOL) and F[2] <= p[2] * (1 + TOL)
        reint = ""
        if (val is None or not domina(val[0])) and (pil_peor or pil_fallo):
            for q, opts in enumerate(RETRY):
                res2 = multiarranque(opts, f"@r{q + 1}")
                g2, v2 = mejor(res2)
                if v2 is not None and (val is None or v2[0][0] < val[0][0]):
                    gan, val = g2, v2
                    reint = f"r{q + 1}"
                if val is not None and domina(val[0]):
                    break
        row = dict(indice_piloto=int(I[j]), archivo=A[j], OF1_piloto=p[0], OF2_piloto=p[1], OF3_piloto=p[2])
        if val is None:
            row.update(OF1_exacto=np.nan, OF2_exacto=np.nan, OF3_exacto=np.nan, mejora_OF1_pct=np.nan,
                       dominada=False, arranque_ganador="", status="sin_factible")
        else:
            F = val[0]
            row.update(OF1_exacto=F[0], OF2_exacto=F[1], OF3_exacto=F[2],
                       mejora_OF1_pct=100.0 * (p[0] - F[0]) / p[0], dominada=bool(domina(F)),
                       arranque_ganador=gan, status="ok")
        row.update(f1_cero=of1["cero"], f1_piloto=of1["piloto"], f1_vecino=of1.get("vecino_frente", np.nan),
                   piloto_empeora=pil_peor, piloto_fallo=pil_fallo, reintento=reint,
                   tiempo_s=time.perf_counter() - t0)
        rows.append(row)
        if (n_ + 1) % 10 == 0:
            print(f"[{red}] {n_ + 1}/{len(sel)}  {time.perf_counter() - t_all:.0f} s", flush=True)
    df = pd.DataFrame(rows)
    salida = (os.path.join(d, "dominancia_dirigida.csv") if exp == "pilot"
              else os.path.join(ROOT, "results_v2", exp, f"dominancia_dirigida_{red}.csv"))
    df.to_csv(salida, index=False)

    n = len(df); k = int(df.dominada.sum())
    mj = df.mejora_OF1_pct.dropna()
    print(f"== {red}: probados {n}, dominados {k} ({100 * k / max(n, 1):.1f} %), sin_factible {(df.status != 'ok').sum()}, "
          f"mejora OF1 mediana {mj.median():.4f} %, max {mj.max():.4f} %, tiempo {time.perf_counter() - t_all:.0f} s")
    print(f"   piloto_empeora {int(df.piloto_empeora.sum())}, piloto_fallo {int(df.piloto_fallo.sum())}, "
          f"reintentos que ayudaron {(df.reintento != '').sum()}")
    print("   no dominados:")
    print(df[~df.dominada][["indice_piloto", "archivo", "OF1_piloto", "OF1_exacto", "mejora_OF1_pct", "status",
                            "arranque_ganador", "f1_piloto", "reintento"]].to_string())
    if n:
        ps = k / n
        lo, hi = wilson(k, n)
        pg = pct_malla / 100
        est = lambda q: 100 * (pg + (1 - pg) * q)
        census = len(sel) == len(nd)
        print(f"   ESTIMACION {red}: malla {pct_malla:.2f} % + {100 * (1 - pg):.2f} % x {100 * ps:.1f} % = {est(ps):.2f} %; "
              f"Wilson95 de la muestra [{100 * lo:.1f}, {100 * hi:.1f}] % -> [{est(lo):.2f}, {est(hi):.2f}] %"
              f"{' (censo: la muestra es toda la poblacion no dominada, el intervalo es conservador)' if census else ''}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--network", default="all")
    ap.add_argument("--max", type=int, default=150, help="tope de soluciones no dominadas a resolver con NLP")
    ap.add_argument("--exp", default="E3", help="carpeta de results_v2 con las soluciones (E3, pilot)")
    ap.add_argument("--max-sol", dest="max_sol", type=int, default=3000, help="muestra de soluciones factibles cargadas")
    a = ap.parse_args()
    for red in (["capurgana", "medellin"] if a.network == "all" else [a.network]):
        run(red, a.max, a.exp, a.max_sol)
