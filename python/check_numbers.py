"""check_numbers.py - T14: cada número del manuscrito debe tener origen en results_v2 (o en el diseño declarado).

    python python\\check_numbers.py            # informe en reports/T14_numeros.md; sale con 1 si queda alguno sin origen

Método
1. Se extraen los números del texto de manuscript_JES.tex (sin comentarios, \\label, \\ref, \\cite, \\input, \\url ni
   subíndices de símbolos). Las tablas \\input{tables/...} no se revisan aquí: las escribe t12_tablas.py desde los CSV.
2. Cada número se busca en los CSV de las carpetas de resultados que alimentan su sección (SECCIONES), con las
   transformaciones de unidad habituales (×100 para %, /1e3 para kWh→MWh y kg→t, /1e6 para USD→M USD, valor absoluto).
   Coincide si, redondeado a los decimales con que está escrito, difiere a lo más en 1 en el último dígito.
3. Lo que no coincide debe estar en DISENO (parámetros del modelo y del diseño experimental, con su origen) o en
   DERIVADOS (cifras calculadas a partir de varios CSV, con la expresión que las reproduce).
ponytail: la búsqueda por carpeta acepta cualquier celda de esa carpeta; para cifras de 1-2 dígitos significativos
puede coincidir por azar. Por eso los enteros de un dígito solo se aceptan por DISENO, no por búsqueda.
"""
import glob
import os
import re
import sys

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
R2 = os.path.join(ROOT, "results_v2")
TEX = os.path.join(ROOT, "JES_submission", "manuscript_JES.tex")

# sección (etiqueta de LaTeX o marca de texto) -> carpetas de results_v2 de las que salen sus cifras
TODAS = ["E0", "E1b", "E2", "E3", "E4", "E5", "E6", "E8", "E9", "E10", "E11", "norm"]
SECCIONES = [  # (regex que abre el tramo, carpetas)
    (r"\\begin\{abstract\}", TODAS), (r"\\begin\{highlights\}", TODAS),
    (r"\\section\{Introduction\}", TODAS),
    (r"\\label\{sec:systems\}", ["E0", "E6"]),
    (r"\\label\{sec:formulation\}", ["E0"]),
    (r"\\label\{sec:methods\}", ["E2", "E4"]),
    (r"\\label\{sec:design\}", ["E3", "E6"]),
    (r"\\label\{sec:model\}", ["E1b"]),
    (r"\\label\{sec:gap\}", ["E2", "E3", "E4", "E10"]),
    (r"\\label\{sec:operator\}", ["E3", "E4"]),
    (r"\\label\{sec:redundancy\}", ["E5"]),
    (r"\\label\{sec:annual\}", ["E6"]),
    (r"\\label\{sec:sota\}", ["E8"]),
    (r"\\label\{sec:sens\}", ["E11"]),
    (r"\\label\{sec:scale\}", ["E9"]),
    (r"\\subsection\{Limitations\}", TODAS),
    (r"\\label\{sec:conclusions\}", TODAS),
    (r"\\section\*\{CRediT", []),
]


def numeros_csv(carpetas):
    """Todos los valores numéricos de los CSV de esas carpetas (nivel 1 y 2; no las subcarpetas por corrida)."""
    vals = []
    for c in carpetas:
        for f in glob.glob(os.path.join(R2, c, "*.csv")) + glob.glob(os.path.join(R2, c, "*", "*.csv")):
            if os.sep + "parts" + os.sep in f or re.search(r"[\\/](run|seed|r)\d+", f):
                continue
            try:
                d = pd.read_csv(f)
            except Exception:
                continue
            v = d.select_dtypes("number").to_numpy(dtype=float).ravel()
            vals.append(v[np.isfinite(v)])
    v = np.concatenate(vals) if vals else np.array([])
    return np.unique(np.concatenate([v, 100 * v, v / 1e3, v / 1e6, np.abs(v), 100 * np.abs(v)]))


def limpiar(t):
    t = re.sub(r"(?<!\\)%.*", "", t)                                      # comentarios
    t = re.sub(r"\\(label|ref|eqref|cite|input|includegraphics|url|bibliography\w*|journal|affiliation|ead)"
               r"(\[[^\]]*\])?\{[^}]*\}", " ", t)
    t = re.sub(r"\\begin\{(figure\*?|table)\}\[[^\]]*\]", " ", t)
    t = re.sub(r"(\d)\\,(\d)", r"\1\2", t)                                 # 50\,963 -> 50963
    t = re.sub(r"[_^]\{[^}]*\}|[_^]\w", " ", t)                           # subíndices y exponentes de símbolos
    t = re.sub(r"\\[a-zA-Z]+", " ", t)                                     # macros
    return t


def extraer(t):
    """[(texto del número, valor, decimales, contexto)]; maneja a\\times10^{b} (el exponente ya se borró: se
    recupera antes de limpiar)."""
    out = []
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*\\times\s*10\^\{?(-?\d+)\}?", t):
        s = f"{m.group(1)}e{m.group(2)}"
        out.append((s, float(s), None, t[max(0, m.start() - 50):m.end() + 30]))
    t = re.sub(r"(\d+(?:\.\d+)?)\s*\\times\s*10\^\{?(-?\d+)\}?", " ", t)
    t = re.sub(r"10\^\{?3\}?", " 1000 ", t)
    c = limpiar(t)
    for m in re.finditer(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w.]*\d)", c):
        s = m.group(1)
        out.append((s, float(s), len(s.split(".")[1]) if "." in s else 0,
                    re.sub(r"\s+", " ", c[max(0, m.start() - 60):m.end() + 40])))
    return out


def coincide(x, dec, vals):
    if dec is None:                                  # notación científica: 2 cifras significativas
        return bool(np.any(np.isclose(vals, x, rtol=0.06)))
    tol = 10.0 ** (-dec) * 1.0001
    return bool(np.any(np.abs(np.round(vals, dec) - x) <= tol))


# --- cifras de diseño o del modelo (no salen de un CSV): valor -> origen
DISENO = {
    "0": "cero", "1": "uno / índice", "2": "dos", "3": "tres baterías", "4": "cuatro objetivos/núcleos",
    "5": "cinco (semillas E10, configuraciones, contribuciones)", "6": "seis (algoritmos, nodos, instancias)",
    "7": "nodo", "8": "8 días tipo", "9": "nueve baterías (E9)", "10": "10 semillas / malla 10x10x10",
    "12": "nodo 12", "13": "13 configuraciones", "14": "nodo 14", "15": "T_cal=15 años / eta_c=15", "18": "hora",
    "19": "nodo", "20": "20 MWh, 20 000 evaluaciones (E4)", "22": "nodo 22", "23": "nodo 23", "24": "24 h",
    "25": "nodo", "26": "nodo", "27": "27 nodos", "30": "30 semillas / eta_c en [5,30]", "31": "nodo 31",
    "33": "33 nodos", "50": "eta_m en [5,50] / vecindario", "55": "I_max rama 30-31 (networks_v2)",
    "100": "c_pack 100", "150": "150 trials", "200": "población / c_pack 200 / archivo MOPSO",
    "300": "c_pack 300", "1000": "malla de 10^3", "1500": "batería del nodo 31 (networks_v2)",
    "2000": "N_ref", "2019": "año de los datos de consumo (Grisales 2023)", "2015": "NASA POWER desde",
    "2024": "NASA POWER hasta", "0.1": "SoC_min alternativo", "0.2": "SoC_min / tasa", "0.3": "SoC_min alt.",
    "0.4": "w_min MOPSO", "0.5": "SoC0 / F de DE", "0.6": "p_c mínimo", "0.7": "delta MOEA/D", "0.8": "DoD_ref",
    "0.9": "SoC_max / CR / p_c / V_min", "0.95": "eficiencia de ida y vuelta", "1.1": "V_max / punto HV",
    "1.5": "k_p", "2.5": "c1,c2 máx.", "0.05": "inicialización ±5%", "60000": "presupuesto estándar",
    "300000": "presupuesto E10", "99000": "presupuesto E8 (reproduce Cortés-Caicedo)", "144": "6 x 24 variables",
    "216": "9 x 24 variables", "390": "13 x 30 corridas", "700": "55 A x 12.66 kV = 696 kW", "12.66": "V_base",
    "0.6.1": "versión de pymoo", "1e-8": "tolerancia de IPOPT", "1e-3": "peso de la penalización 10^3",
    "60": "60k", "0.0": "cero",
}
# --- cifras derivadas: (texto del número, fragmento del contexto) -> origen reproducible
DERIVADOS = {
    ("0.20", "SBX for DE"): "E3/summary: min de (DE-SBX) sin RVEA en Medellín = 0.196 (MOEA/D) -> 0.20",
    ("0.56", "SBX for DE"): "E3/summary: max de (DE-SBX) en Capurganá = 0.561 (AGE-MOEA-II)",
    ("0.20", "relative hypervolume by"): "igual que arriba",
    ("0.56", "relative hypervolume by"): "igual que arriba",
    ("4.43", "daily energy"): "suma de PV_PROFILE_PU de networks_v2/medellin.py = 4.428",
    ("3.84", "daily energy"): "suma de PV_PROFILE_PU de networks_v2/capurgana.py = 3.843",
    ("5.0", "below the"): "4.428/4.660-1 = -5.0 %", ("7.6", "below the"): "3.843/4.161-1 = -7.6 %",
    ("0.63", "peaks of"): "max PV_PROFILE_PU medellin = 0.6257", ("0.52", "peaks of"): "max capurgana = 0.5244",
    ("0.02", "falls to"): "DEMAND_PROFILE_PU capurgana h6 = 0.0219",
    ("2e-12", "within"): "tests/test_e0_power_flow.py: 1.8e-12 kV",
    ("131400", "calendar life"): "15 años x 8760 h", ("5475", "calendar term"): "15 años x 365 días",
    ("88", "exact hypervolume"): "E3/summary_medellin: max hv_rel_media = 0.881 (AGE-MOEA-II + DE)",
    ("96", "exact hypervolume"): "E3/summary_capurgana: max hv_rel_media = 0.958 (NSGA-II + DE)",
    ("92", "infeasible"): "E1b/resumen_<red>: frac_factible_v2 de sin_terminal = 0.076 y 0.066 -> 92.4 y 93.4 % infactibles",
    ("32", "wear by up to"): "E1b/resumen_medellin: OF4_error_declarado_pct de lineal, min_costo = +31.6",
    ("42", "seed"): "diseño: semilla 42r+7 (CLAUDE.md)",
    ("11", "2--11"): "diseño: rama 2-11 (networks_v2/capurgana.py)",
    ("95", "percentile"): "diseño: percentil 95", ("95", "Wilson"): "diseño: cota de Wilson al 95 %",
    ("99", "No pair"): "diseño: umbral de 99 % del HV (T07)",
    ("32", "-points on losses"): "diseño de T09: 32 puntos epsilon (reports/T09.md)",
    ("49", "rises in"): "E10/conv_<red>.csv: 49 de 50 corridas suben entre 60k y 300k (reports/T16.md)",
    ("50", "rises in"): "5 configuraciones x 5 semillas x 2 redes = 50",
}


def main():
    txt = open(TEX, encoding="utf-8").read()
    txt = txt[txt.index(r"\begin{abstract}"):txt.index(r"\section*{CRediT")]
    cortes = sorted((m.start(), dirs) for rx, dirs in SECCIONES for m in [re.search(rx, txt)] if m)
    filas, sin = [], 0
    cache = {}
    for k, (ini, dirs) in enumerate(cortes):
        fin = cortes[k + 1][0] if k + 1 < len(cortes) else len(txt)
        clave = tuple(dirs)
        if clave not in cache:
            cache[clave] = numeros_csv(dirs)
        for s, x, dec, ctx in extraer(txt[ini:fin]):
            der = next((v for (n, frag), v in DERIVADOS.items() if n == s and frag in ctx), None)
            # orden: derivado explícito -> CSV de la sección -> diseño (así «12» en «6--12 %» se respalda en un CSV
            # y no en «nodo 12»; el diseño solo absorbe lo que ningún resultado explica)
            if der:
                origen = "derivado: " + der
            elif (dec is None or dec > 0 or x >= 10) and coincide(x, dec, cache[clave]):
                origen = "CSV: " + ",".join(dirs) if len(dirs) < 6 else "CSV (todas)"
            elif s in DISENO or s.rstrip("0").rstrip(".") in DISENO:
                origen = "diseño: " + DISENO.get(s, DISENO.get(s.rstrip("0").rstrip("."), ""))
            else:
                origen, sin = "SIN ORIGEN", sin + 1
            filas.append((s, origen, ctx))
    with open(os.path.join(ROOT, "reports", "T14_numeros.md"), "w", encoding="utf-8") as f:
        f.write(f"# T14: origen de cada número del manuscrito\n\nGenerado por `python/check_numbers.py`. "
                f"{len(filas)} números; {sin} sin origen.\n\n| Número | Origen | Contexto |\n|---|---|---|\n")
        for s, o, c in filas:
            f.write(f"| {s} | {o} | {c.replace('|', '/')} |\n")
    tipos = pd.Series([o.split(":")[0] for _, o, _ in filas]).value_counts().to_dict()
    print(f"{len(filas)} números, {sin} sin origen; por tipo de origen: {tipos}")
    for s, o, c in filas:
        if o == "SIN ORIGEN":
            print(f"  {s:>10}  {c}")
    return 1 if sin else 0


if __name__ == "__main__":
    sys.exit(main())
