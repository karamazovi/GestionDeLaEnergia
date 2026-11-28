"""
run_v2.py - Runner v2 (T03): normalizacion (ideal/nadir) y experimentos multiobjetivo.

Uso (desde la raiz del proyecto):
    python python\\run_v2.py --exp norm  --network all
    python python\\run_v2.py --exp pilot --network all --runs 5 --ngen 100 --workers 4

Salidas bajo --out (por defecto results_v2):
    norm\\<red>.csv, <red>_X.csv, <red>_meta.json, parts\\<red>_k<k>.json
    <exp>\\<red>\\<algo>_<op>_s<seed>_{F,X,G}.csv, _meta.json, metrics.csv
Todo es reanudable: si el archivo existe, la unidad se salta. Semillas: seed = 42*run + 7.
"""
# un hilo BLAS por proceso (evita sobresuscripcion con multiprocessing)
import os
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import argparse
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

import pymoo                                                    # noqa: E402
from pymoo.algorithms.moo.moead import MOEAD                    # noqa: E402
from pymoo.algorithms.moo.nsga2 import NSGA2                    # noqa: E402
from pymoo.algorithms.moo.nsga3 import NSGA3                    # noqa: E402
from pymoo.algorithms.moo.rvea import RVEA                      # noqa: E402
from pymoo.algorithms.moo.age2 import AGEMOEA2                  # noqa: E402
from pymoo.algorithms.moo.sms import SMSEMOA                    # noqa: E402
from pymoo.algorithms.soo.nonconvex.de import DE                # noqa: E402
from pymoo.core.population import Population                   # noqa: E402
from pymoo.core.problem import ElementwiseProblem, Problem     # noqa: E402
from pymoo.util.nds.non_dominated_sorting import NonDominatedSorting   # noqa: E402
from pymoo.indicators.hv import HV                              # noqa: E402
from pymoo.operators.crossover.dex import DEX                   # noqa: E402
from pymoo.operators.crossover.sbx import SBX                   # noqa: E402
from pymoo.operators.mutation.pm import PM                      # noqa: E402
from pymoo.operators.sampling.rnd import FloatRandomSampling    # noqa: E402
from pymoo.optimize import minimize                             # noqa: E402
from pymoo.util.ref_dirs import get_reference_directions        # noqa: E402

import objectives_v2 as ov2                                     # noqa: E402
from ems_problem_v2 import EMSProblemV2, EMSProblemV2Batch      # noqa: E402
from objectives_v2_vec import evaluate_batch                    # noqa: E402
from mopso import MOPSO_EMS                                     # noqa: E402

OF = ["OF1", "OF2", "OF3", "OF4"]
NETS = ["medellin", "capurgana"]
TOL_G = 1e-9
TOL_SOC = 1e-6
HV_REF = 1.1   # punto de referencia del HV = 1.1 x nadir normalizado (en cada objetivo)


# Decision de Jose, 25-nov-2026: las baterias superan la capacidad de su alimentador, por lo que el
# muestreo uniforme casi nunca es factible. Poblacion inicial mixta, igual para todos los algoritmos:
# fila 0 = despacho cero; floor((pop-1)*INIT_SMALL_FRAC) filas uniformes en +-INIT_SMALL_AMP*P_rated;
# el resto uniforme en +-P_rated.
INIT_SMALL_FRAC = 0.5
INIT_SMALL_AMP = 0.05
INIT_TAG = "mixed_0+50%@5%"
# Decision de Jose, 25-nov-2026: MOEAD de pymoo no admite restricciones; se penaliza F + M*CV.
MOEAD_PENALTY = 1e3


def make_x0(pop, xu, seed):
    rng = np.random.default_rng(seed)
    n_small = int((pop - 1) * INIT_SMALL_FRAC)
    X = np.zeros((pop, xu.size))
    X[1:1 + n_small] = rng.uniform(-INIT_SMALL_AMP * xu, INIT_SMALL_AMP * xu, (n_small, xu.size))
    n_rest = pop - 1 - n_small
    X[1 + n_small:] = rng.uniform(-xu, xu, (n_rest, xu.size))
    return X


class PenalizedProblem(ElementwiseProblem):
    """Para MOEA/D: sin restricciones, F_pen = F_norm + MOEAD_PENALTY * sum(max(0, G))."""

    def __init__(self, base):
        super().__init__(n_var=base.n_var, n_obj=4, n_ieq_constr=0, xl=base.xl, xu=base.xu)
        self.base = base

    def _evaluate(self, x, out, *args, **kwargs):
        o = {}
        self.base._evaluate(x, o)
        out["F"] = o["F"] + MOEAD_PENALTY * np.maximum(o["G"], 0.0).sum()


class PenalizedProblemBatch(Problem):
    """Versión por lotes de PenalizedProblem (mismo F_pen = F_norm + 1e3·CV); `base` es EMSProblemV2Batch."""

    def __init__(self, base):
        super().__init__(n_var=base.n_var, n_obj=4, n_ieq_constr=0, xl=base.xl, xu=base.xu)
        self.base = base

    def _evaluate(self, X, out, *args, **kwargs):
        o = {}
        self.base._evaluate(X, o)
        out["F"] = o["F"] + MOEAD_PENALTY * np.maximum(o["G"], 0.0).sum(axis=1, keepdims=True)


def seed_of(run):
    return 42 * run + 7


def load_net(name, cfg_name):
    """(network, pv, demand, cost, ModelConfig) segun --cfg."""
    if cfg_name == "default":
        import importlib
        m = importlib.import_module(f"networks_v2.{name}")
        cfg = ov2.ModelConfig(current_limit="base_case")
    elif cfg_name == "legacy":
        import importlib
        m = importlib.import_module(f"networks.{name}")   # redes originales de ems_phd
        cfg = ov2.LEGACY
    else:
        raise ValueError(cfg_name)
    return m.NETWORK, m.PV_PROFILE_PU, m.DEMAND_PROFILE_PU, m.COST_PROFILE_PU, cfg


# ---------------------------------------------------------------- normalizacion

class SingleObjProblem(ElementwiseProblem):
    """Minimiza F[k] (unidades fisicas) con las mismas G del modelo."""

    def __init__(self, net, pv, dem, cost, cfg, k):
        p = [pr for (_, _, pr, _, _) in net["batteries"]]
        xu = np.repeat(p, 24).astype(float)
        super().__init__(n_var=xu.size, n_obj=1, n_ieq_constr=2, xl=-xu, xu=xu)
        self.net, self.pv, self.dem, self.cost, self.cfg, self.k = net, pv, dem, cost, cfg, k

    def _evaluate(self, x, out, *args, **kwargs):
        r = ov2.evaluate(x, self.net, self.pv, self.dem, self.cost, self.cfg)
        out["F"] = r["F"][self.k]
        out["G"] = r["G"]


class SingleObjProblemBatch(Problem):
    """Versión por lotes de SingleObjProblem."""

    def __init__(self, net, pv, dem, cost, cfg, k):
        p = [pr for (_, _, pr, _, _) in net["batteries"]]
        xu = np.repeat(p, 24).astype(float)
        super().__init__(n_var=xu.size, n_obj=1, n_ieq_constr=2, xl=-xu, xu=xu)
        self.net, self.pv, self.dem, self.cost, self.cfg, self.k = net, pv, dem, cost, cfg, k

    def _evaluate(self, X, out, *args, **kwargs):
        r = evaluate_batch(X, self.net, self.pv, self.dem, self.cost, self.cfg)
        out["F"] = r["F"][:, self.k:self.k + 1]
        out["G"] = r["G"]


def norm_task(args):
    red, k, pop, ngen, cfg_name, outdir, vec = args
    part = os.path.join(outdir, "norm", "parts", f"{red}_k{k}.json")
    if os.path.exists(part):
        return red, k, "SKIP", 0.0
    net, pv, dem, cost, cfg = load_net(red, cfg_name)
    prob = (SingleObjProblemBatch if vec else SingleObjProblem)(net, pv, dem, cost, cfg, k)
    # DE/rand/1/bin, CR=0.9, F=0.8 (valores clasicos de Storn y Price); factibilidad primero (pymoo)
    algo = DE(pop_size=pop, variant="DE/rand/1/bin", CR=0.9, F=0.8,
              sampling=Population.new("X", make_x0(pop, prob.xu, 7)))
    t0 = time.perf_counter()
    res = minimize(prob, algo, ("n_gen", ngen), seed=7, verbose=False)
    dt = time.perf_counter() - t0
    if res.X is not None:
        x = np.atleast_2d(res.X)[0]
    else:   # sin factibles (pymoo deja opt=None): el de menor violacion
        pop = res.pop
        x = pop[int(np.argmin(pop.get("CV")[:, 0]))].X
    r = ov2.evaluate(x, net, pv, dem, cost, cfg)
    os.makedirs(os.path.dirname(part), exist_ok=True)
    data = dict(red=red, k=k, x=x.tolist(), F=r["F"].tolist(), G=r["G"].tolist(),
                seed=7, n_eval=int(res.algorithm.evaluator.n_eval), tiempo_s=dt,
                pymoo=pymoo.__version__, cfg=cfg_name, init=INIT_TAG)
    with open(part + ".tmp", "w") as f:
        json.dump(data, f)
    os.replace(part + ".tmp", part)
    return red, k, "OK", dt


def assemble_norm(red, outdir, cfg_name):
    parts = []
    for k in range(4):
        p = os.path.join(outdir, "norm", "parts", f"{red}_k{k}.json")
        if not os.path.exists(p):
            return False
        parts.append(json.load(open(p)))
    rows = []
    for k, d in enumerate(parts):
        rows.append(dict(tipo=f"pago_k{k}", **dict(zip(OF, d["F"])), G0=d["G"][0], G1=d["G"][1], seed=d["seed"]))
    pay = np.array([d["F"] for d in parts])
    # ideal = min por columna (no la diagonal): un optimo monoobjetivo inexacto puede quedar por
    # encima de otra fila de la tabla de pagos; nadir = max por columna (estimador de tabla de pagos)
    ideal, nadir = pay.min(axis=0), pay.max(axis=0)
    rows.append(dict(tipo="ideal", **dict(zip(OF, ideal)), G0=np.nan, G1=np.nan, seed=7))
    rows.append(dict(tipo="nadir", **dict(zip(OF, nadir)), G0=np.nan, G1=np.nan, seed=7))
    nd = os.path.join(outdir, "norm")
    pd.DataFrame([d["x"] for d in parts], index=[f"k{k}" for k in range(4)]).to_csv(
        os.path.join(nd, f"{red}_X.csv"))
    json.dump(dict(red=red, cfg=cfg_name, pymoo=pymoo.__version__,
                   n_eval=[d["n_eval"] for d in parts], tiempo_s=[d["tiempo_s"] for d in parts],
                   tiempo_total_cpu_s=sum(d["tiempo_s"] for d in parts)),
              open(os.path.join(nd, f"{red}_meta.json"), "w"), indent=1)
    tmp = os.path.join(nd, f"{red}.csv.tmp")
    pd.DataFrame(rows).to_csv(tmp, index=False)
    os.replace(tmp, os.path.join(nd, f"{red}.csv"))   # el .csv se escribe al final: marca "terminado"
    return True


def run_norm(a, nets):
    todo = [(r, k, a.pop, a.ngen, a.cfg, a.out, a.vec) for r in nets for k in range(4)
            if not os.path.exists(os.path.join(a.out, "norm", f"{r}.csv"))]
    t0 = time.perf_counter()
    with mp.Pool(a.workers) as pool:
        for i, (r, k, st, dt) in enumerate(pool.imap_unordered(norm_task, todo), 1):
            print(f"[norm {i}/{len(todo)}] {r} k{k} {st} {dt:.1f}s (total {time.perf_counter()-t0:.0f}s)", flush=True)
    for r in nets:
        if not os.path.exists(os.path.join(a.out, "norm", f"{r}.csv")):
            assemble_norm(r, a.out, a.cfg)


# ------------------------------------------------------------ multiobjetivo

E3_EXPS = ("E3", "E4")     # experimentos que usan norm\<red>_final.csv y presupuesto por evaluaciones


def norm_path(outdir, red, exp="pilot"):
    """(ruta, etiqueta). En E3/E4: <red>_final.csv si existe (etiqueta 'final'); si no, el de DE ('de').
    El piloto sigue con el de DE."""
    if exp in E3_EXPS:
        pf = os.path.join(outdir, "norm", f"{red}_final.csv")
        if os.path.exists(pf):
            return pf, "final"
    return os.path.join(outdir, "norm", f"{red}.csv"), "de"


def read_norm(outdir, red, exp="pilot"):
    p, src = norm_path(outdir, red, exp)
    if not os.path.exists(p):
        raise SystemExit(f"ERROR: falta {p}. Corre primero: run_v2.py --exp norm --network {red}")
    if exp in E3_EXPS and src == "de":
        print(f"AVISO: {red}: no existe norm\\{red}_final.csv; se usa la normalizacion de DE ({p}), "
              f"que subestima el ideal", flush=True)
    df = pd.read_csv(p).set_index("tipo")
    ideal, nadir = df.loc["ideal", OF].to_numpy(float), df.loc["nadir", OF].to_numpy(float)
    if (nadir <= ideal).any():
        print(f"WARNING: {red}: nadir <= ideal en alguna columna (normalizacion degenerada)", flush=True)
    return ideal, nadir


# Hiperparametros copiados de run_experiments.py v1 (sin cambios):
#  NSGA-II : SBX(eta=15, prob=0.9), PM(eta=20, prob=1/72), duplicados eliminados.
#  NSGA-III: SBX(eta=20, prob=1.0), PM(eta=20, prob=1/72), ref dirs "energy" 4 obj, pop puntos, seed=1.
#  MOEA/D  : ref dirs "energy" (pop puntos, seed=1), n_neighbors=20, prob_neighbor_mating=0.9,
#            decomposition por defecto (Tchebycheff), DEX(F=0.5, CR=1.0, n_diffs=1) sin mutacion
#            explicita (v1 no la pasa: rige el PM por defecto de pymoo). Con operador sbx:
#            SBX(eta=20, prob=1.0) + PM(eta=20, prob=1/72), el fallback de v1.
#  Muestreo aleatorio uniforme. Para "de" en NSGA-II/III (no existe en v1): DEX(F=0.5, CR=1.0) + PM como arriba.
def build_algo(algo, op, pop, n_var, xu, seed):
    pm = PM(eta=20, prob=1.0 / n_var)
    smp = lambda n: Population.new("X", make_x0(n, xu, seed))   # init mixta (ver INIT_*)
    rd = lambda: get_reference_directions("energy", 4, pop, seed=1)
    if algo == "nsga2":
        cx = DEX(F=0.5, CR=1.0, n_diffs=1) if op == "de" else SBX(eta=15, prob=0.9)
        return NSGA2(pop_size=pop, sampling=smp(pop), crossover=cx, mutation=pm,
                     eliminate_duplicates=True)
    if algo == "nsga3":
        cx = DEX(F=0.5, CR=1.0, n_diffs=1) if op == "de" else SBX(eta=20, prob=1.0)
        rds = rd()
        return NSGA3(ref_dirs=rds, pop_size=pop, sampling=smp(len(rds)), crossover=cx,
                     mutation=pm, eliminate_duplicates=True)
    if algo == "moead":
        rds = rd()
        kw = dict(ref_dirs=rds, n_neighbors=20, decomposition=None, prob_neighbor_mating=0.9,
                  sampling=smp(len(rds)))
        if op == "de":
            kw["crossover"] = DEX(F=0.5, CR=1.0, n_diffs=1)
        else:
            kw["crossover"], kw["mutation"] = SBX(eta=20, prob=1.0), pm
        return MOEAD(**kw)
    raise ValueError(algo)


def default_op(algo, operator):
    if operator != "auto":
        return operator
    return "de" if algo == "moead" else "sbx"


# ------------------------------------------------------------------ E3 (T05)
ALGOS_E3 = ["nsga2", "nsga3", "moead", "rvea", "agemoea2", "smsemoa", "mopso"]
E3_NEVAL = 60_000
# Manejo de restricciones (regla uniforme): nativo de pymoo si el algoritmo lo admite (supervivencia con
# filter_infeasible=True: los factibles primero y, entre infactibles, el de menor CV; seleccion por
# torneo con CV o aleatoria); si no (MOEA/D) o si el algoritmo no usa G (MOPSO), F_norm + 1e3*CV y,
# al final, filtro de factibles no dominadas.
PENALIZED = ("moead", "mopso")
CH_NATIVE = "constraint_domination"
CH_PENALTY = "penalty M=1e3"
# MOPSO (python\mopso.py, v1), hiperparametros por defecto de v1 sin cambios:
#   pop_size = archive_size = pop (200), w 0.9 -> 0.4 lineal en n_gen/n_gen_total (n_gen_total = ceil(n_eval/pop)),
#   c1 = c2 = 2.0, v_max = 0.2*(xu-xl), mutacion gaussiana por variable con prob 1/n_var y sigma 0.1*(xu-xl),
#   lider por ruleta sobre crowding distance del archivo, pbest por dominancia (empate mutuo: 50 %).
# Solo cambia la posicion inicial (mixta, igual que los demas) y que el frente final sale del archivo externo.
MOPSO_HP = dict(w_init=0.9, w_final=0.4, c1=2.0, c2=2.0)


def e3_ops(op, n_var):
    """Operadores del factorial (T05), iguales para todos los algoritmos.
    sbx: SBX(eta=15, prob=0.9) + PM(eta=20, prob=1/n_var).
    de : DEX(F=0.5, CR=0.9, variant='bin', n_diffs=1) + PM. DEX de pymoo 0.6.1 hace DE/<base>/1/bin con los
         3 padres que entrega la seleccion del algoritmo: es 'rand/1' estricto donde la seleccion es aleatoria
         (RVEA) o vecinal (MOEA/D); en NSGA-II/III, AGE-MOEA-II y SMS-EMOA los padres vienen de un torneo."""
    pm = PM(eta=20, prob=1.0 / n_var)
    if op == "sbx":
        return SBX(eta=15, prob=0.9), pm
    if op == "de":
        return DEX(F=0.5, CR=0.9, variant="bin", n_diffs=1), pm
    raise ValueError(op)


def cached_refdirs(outdir, pop):
    """Direcciones de referencia 'energy' (4 obj, pop puntos, seed=1) en cache de disco."""
    p = os.path.join(outdir, "cache", f"refdirs_energy_4_{pop}.npy")
    if os.path.exists(p):
        try:
            return np.load(p)
        except Exception:
            pass
    rds = get_reference_directions("energy", 4, pop, seed=1)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = f"{p}.{os.getpid()}.tmp.npy"
    np.save(tmp, rds)
    try:
        os.replace(tmp, p)
    except OSError:      # Windows: otro worker lo esta escribiendo/leyendo; su copia vale igual (determinista)
        try:
            os.remove(tmp)
        except OSError:
            pass
    return rds


class MOPSOMixed(MOPSO_EMS):
    """MOPSO v1 con la inicializacion mixta del piloto como posiciones iniciales."""

    def __init__(self, x0, **kw):
        super().__init__(**kw)
        self._x0 = x0

    def _initialize_infill(self):
        return Population.new("X", self._x0)


def build_algo_e3(algo, op, pop, n_var, xu, seed, outdir, n_eval):
    cx, pm = e3_ops(op, n_var) if algo != "mopso" else (None, None)
    smp = lambda n: Population.new("X", make_x0(n, xu, seed))   # init mixta (ver INIT_*)
    if algo == "nsga2":
        return NSGA2(pop_size=pop, sampling=smp(pop), crossover=cx, mutation=pm, eliminate_duplicates=True)
    if algo == "agemoea2":
        return AGEMOEA2(pop_size=pop, sampling=smp(pop), crossover=cx, mutation=pm, eliminate_duplicates=True)
    if algo == "smsemoa":
        return SMSEMOA(pop_size=pop, sampling=smp(pop), crossover=cx, mutation=pm, eliminate_duplicates=True)
    if algo in ("nsga3", "moead", "rvea"):
        rds = cached_refdirs(outdir, pop)
        n = len(rds)       # pop efectiva = numero de ref dirs
        if algo == "nsga3":
            return NSGA3(ref_dirs=rds, pop_size=n, sampling=smp(n), crossover=cx, mutation=pm,
                         eliminate_duplicates=True)
        if algo == "rvea":
            return RVEA(ref_dirs=rds, sampling=smp(n), crossover=cx, mutation=pm, eliminate_duplicates=True)
        return MOEAD(ref_dirs=rds, n_neighbors=20, decomposition=None, prob_neighbor_mating=0.9,
                     sampling=smp(n), crossover=cx, mutation=pm)
    if algo == "mopso":
        alg = MOPSOMixed(make_x0(pop, xu, seed), pop_size=pop, archive_size=pop, **MOPSO_HP)
        alg._store_n_gen_total(int(np.ceil(n_eval / pop)))
        return alg
    raise ValueError(algo)


def tuned_params(outdir, algo, op):
    """Hiperparametros ganadores de la seleccion robusta (t06_seleccion_v2.py)."""
    df = pd.read_csv(os.path.join(outdir, "E4", "best_params_final.csv"))
    row = df[(df.algo == algo) & (df.op == op)]
    if len(row) != 1:
        raise SystemExit(f"ERROR: {algo}/{op} no esta en E4\\best_params_final.csv")
    return json.loads(row.params.iloc[0])


def unit_task(args):
    algo, op, red, seed, pop, ngen, cfg_name, outdir, exp, vec, n_eval_budget = args
    e3 = exp in E3_EXPS
    d = os.path.join(outdir, exp, red)
    tag = os.path.join(d, f"{algo}_{op}_s{seed}")
    if os.path.exists(tag + "_F.csv"):
        return tag, "SKIP", 0.0
    os.makedirs(d, exist_ok=True)
    net, pv, dem, cost, cfg = load_net(red, cfg_name)
    ideal, nadir = read_norm(outdir, red, exp)
    norm_src = norm_path(outdir, red, exp)[1]
    scale = nadir - ideal
    prob = (EMSProblemV2Batch if vec else EMSProblemV2)(net, pv, dem, cost, cfg, ideal, scale)
    if e3:
        if exp == "E4":   # brazo tuned (T06): misma unidad que E3, hiperparametros de best_params_final.csv
            import tune_v2
            assert pop == tune_v2.POP, "el ajuste se hizo con pop 200"
            alg = tune_v2.build_algo(algo, op, tuned_params(outdir, algo, op), prob.xu, seed, outdir,
                                     n_eval_budget)
        else:
            alg = build_algo_e3(algo, op, pop, prob.n_var, prob.xu, seed, outdir, n_eval_budget)
        # RVEA convierte n_eval en n_gen = ceil((n_eval - pop)/pop) y cuenta la poblacion inicial como una
        # generacion: con n_eval = presupuesto gasta una generacion menos. Se compensa sumando pop.
        term = ("n_eval", n_eval_budget + (alg.pop_size if algo == "rvea" else 0))
        penal = algo in PENALIZED
    else:
        alg = build_algo(algo, op, pop, prob.n_var, prob.xu, seed)
        term = ("n_gen", ngen)
        penal = algo == "moead"
    np.random.seed(seed)
    t0 = time.perf_counter()
    if penal:
        # MOEA/D (y MOPSO) no admiten restricciones: se optimiza F+M*CV y luego se re-evalua la poblacion final
        res = minimize((PenalizedProblemBatch if vec else PenalizedProblem)(prob), alg,
                       term, seed=seed, verbose=False)
        # MOPSO: el resultado es su archivo externo de no dominadas; los demas, la poblacion final
        Xp = res.algorithm._archive._X if algo == "mopso" else res.pop.get("X")
        if vec:
            r = evaluate_batch(Xp, net, pv, dem, cost, cfg)
            Fp, Gp = (r["F"] - ideal) / scale, r["G"]
        else:
            Fp, Gp = np.empty((len(Xp), 4)), np.empty((len(Xp), 2))
            for i, x in enumerate(Xp):
                r = ov2.evaluate(x, net, pv, dem, cost, cfg)
                Fp[i], Gp[i] = (r["F"] - ideal) / scale, r["G"]
        ok = (Gp <= TOL_G).all(axis=1)
        if ok.any():
            idx = np.where(ok)[0]
            idx = idx[NonDominatedSorting().do(Fp[idx], only_non_dominated_front=True)]
        else:
            idx = np.arange(len(Xp))
        Fn, X, G = Fp[idx], Xp[idx], Gp[idx]
    else:
        res = minimize(prob, alg, term, seed=seed, verbose=False)
        opt = res.opt if res.opt is not None else res.pop   # sin factibles: toda la poblacion final
        Fn, X, G = opt.get("F"), opt.get("X"), opt.get("G")
        if G is None or G.size == 0:
            G = np.zeros((len(Fn), 2))
        if algo == "rvea":
            # opt de RVEA es toda la poblacion final (factibles o no, dominadas o no): se deja el
            # frente factible no dominado, como en MOEA/D
            ok = (G <= TOL_G).all(axis=1)
            if ok.any():
                idx = np.where(ok)[0]
                idx = idx[NonDominatedSorting().do(Fn[idx], only_non_dominated_front=True)]
                Fn, X, G = Fn[idx], X[idx], G[idx]
    dt = time.perf_counter() - t0
    feas = (G <= TOL_G).all(axis=1)
    # violaciones de SoC terminal: se reevalua la X final
    n_soc = 0
    if vec and len(X):
        soc = evaluate_batch(X, net, pv, dem, cost, cfg)["soc"]            # (n, n_bat, 25)
        n_soc = int((soc[:, :, 24] < soc[:, :, 0] - TOL_SOC).any(axis=1).sum())
    elif not vec:
        for x in X:
            soc = ov2.evaluate(x, net, pv, dem, cost, cfg)["soc"]
            if (soc[:, 24] < soc[:, 0] - TOL_SOC).any():
                n_soc += 1
    # HV sobre el frente factible normalizado (F-ideal)/(nadir-ideal); ref 1.1 en cada objetivo
    hv = float(HV(ref_point=np.full(4, HV_REF))(Fn[feas])) if feas.any() else 0.0
    Fraw = prob.to_raw(Fn)
    pd.DataFrame(X).add_prefix("x").to_csv(tag + "_X.csv", index=False)
    pd.DataFrame(G, columns=["G0", "G1"]).to_csv(tag + "_G.csv", index=False)
    meta = dict(algo=algo, op=op, red=red, seed=seed, pop=pop, ngen=ngen, cfg=cfg_name,
                n_eval=int(res.algorithm.evaluator.n_eval), pymoo=pymoo.__version__,
                n_sol=int(len(Fn)), n_feasible=int(feas.sum()), n_soc_terminal_viol=int(n_soc),
                hv=hv, tiempo_s=dt, init=INIT_TAG, vectorized=bool(vec),
                constraint_handling=CH_PENALTY if penal else CH_NATIVE)
    if e3:
        meta.update(norm_source=norm_src, n_eval_target=n_eval_budget, ngen=None, pop_eff=int(len(res.pop)))
    if exp == "E4":
        meta["params"] = tuned_params(outdir, algo, op)
    json.dump(meta, open(tag + "_meta.json", "w"), indent=1)
    tmp = tag + "_F.csv.tmp"
    pd.DataFrame(Fraw, columns=OF).to_csv(tmp, index=False)
    os.replace(tmp, tag + "_F.csv")           # F al final y atomico: marca "unidad terminada"
    return tag, "OK", dt


def rebuild_metrics(outdir, exp, red):
    d = os.path.join(outdir, exp, red)
    rows = []
    for f in sorted(os.listdir(d)):
        if f.endswith("_meta.json"):
            rows.append(json.load(open(os.path.join(d, f))))
    if rows:
        cols = ["algo", "op", "red", "seed", "n_sol", "n_feasible", "n_soc_terminal_viol", "hv", "tiempo_s",
                "pop", "ngen", "n_eval", "cfg", "pymoo"]
        df = pd.DataFrame(rows)
        cols += [c for c in ("vectorized", "norm_source", "constraint_handling", "pop_eff", "n_eval_target")
                 if c in df]
        df[cols].to_csv(os.path.join(d, "metrics.csv"), index=False)


def safe_unit_task(args):
    """Una unidad que falla no tumba el pool: se registra y se sigue (reanudable al relanzar)."""
    try:
        return unit_task(args)
    except Exception as e:      # noqa: BLE001
        import traceback
        algo, op, red, seed = args[:4]
        tag = os.path.join(args[7], args[8], red, f"{algo}_{op}_s{seed}")
        os.makedirs(os.path.dirname(tag), exist_ok=True)
        with open(tag + "_error.txt", "w") as f:
            f.write(traceback.format_exc())
        return tag, f"FAIL {type(e).__name__}: {e}", 0.0


def run_multi(a, nets):
    e3 = a.exp in E3_EXPS
    algos = ALGOS_E3 if a.algos.strip().lower() == "all" else [s.strip().lower() for s in a.algos.split(",")]
    opspec = ("sbx,de" if e3 else "auto") if a.operator == "auto" else a.operator
    ops = [s.strip().lower() for s in opspec.split(",")]
    bad = [o for o in ops if o not in ("auto", "sbx", "de")]
    if bad or (not e3 and "mopso" in algos):
        raise SystemExit(f"ERROR: operador {bad} o algoritmo no valido para {a.exp}")
    for r in nets:
        read_norm(a.out, r, a.exp)    # falla pronto si falta
    if e3 and any(al in ("nsga3", "moead", "rvea") for al in algos):
        cached_refdirs(a.out, a.pop)      # se construye una vez aqui, antes de abrir el pool
    units = []
    for r in nets:
        for al in algos:
            for op in (["na"] if al == "mopso" else dict.fromkeys(default_op(al, o) for o in ops)):
                for run in range(a.runs):
                    units.append((al, op, r, seed_of(run), a.pop, a.ngen, a.cfg, a.out, a.exp, a.vec, a.n_eval))
    t0 = time.perf_counter()
    fails = []
    with mp.Pool(a.workers) as pool:
        for i, (tag, st, dt) in enumerate(pool.imap_unordered(safe_unit_task, units), 1):
            if st.startswith("FAIL"):
                fails.append((tag, st))
            print(f"[{a.exp} {i}/{len(units)}] {os.path.basename(tag)} {st} {dt:.1f}s "
                  f"(total {time.perf_counter()-t0:.0f}s)", flush=True)
    for r in nets:
        if os.path.isdir(os.path.join(a.out, a.exp, r)):
            rebuild_metrics(a.out, a.exp, r)
    if fails:
        print(f"[FAIL] {len(fails)} unidades fallaron (ver *_error.txt):", flush=True)
        for t, s in fails:
            print("  ", os.path.basename(t), s, flush=True)
        raise SystemExit(1)


def main():
    ap = argparse.ArgumentParser(description="Runner v2 del EMS (T03)")
    ap.add_argument("--exp", choices=["norm", "pilot", "E3", "E4"], required=True)
    ap.add_argument("--network", choices=NETS + ["all"], default="all")
    ap.add_argument("--algos", default=None)
    ap.add_argument("--operator", default="auto",
                    help="auto | sbx | de | lista 'sbx,de' (auto = sbx,de en E3/E4)")
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--ngen", type=int, default=300, help="generaciones (piloto/norm)")
    ap.add_argument("--n-eval", dest="n_eval", type=int, default=E3_NEVAL,
                    help="presupuesto de evaluaciones por unidad en E3/E4")
    ap.add_argument("--pop", type=int, default=200)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--cfg", choices=["default", "legacy"], default="default")
    ap.add_argument("--out", default=os.path.join(_ROOT, "results_v2"))
    ap.add_argument("--no-vec", dest="vec", action="store_false",
                    help="evaluacion elementwise (por defecto: por lotes, objectives_v2_vec)")
    a = ap.parse_args()
    a.out = os.path.abspath(a.out)
    if a.algos is None:
        a.algos = "all" if a.exp in E3_EXPS else "nsga2,moead,nsga3"
    nets = NETS if a.network == "all" else [a.network]
    if a.exp == "norm":
        run_norm(a, nets)
    else:
        run_multi(a, nets)
    print("[DONE]", flush=True)


if __name__ == "__main__":
    main()
