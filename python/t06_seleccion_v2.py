"""
t06_seleccion_v2.py - T06 (E4): seleccion robusta de la configuracion ajustada.

Por que: optuna.best_trial es el maximo de UN trial (una instancia, una semilla). El HV crudo depende mucho de la
instancia (Capurgana ~0.7, Medellin ~0.6), y el 26-nov-2026 los 13 best_trial salieron de la instancia mas facil de
su estudio (uno de ellos, AGE-MOEA-II+DE, es el trial 1, un arranque aleatorio de TPE): maldicion del ganador.

Procedimiento:
  1. Candidatos por estudio = configuracion por defecto de E3 + los TOP_K trials con mayor HV / mediana del HV de su
     instancia (quita el efecto instancia), sin parametros repetidos.
  2. Cada candidato corre en las 6 instancias de entrenamiento (2 redes x 3 dias de T08) con la MISMA semilla por
     instancia para todos los candidatos (numeros aleatorios comunes), 20 000 evaluaciones (como el ajuste).
  3. Gana la mayor media de HV en las 6. Si gana la de defecto, tuned = default.
Nunca se usa el dia de prueba (perfil base de Montano).

Uso:  python python\\t06_seleccion_v2.py --workers 4        (reanudable: una fila por unidad en parts\\)
Salida: results_v2\\E4\\seleccion_unidades.csv, seleccion.csv, best_params_final.csv
"""
import os
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import argparse
import json
import multiprocessing as mp
import sys

import numpy as np
import pandas as pd

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

TOP_K = 5
N_EVAL = 20_000
SEED_INST = 5000          # semilla de la instancia k = SEED_INST + k (distinta de E3: 42r+7, y del ajuste: 1000+n)
E4 = os.path.join(_ROOT, "results_v2", "E4")
PAIRS = [(a, o) for a in ["nsga2", "nsga3", "moead", "rvea", "agemoea2", "smsemoa"] for o in ("sbx", "de")] \
        + [("mopso", "na")]


def default_params(algo, op):
    """Hiperparametros de E3 (run_v2.e3_ops, build_algo_e3 y MOPSO_HP) en el formato de tune_v2.build_algo."""
    if algo == "mopso":
        return dict(w_max=0.9, w_min=0.4, c1=2.0, c2=2.0)
    p = dict(eta_c=15.0, p_c=0.9) if op == "sbx" else dict(F=0.5, CR=0.9)
    p.update(eta_m=20.0, p_m=1.0 / 72)
    if algo == "moead":
        p.update(n_neighbors=20, prob_neighbor_mating=0.9)
    return p


def candidates(trials, algo, op, k=TOP_K):
    """trials: DataFrame con number, value, instancia, params (dict). -> lista de (etiqueta, params)."""
    t = trials.copy()
    t["score"] = t["value"] / t.groupby("instancia")["value"].transform("median")
    t = t.sort_values(["score", "number"], ascending=[False, True])
    out, seen = [("default", default_params(algo, op))], set()
    for _, r in t.iterrows():
        key = json.dumps(r["params"], sort_keys=True)
        if key in seen:
            continue
        seen.add(key)
        out.append((f"trial{int(r['number'])}", dict(r["params"])))
        if len(out) == k + 1:
            break
    return out


def load_trials(algo, op):
    import optuna
    import tune_v2 as tv
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    st = optuna.load_study(study_name=f"{algo}_{op}", storage=tv.make_storage(E4, algo, op))
    rows = [dict(number=t.number, value=t.value, instancia=t.user_attrs["instancia"], params=t.params)
            for t in st.trials if t.state == optuna.trial.TrialState.COMPLETE]
    return pd.DataFrame(rows)


def unit(args):
    algo, op, cand, params, k = args
    part = os.path.join(E4, "seleccion", "parts", f"{algo}_{op}_{cand}_i{k}.json")
    if os.path.exists(part):
        return json.load(open(part))
    import tune_v2 as tv
    red, dia = tv.instance_of_trial(k)
    hv, nf, ns, dt = tv.run_unit(algo, op, params, red, dia, SEED_INST + k, N_EVAL,
                                 os.path.join(E4, "norm"), os.path.join(E4, "cache"))
    row = dict(algo=algo, op=op, candidato=cand, instancia=f"{red}_d{dia}", seed=SEED_INST + k, hv=hv,
               n_feasible=nf, n_sol=ns, tiempo_s=dt, params=json.dumps(params, sort_keys=True))
    os.makedirs(os.path.dirname(part), exist_ok=True)
    with open(part + ".tmp", "w") as f:
        json.dump(row, f)
    os.replace(part + ".tmp", part)
    return row


def pick(units):
    """units: DataFrame de unidades -> (resumen por candidato, ganador por algo/op)."""
    s = (units.groupby(["algo", "op", "candidato", "params"], sort=False)
         .agg(hv_media=("hv", "mean"), hv_sd=("hv", "std"), n_inst=("hv", "size")).reset_index())
    win = s.loc[s.groupby(["algo", "op"], sort=False)["hv_media"].idxmax()].reset_index(drop=True)
    return s, win


def main():
    ap = argparse.ArgumentParser(description="T06: seleccion robusta de hiperparametros")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    import tune_v2 as tv
    import run_v2 as rv
    rv.cached_refdirs(os.path.join(E4, "cache"), tv.POP)
    jobs, cand_rows = [], []
    for algo, op in PAIRS:
        for cand, p in candidates(load_trials(algo, op), algo, op):
            cand_rows.append(dict(algo=algo, op=op, candidato=cand))
            jobs += [(algo, op, cand, p, k) for k in range(tv.N_INST)]
    print(f"{len(jobs)} unidades de {N_EVAL} evaluaciones", flush=True)
    rows = []
    with mp.get_context("spawn").Pool(a.workers) as pool:
        for i, r in enumerate(pool.imap_unordered(unit, jobs), 1):
            rows.append(r)
            print(f"[{i}/{len(jobs)}] {r['algo']}/{r['op']} {r['candidato']} {r['instancia']} HV={r['hv']:.4f}",
                  flush=True)
    u = pd.DataFrame(rows).sort_values(["algo", "op", "candidato", "instancia"])
    u.to_csv(os.path.join(E4, "seleccion_unidades.csv"), index=False)
    s, win = pick(u)
    d = s.groupby(["algo", "op"])["hv_media"].transform(lambda v: v[s.loc[v.index, "candidato"] == "default"].iloc[0])
    s["mejora_vs_default"] = s["hv_media"] - d
    s.to_csv(os.path.join(E4, "seleccion.csv"), index=False)
    win[["algo", "op", "candidato", "params", "hv_media", "hv_sd"]].to_csv(
        os.path.join(E4, "best_params_final.csv"), index=False)
    print(win[["algo", "op", "candidato", "hv_media"]].to_string(), flush=True)


if __name__ == "__main__":
    main()
