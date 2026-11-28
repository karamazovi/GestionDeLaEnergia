"""
t09_sota.py — T09/E8: réplica de la formulación de Cortés-Caicedo 2024/2025 (CC) en Medellín.

Subcomandos (desde la raíz, con el entorno ems-jes):
    python python\\t09_sota.py base                      caso base (despacho cero) de A y B
    python python\\t09_sota.py exact --var A|B           frente exacto biobjetivo (NLP multiarranque + SOCP)
    python python\\t09_sota.py moea  --var A|B --workers 2   NSGA-II (CC2025) y MOEA/D (run_v2), 10 semillas
    python python\\t09_sota.py table                      results_v2\\E8\\comparacion.csv

Configuración CC (objectives_v2 sin tocar): SoC 0.10-0.90, SoC0 = 0.5, eta_rt = 1, terminal cíclico,
modelo lineal, sin degradación, restricciones explícitas, I_max estricto, mantenimiento de batería C_MB·|P_B|.
Solo 2 objetivos: OF1 (costo) y OF2 (pérdidas).

Diferencias que se mantienen frente a CC (documentadas en el reporte):
  * CC fija SoC_24 = 0.5; el simulador exige SoC_24 >= SoC_0 (el NLP exacto usa =, ver exact_front terminal_equal).
  * CC penaliza V/I con beta = 1000 dentro de la FF; aquí son restricciones duras (G de evaluate_batch).
  * El mantenimiento se cobra sobre |P_B| (kWh por hora), como en objectives_v2.
  * NSGA-II: el «M_i = 0.0829» de CC no tiene equivalente directo en pymoo (la mutación PM de pymoo solo
    recibe prob y eta); se usa PM(prob = 0.0456, eta = 20) y se deja M_i sin traducir.
"""
import os
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import argparse
import importlib
import json
import multiprocessing as mp
import sys
import time

import numpy as np
import pandas as pd

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
for _p in (_HERE, os.path.join(_HERE, "..", "ems_phd")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import objectives_v2 as ov2                                     # noqa: E402
from objectives_v2_vec import evaluate_batch                    # noqa: E402

E8 = os.path.join(_ROOT, "results_v2", "E8")
VARS = {"A": "networks_sota.medellin_cc_a", "B": "networks_sota.medellin_cc_b"}
HV_REF = 1.1
N_EVAL = 99_000
N_RUNS = 10
TOL_G = 1e-9


CMB0 = False   # --cmb0: sensibilidad sin mantenimiento de batería (solo `exact`, salida en E8/<var>_cmb0)


def cfg_cc():
    return ov2.ModelConfig(soc_min=0.10, soc_max=0.90, soc_init=0.5, eta_rt=1.0, terminal="cyclic",
                           battery_model="linear", c_pack_usd_kwh=None, calendar_years=None,
                           constraints="explicit", current_limit="strict", bat_maintenance=not CMB0)


def load(var):
    m = importlib.import_module(VARS[var])
    return m, (m.NETWORK, m.PV_PROFILE_PU, m.DEMAND_PROFILE_PU, m.COST_PROFILE_PU)


def seed_of(run):
    return 42 * run + 7


def base_case(var):
    m, (net, pv, dem, cost) = load(var)
    r = ov2.evaluate(np.zeros(72), net, pv, dem, cost, cfg_cc())
    return dict(var=var, OF1=float(r["F"][0]), OF2=float(r["F"][1]), G0=float(r["G"][0]), G1=float(r["G"][1]),
                n_viol=int(r["info"]["n_viol"]))


# ======================================================================== frente exacto
def _ok_term(t):
    return t.lower().endswith("optimal")


def _starts(nm, rng):
    nB = len(nm.NETWORK["batteries"])
    pr = np.array([b[2] for b in nm.NETWORK["batteries"]], float)[:, None]
    out = [("cero", None)]
    for k in range(2):
        out.append((f"azar{k}", rng.uniform(-0.05, 0.05, (nB, 24)) * pr))
    heur = np.zeros((nB, 24))
    heur[:, 8:14] = -0.3 * pr          # carga en las horas de sol
    heur[:, 17:22] = 0.3 * pr          # descarga en la tarde
    out.append(("sol", heur))
    return [(t, None if x is None else x.reshape(-1)) for t, x in out]


def _best(ef, m, nm, cfg, k, starts, eps2=None):
    """Mejor NLP factible (reevaluado) entre los arranques. Devuelve dict o None."""
    best = None
    for tag, x0 in starts:
        if x0 is not None and not np.all(np.isfinite(x0)):
            continue
        ef.set_objective(m, k)
        ef.warm_start(m, x0)
        r = ef.solve(m)
        if not _ok_term(r["termination"]):
            continue
        if eps2 is not None and r["f2"] > eps2 * (1 + 1e-6):
            continue
        x = ef.extract_x(m)
        ev = ef.reevaluate(x, nm, cfg)
        if np.any(ev["G"] > 1e-6):
            continue
        c = dict(tag=tag, x=x, r=r, ev=ev, comp=ef.comp_max(m), val=r[f"f{k}"])
        if best is None or c["val"] < best["val"]:
            best = c
    return best


def exact_front(var, n_eps=30):
    import exact_front as ef
    nm, _ = load(var)
    cfg = cfg_cc()
    out = os.path.join(E8, var + ("_cmb0" if CMB0 else ""))
    os.makedirs(out, exist_ok=True)
    rng = np.random.default_rng(0)
    m = ef.build_model(nm, cfg, terminal_equal=True)
    rel = ef.build_relaxation(nm, cfg, with_eps=True, terminal_equal=True)
    t0 = time.perf_counter()
    ef.set_eps(m)                                  # sin epsilon
    st = _starts(nm, rng)
    # extremos
    rel.set_eps(1e9, 1e9, 1e9)
    lb1 = rel.solve(1)["LB"]
    e1 = _best(ef, m, nm, cfg, 1, st)
    lb2 = rel.solve(2)["LB"]
    e2 = _best(ef, m, nm, cfg, 2, st)
    assert e1 is not None and e2 is not None, "extremos infactibles"
    f2_hi = e1["r"]["f2"]                          # f2 del min-f1
    f2_lo = e2["r"]["f2"]                          # min f2
    grid = np.linspace(f2_hi, f2_lo, n_eps + 2)    # 30 interiores + los 2 extremos
    rows, xs = [], {}
    prev = e1["x"]
    for i, e in enumerate(grid):
        e_use = e if i < len(grid) - 1 else f2_lo * (1 + 1e-6)     # extremo f2: tolerancia numérica
        rel.set_eps(e_use, 1e9, 1e9)
        rr = rel.solve(1)
        ef.set_eps(m, e_use)
        starts = st + [("vecino", prev), ("min_f2", e2["x"]), ("min_f1", e1["x"])]
        if rr["status"] in ("optimal", "optimal_inaccurate"):
            xr = (rel.vars["Pdis"].value - rel.vars["Pch"].value).reshape(-1)
            starts.append(("relax", xr))
        b = _best(ef, m, nm, cfg, 1, starts, eps2=e_use)
        row = dict(i=i, eps2=e, LB=rr["LB"], estado_relax=rr["status"])
        if b is None:
            row.update(estado_nlp="sin_factible")
        else:
            prev = b["x"]
            ev = b["ev"]
            row.update(estado_nlp="ok", UB=b["r"]["f1"], gap=(b["r"]["f1"] - rr["LB"]) / abs(b["r"]["f1"]),
                       f1=b["r"]["f1"], f2=b["r"]["f2"], OF1=ev["F"][0], OF2=ev["F"][1],
                       G0=ev["G"][0], G1=ev["G"][1], comp_max=b["comp"], arranque=b["tag"],
                       soc24_min=float(ev["soc"][:, 24].min()), soc24_max=float(ev["soc"][:, 24].max()))
            xs[str(i)] = b["x"]
        rows.append(row)
        print(f"[{var}] {i + 1}/{len(grid)} eps2={e:.4f} {row.get('estado_nlp')} "
              f"OF1={row.get('OF1', float('nan')):.4f} {time.perf_counter() - t0:.0f} s", flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(out, "exact_front_bi.csv"), index=False)
    np.savez(os.path.join(out, "exact_front_bi_X.npz"), **xs)
    ext = pd.DataFrame([
        dict(extremo="min_f1", f1=e1["r"]["f1"], f2=e1["r"]["f2"], OF1=e1["ev"]["F"][0], OF2=e1["ev"]["F"][1],
             LB=lb1, arranque=e1["tag"]),
        dict(extremo="min_f2", f1=e2["r"]["f1"], f2=e2["r"]["f2"], OF1=e2["ev"]["F"][0], OF2=e2["ev"]["F"][1],
             LB=lb2, arranque=e2["tag"])])
    # diagnóstico: mismos extremos con SoC_24 >= SoC_0 (lo que permite el simulador de los MOEA)
    mg = ef.build_model(nm, cfg, terminal_equal=False)
    ef.set_eps(mg)
    g1 = _best(ef, mg, nm, cfg, 1, st)
    g2 = _best(ef, mg, nm, cfg, 2, st)
    ext = pd.concat([ext, pd.DataFrame([
        dict(extremo="min_f1_soc_geq", f1=g1["r"]["f1"], f2=g1["r"]["f2"], OF1=g1["ev"]["F"][0],
             OF2=g1["ev"]["F"][1], arranque=g1["tag"]),
        dict(extremo="min_f2_soc_geq", f1=g2["r"]["f1"], f2=g2["r"]["f2"], OF1=g2["ev"]["F"][0],
             OF2=g2["ev"]["F"][1], arranque=g2["tag"])])], ignore_index=True)
    ext.to_csv(os.path.join(out, "exact_extremos.csv"), index=False)
    print(ext.to_string())
    return df


def exact_ideal_nadir(var):
    """(ideal, nadir) en (OF1, OF2) a partir de los extremos del frente exacto (reevaluados)."""
    e = pd.read_csv(os.path.join(E8, var, "exact_extremos.csv")).set_index("extremo")
    ideal = np.array([e.loc["min_f1", "OF1"], e.loc["min_f2", "OF2"]])
    nadir = np.array([e.loc["min_f2", "OF1"], e.loc["min_f1", "OF2"]])
    return ideal, nadir


# ======================================================================== MOEA
from pymoo.core.problem import Problem                                    # noqa: E402


class CCProblem(Problem):
    """[OF1, OF2] normalizados por los extremos del frente exacto; G = (g_corriente, g_tensión)."""

    def __init__(self, var, ideal, nadir):
        m, (net, pv, dem, cost) = load(var)
        self.net, self.pv, self.dem, self.cost, self.cfg = net, pv, dem, cost, cfg_cc()
        pr = np.array([b[2] for b in net["batteries"]], float)
        xu = np.repeat(pr, 24)
        self.ideal, self.scale = np.asarray(ideal, float), np.asarray(nadir, float) - np.asarray(ideal, float)
        super().__init__(n_var=xu.size, n_obj=2, n_ieq_constr=2, xl=-xu, xu=xu)

    def _evaluate(self, X, out, *args, **kwargs):
        r = evaluate_batch(X, self.net, self.pv, self.dem, self.cost, self.cfg)
        out["F"] = (r["F"][:, :2] - self.ideal) / self.scale
        out["G"] = r["G"]


class CCPenalized(Problem):
    """Para MOEA/D (pymoo no admite restricciones allí): F_norm + 1e3·CV, como run_v2.PenalizedProblem."""

    def __init__(self, base):
        super().__init__(n_var=base.n_var, n_obj=2, n_ieq_constr=0, xl=base.xl, xu=base.xu)
        self.base = base

    def _evaluate(self, X, out, *args, **kwargs):
        o = {}
        self.base._evaluate(X, o)
        out["F"] = o["F"] + 1e3 * np.maximum(o["G"], 0.0).sum(axis=1, keepdims=True)


def make_x0(pop, xu, seed):
    """Inicialización mixta de run_v2 (cero, 50 % en ±5 % y el resto en ±P_rated); se importa tal cual."""
    import run_v2
    return run_v2.make_x0(pop, xu, seed)


def build_algo(algo, prob, seed):
    from pymoo.algorithms.moo.moead import MOEAD
    from pymoo.algorithms.moo.nsga2 import NSGA2
    from pymoo.core.population import Population
    from pymoo.operators.crossover.dex import DEX
    from pymoo.operators.crossover.sbx import SBX
    from pymoo.operators.mutation.pm import PM
    from pymoo.util.ref_dirs import get_reference_directions
    if algo == "nsga2":
        pop = 99                                              # CC2025: N = 99
        return NSGA2(pop_size=pop, sampling=Population.new("X", make_x0(pop, prob.xu, seed)),
                     crossover=SBX(eta=15, prob=0.6058), mutation=PM(eta=20, prob=0.0456),
                     eliminate_duplicates=True)
    if algo == "moead":
        rds = get_reference_directions("das-dennis", 2, n_partitions=99)     # 100 puntos
        return MOEAD(ref_dirs=rds, n_neighbors=20, decomposition=None, prob_neighbor_mating=0.9,
                     sampling=Population.new("X", make_x0(len(rds), prob.xu, seed)),
                     crossover=DEX(F=0.5, CR=0.9, variant="bin", n_diffs=1),
                     mutation=PM(eta=20, prob=1.0 / prob.n_var))
    raise ValueError(algo)


def hv2(F, ref=HV_REF):
    from pymoo.indicators.hv import HV
    F = np.asarray(F, float)
    return float(HV(ref_point=np.full(2, ref))(F)) if len(F) else 0.0


def moea_unit(args):
    var, algo, run = args
    seed = seed_of(run)
    d = os.path.join(E8, var)
    tag = os.path.join(d, f"{algo}_s{seed}")
    if os.path.exists(tag + "_F.csv"):
        return tag, "SKIP", 0.0
    from pymoo.optimize import minimize
    from pymoo.util.nds.non_dominated_sorting import NonDominatedSorting
    ideal, nadir = exact_ideal_nadir(var)
    base = CCProblem(var, ideal, nadir)
    alg = build_algo(algo, base, seed)
    np.random.seed(seed)
    t0 = time.perf_counter()
    if algo == "moead":
        res = minimize(CCPenalized(base), alg, ("n_eval", N_EVAL), seed=seed, verbose=False)
        Xp = res.pop.get("X")
    else:
        res = minimize(base, alg, ("n_eval", N_EVAL), seed=seed, verbose=False)
        Xp = res.pop.get("X")                                  # población final, se filtra abajo
    dt = time.perf_counter() - t0
    r = evaluate_batch(Xp, base.net, base.pv, base.dem, base.cost, base.cfg)
    Fraw, G = r["F"][:, :2], r["G"]
    ok = (G <= TOL_G).all(axis=1)
    if ok.any():
        idx = np.where(ok)[0]
        idx = idx[NonDominatedSorting().do(Fraw[idx], only_non_dominated_front=True)]
    else:
        idx = np.arange(len(Xp))
    Fn = (Fraw[idx] - ideal) / (nadir - ideal)
    os.makedirs(d, exist_ok=True)
    pd.DataFrame(Xp[idx]).add_prefix("x").to_csv(tag + "_X.csv", index=False)
    pd.DataFrame(G[idx], columns=["G0", "G1"]).to_csv(tag + "_G.csv", index=False)
    soc24 = r["soc"][idx][:, :, 24]
    meta = dict(var=var, algo=algo, seed=seed, run=run, n_eval=int(res.algorithm.evaluator.n_eval),
                n_sol=int(len(idx)), n_feasible=int(ok.sum()), hv=hv2(Fn) if ok.any() else 0.0,
                tiempo_s=dt, soc24_max=float(soc24.max()) if len(idx) else None)
    json.dump(meta, open(tag + "_meta.json", "w"), indent=1)
    tmp = tag + "_F.csv.tmp"
    pd.DataFrame(Fraw[idx], columns=["OF1", "OF2"]).to_csv(tmp, index=False)
    os.replace(tmp, tag + "_F.csv")                            # F al final: marca de unidad terminada
    return tag, "OK", dt


def run_moea(var, workers):
    tasks = [(var, a, r) for r in range(N_RUNS) for a in ("nsga2", "moead")]
    if workers <= 1:
        it = map(moea_unit, tasks)
    else:
        it = mp.get_context("spawn").Pool(workers).imap_unordered(moea_unit, tasks)
    for tag, st, dt in it:
        print(f"[{var}] {os.path.basename(tag)} {st} {dt:.0f} s", flush=True)


# ======================================================================== tabla
CC_LIT = [  # formulaciones_extraccion.md, valores literales (base: 6865.0130 USD, 1357.8724 kWh)
    ("CC2024 MOPSO", 6776.2520, 1293.1732, 91_233),
    ("CC2024 MOALO", 6793.0884, 1296.3247, 100_000),
    ("CC2025 NSGA-II", 6773.9027, 1282.8240, 99_000),
]
CC_BASE = (6865.0130, 1357.8724)


def build_table():
    rows = []
    for name, c, l, ne in CC_LIT:
        rows.append(dict(fuente=name, base_OF1=CC_BASE[0], base_OF2=CC_BASE[1], mejor_OF1=c, mejor_OF2=l,
                         red_costo_pct=100 * (CC_BASE[0] - c) / CC_BASE[0],
                         red_perdidas_pct=100 * (CC_BASE[1] - l) / CC_BASE[1], n_eval=ne))
    for var in ("A", "B"):
        b = base_case(var)
        ideal, nadir = exact_ideal_nadir(var)
        ex = pd.read_csv(os.path.join(E8, var, "exact_front_bi.csv"))
        ex = ex[ex.estado_nlp == "ok"]
        ex_c, ex_l = float(ex.OF1.min()), float(ex.OF2.min())
        Fe = (ex[["OF1", "OF2"]].to_numpy(float) - ideal) / (nadir - ideal)
        base_row = dict(base_OF1=b["OF1"], base_OF2=b["OF2"])

        def red(c, l):
            return dict(red_costo_pct=100 * (b["OF1"] - c) / b["OF1"], red_perdidas_pct=100 * (b["OF2"] - l) / b["OF2"])
        rows.append(dict(fuente=f"exacto {var}", **base_row, mejor_OF1=ex_c, mejor_OF2=ex_l, **red(ex_c, ex_l),
                         n_eval=np.nan, hv2d=hv2(_nd(Fe)), n_puntos=len(ex)))
        for algo, nombre in (("nsga2", "NSGA-II"), ("moead", "MOEA/D")):
            cs, ls, hvs, nes, ts = [], [], [], [], []
            for run in range(N_RUNS):
                tag = os.path.join(E8, var, f"{algo}_s{seed_of(run)}")
                if not os.path.exists(tag + "_F.csv"):
                    continue
                F = pd.read_csv(tag + "_F.csv").to_numpy(float)
                meta = json.load(open(tag + "_meta.json"))
                G = pd.read_csv(tag + "_G.csv").to_numpy(float)
                ok = (G <= TOL_G).all(axis=1)
                if not ok.any():
                    continue
                F = F[ok]
                cs.append(F[:, 0].min()); ls.append(F[:, 1].min())
                hvs.append(hv2((F - ideal) / (nadir - ideal))); nes.append(meta["n_eval"]); ts.append(meta["tiempo_s"])
            if not cs:
                continue
            mc, ml = float(np.mean(cs)), float(np.mean(ls))
            rows.append(dict(
                fuente=f"{nombre} {var}", **base_row, mejor_OF1=min(cs), mejor_OF2=min(ls),
                media_mejor_OF1=mc, std_mejor_OF1=float(np.std(cs, ddof=1)) if len(cs) > 1 else np.nan,
                media_mejor_OF2=ml, std_mejor_OF2=float(np.std(ls, ddof=1)) if len(ls) > 1 else np.nan,
                **red(min(cs), min(ls)), n_eval=int(np.mean(nes)), n_semillas=len(cs),
                hv2d=float(np.mean(hvs)), hv2d_std=float(np.std(hvs, ddof=1)) if len(hvs) > 1 else np.nan,
                tiempo_s=float(np.mean(ts)),
                gap_costo_vs_exacto_pct=100 * (min(cs) - ex_c) / ex_c, gap_perdidas_vs_exacto_pct=100 * (min(ls) - ex_l) / ex_l,
                gap_costo_media_vs_exacto_pct=100 * (mc - ex_c) / ex_c,
                gap_perdidas_media_vs_exacto_pct=100 * (ml - ex_l) / ex_l))
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(E8, "comparacion.csv"), index=False)
    with pd.option_context("display.width", 300, "display.max_columns", 40):
        print(df.to_string())
    return df


def _nd(F):
    from pymoo.util.nds.non_dominated_sorting import NonDominatedSorting
    return F[NonDominatedSorting().do(F, only_non_dominated_front=True)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["base", "exact", "moea", "table"])
    ap.add_argument("--var", default="A", choices=["A", "B"])
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--cmb0", action="store_true", help="exact sin mantenimiento de batería (sensibilidad)")
    a = ap.parse_args()
    global CMB0
    CMB0 = a.cmb0 and a.cmd == "exact"
    if a.cmd == "base":
        df = pd.DataFrame([base_case(v) for v in ("A", "B")])
        df.to_csv(os.path.join(E8, "caso_base.csv"), index=False)
        print(df.to_string())
    elif a.cmd == "exact":
        exact_front(a.var)
    elif a.cmd == "moea":
        run_moea(a.var, min(a.workers, 2))
    else:
        build_table()


if __name__ == "__main__":
    main()
