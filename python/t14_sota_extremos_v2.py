"""t14_sota_extremos_v2.py - T14: comparación con Cortés-Caicedo 2024/2025 usando los EXTREMOS de sus frentes.

T09 comparó contra la columna «Best» de CC2024 Tabla 5 / CC2025 Tabla 4, que es el mejor punto de EQUILIBRIO en 100
corridas, no el mínimo de cada objetivo. Los mínimos reportados son los puntos A (mínimas pérdidas) y C (mínimo
costo) de CC2024 Tabla 4 (p. 9) y CC2025 Tabla 3 (p. 10). Valores literales de esas tablas (verificados el 27-nov-2026).

    python python\\t14_sota_extremos_v2.py
Salida: results_v2\\E8\\comparacion_extremos.csv
"""
import os

import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
E8 = os.path.join(ROOT, "results_v2", "E8")
CC_BASE = (6865.0130, 1357.8724)                      # caso base que reportan CC2024 y CC2025
CC_EXT = [  # (método, fuente, costo en C [USD], pérdidas en A [kWh])
    ("MOALO", "CC2024 Tabla 4 (A2, C2)", 6811.6183, 1287.6348),
    ("MOPSO", "CC2024 Tabla 4 (A1, C1)", 6801.5734, 1282.1532),
    ("NSGA-II", "CC2025 Tabla 3 (puntos A y C)", 6773.1551, 1258.7924),
]


def main():
    base = pd.read_csv(os.path.join(E8, "caso_base.csv")).set_index("var").loc["A"]
    rows = []
    for tag, d in (("C_MB=0.2913", "A"), ("C_MB=0", "A_cmb0")):
        ex = pd.read_csv(os.path.join(E8, d, "exact_front_bi.csv"))
        ex = ex[ex.estado_nlp == "ok"]
        c0, l0 = float(ex.OF1.min()), float(ex.OF2.min())
        rows.append(dict(caso=tag, metodo="exacto A", fuente=f"results_v2/E8/{d}/exact_front_bi.csv",
                         costo_min=c0, perdidas_min=l0))
        for m, src, c, l in CC_EXT:
            rows.append(dict(caso=tag, metodo=m, fuente=src, costo_min=c, perdidas_min=l,
                             red_costo_pct=100 * (CC_BASE[0] - c) / CC_BASE[0],
                             red_perdidas_pct=100 * (CC_BASE[1] - l) / CC_BASE[1],
                             gap_costo_vs_exacto_pct=100 * (c - c0) / c0,
                             gap_perdidas_vs_exacto_pct=100 * (l - l0) / l0))
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(E8, "comparacion_extremos.csv"), index=False)
    print(df.round(3).to_string())
    assert abs(base.OF2 - CC_BASE[1]) / CC_BASE[1] < 1e-4   # la variante A reproduce el caso base
    return df


if __name__ == "__main__":
    main()
