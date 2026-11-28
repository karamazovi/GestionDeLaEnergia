"""t14_escala_brecha_v2.py - T14 (revisión C2): la brecha de costo de los re-solves dirigidos, en escala del frente.

La mejora de OF1 de E3/dominancia_dirigida_<red>.csv está en % del costo diario; aquí se expresa también en USD y en
% del rango de OF1 del frente (nadir - ideal de results_v2/norm/<red>_final.csv).

    python python\\t14_escala_brecha_v2.py
Salida: results_v2\\E3\\brecha_escala.csv
"""
import os

import pandas as pd

R2 = os.path.join(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")), "results_v2")


def main():
    rows = []
    for red in ("medellin", "capurgana"):
        d = pd.read_csv(os.path.join(R2, "E3", f"dominancia_dirigida_{red}.csv"))
        d = d[d.dominada == True]                                                    # noqa: E712
        n = pd.read_csv(os.path.join(R2, "norm", f"{red}_final.csv")).set_index("tipo")
        rango = n.loc["nadir", "OF1"] - n.loc["ideal", "OF1"]
        usd = d.OF1_piloto - d.OF1_exacto
        rows.append(dict(red=red, n=len(d), rango_OF1_usd=rango, rango_OF1_pct_ideal=100 * rango / n.loc["ideal", "OF1"],
                         mediana_mejora_pct=d.mejora_OF1_pct.median(), max_mejora_pct=d.mejora_OF1_pct.max(),
                         mediana_mejora_usd=usd.median(), max_mejora_usd=usd.max(),
                         mediana_pct_del_rango=100 * usd.median() / rango, max_pct_del_rango=100 * usd.max() / rango))
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(R2, "E3", "brecha_escala.csv"), index=False)
    print(df.round(3).to_string())
    return df


if __name__ == "__main__":
    main()
