"""t03_normalizacion_final.py: normalizacion final a partir de NLP + frente exacto + E3.

  ideal = minimo por objetivo entre la tabla de pagos del NLP (results_v2/E2/<red>/payoff_nlp.csv),
          el frente exacto E2 (exact_front.csv) y las soluciones factibles de E3;
  nadir = maximo por objetivo de las filas de la tabla de pagos del NLP.
Por defecto solo imprime y escribe results_v2/E3/norm_propuesta_<red>.csv (con la diferencia relativa
frente a results_v2/norm/<red>_final.csv vigente). Con --write sobrescribe norm/<red>_final.csv.
Uso: python python/t03_normalizacion_final.py [--exp E3] [--network all] [--write]
"""
import argparse
import glob
import os

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
R2 = os.path.join(ROOT, "results_v2")
OF = ["OF1", "OF2", "OF3", "OF4"]
NETS = ["medellin", "capurgana"]


def _factibles(exp, red):
    """F fisica de las soluciones factibles de results_v2/<exp>/<red> (vacia si no hay datos)."""
    out = []
    for fF in sorted(glob.glob(os.path.join(R2, exp, red, "*_F.csv"))):
        try:
            F = pd.read_csv(fF).to_numpy(float)
            G = pd.read_csv(fF[:-len("_F.csv")] + "_G.csv").to_numpy(float)
        except Exception:
            continue  # unidad a medio escribir
        out.append(F[(G <= 1e-9).all(axis=1)])
    return np.vstack(out) if out else np.empty((0, 4))


def proponer(red, exp):
    pay = pd.read_csv(os.path.join(R2, "E2", red, "payoff_nlp.csv"))[OF].to_numpy(float)
    ex = pd.read_csv(os.path.join(R2, "E2", red, "exact_front.csv"))[OF].to_numpy(float)
    e3 = _factibles(exp, red)
    fuentes = {"NLP": pay, "frente": ex, exp: e3}
    mins = {k: v.min(axis=0) for k, v in fuentes.items() if len(v)}
    ideal = np.min(np.vstack(list(mins.values())), axis=0)
    src = [min(mins, key=lambda k: mins[k][j]) for j in range(4)]
    nadir = pay.max(axis=0)
    assert (nadir > ideal).all(), (red, ideal, nadir)
    vig = pd.read_csv(os.path.join(R2, "norm", f"{red}_final.csv")).set_index("tipo")
    v_id, v_na = vig.loc["ideal", OF].to_numpy(float), vig.loc["nadir", OF].to_numpy(float)
    prop = pd.DataFrame([dict(tipo="ideal", **dict(zip(OF, ideal)), fuente="|".join(src)),
                         dict(tipo="nadir", **dict(zip(OF, nadir)), fuente="NLP|NLP|NLP|NLP")])
    dif = pd.DataFrame([dict(tipo="dif_rel_ideal", **dict(zip(OF, (ideal - v_id) / np.abs(v_id)))),
                        dict(tipo="dif_rel_nadir", **dict(zip(OF, (nadir - v_na) / np.abs(v_na))))])
    print(f"== {red} (soluciones {exp} factibles: {len(e3)})")
    print(f"  ideal {np.round(ideal, 3)} {src}  vigente {np.round(v_id, 3)}")
    print(f"  nadir {np.round(nadir, 3)}  vigente {np.round(v_na, 3)}")
    print("  dif relativa ideal", np.array2string(dif.loc[0, OF].to_numpy(float), precision=2),
          " nadir", np.array2string(dif.loc[1, OF].to_numpy(float), precision=2))
    return prop, dif


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp", default="E3")
    ap.add_argument("--network", default="all")
    ap.add_argument("--write", action="store_true", help="sobrescribe norm/<red>_final.csv")
    a = ap.parse_args()
    for red in (NETS if a.network == "all" else [a.network]):
        prop, dif = proponer(red, a.exp)
        os.makedirs(os.path.join(R2, a.exp), exist_ok=True)
        pd.concat([prop, dif], ignore_index=True).to_csv(
            os.path.join(R2, a.exp, f"norm_propuesta_{red}.csv"), index=False)
        if a.write:
            prop.to_csv(os.path.join(R2, "norm", f"{red}_final.csv"), index=False)
            print(f"  escrito norm/{red}_final.csv")


if __name__ == "__main__":
    main()
