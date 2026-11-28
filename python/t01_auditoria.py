"""
t01_auditoria.py -- T01 (E0): auditoria de los datos de red contra Montano 2024 (principal) y
Grisales 2023 (secundaria), y factibilidad del caso base con despacho cero.

Entradas: texto extraido de los PDF (SCR) por pagina: montano_pXX.txt / grisales_pXX.txt.
Salidas en results_v2/E0/: tablas_montano2024_<red>.csv (transcripcion con pagina),
auditoria_<red>.csv, auditoria_<red>_grisales.csv, factibilidad_base_<red>.csv,
corriente_pico_ramas_<red>.csv.
Audita el código original (ems_phd/networks) y el residual de networks_v2 (corregida en T01).
Uso: python python/t01_auditoria.py [carpeta_txt]
"""
import csv
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
EMS = os.path.abspath(os.path.join(ROOT, "ems_phd"))
for p in (HERE, EMS, os.path.join(EMS, "networks")):
    if p not in sys.path:
        sys.path.insert(0, p)

TXT = sys.argv[1] if len(sys.argv) > 1 else (
    r"C:\Users\josem\AppData\Local\Temp\claude\1083720168fa3754"
    r"\95143742-4ce1-46bc-ac9d-85a9352802af\scratchpad\t01")
OUT = os.path.join(ROOT, "results_v2", "E0")
os.makedirs(OUT, exist_ok=True)
TOL = 1e-3

import importlib  # noqa: E402
import power_flow as pf  # noqa: E402
import objectives as v1  # noqa: E402

REDES = ("medellin", "capurgana")
NET_ORIG = {red: importlib.import_module(red) for red in REDES}                 # ems_phd/networks
NET_V2 = {red: importlib.import_module(f"networks_v2.{red}") for red in REDES}  # corregidas en T01
NET = NET_ORIG  # audit() lee esta global; main() la cambia a NET_V2 para la pasada residual


def txt(prefix, page):
    with open(os.path.join(TXT, f"{prefix}_p{page:02d}.txt"), encoding="utf-8") as f:
        return f.read()


def num(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


# ----------------------------------------------------------------------------- parseo
def parse_montano_branches(text):
    """Devuelve (urbana, rural): listas de (i, j, R, P, Imax) en orden de la tabla.
    Cada linea trae dos filas (columna izq. y der.). '19 125' (rural 13-14) se deja como el
    token literal '19 125' porque el PDF no muestra punto decimal legible."""
    text = text.replace("19 125 25 26 27", "19_125 25 26 27")
    i_urb = text.index("grid-connected DC MG (urban test system)")
    i_rur = text.index("standalone DC MG (rural test system)")
    i_t2 = text.index("Table 2\nLocations")
    out = []
    for seg in (text[i_urb:i_rur], text[i_rur:i_t2]):
        left, right = [], []
        for ln in seg.splitlines():
            tk = ln.split()
            if not tk or not re.fullmatch(r"\d+", tk[0]):
                continue
            tk = [t.replace("_", " ") for t in tk]
            if len(tk) == 10:
                left.append(tk[:5]); right.append(tk[5:])
            elif len(tk) == 5:
                left.append(tk)
            else:
                raise ValueError(f"linea inesperada: {ln!r}")
        out.append(left + right)
    return out


def parse_montano_der(text):
    """PV, baterias y Table 4. Devuelve dict por red."""
    pv = {"rural": [], "urbana": []}
    for ln in text.split("Table 2")[1].split("Table 3")[0].splitlines():
        tk = ln.split()
        if len(tk) == 5 and all(re.fullmatch(r"[\d.]+", t) for t in tk):
            pv["rural"].append((int(tk[1]), float(tk[2])))
            pv["urbana"].append((int(tk[3]), float(tk[4])))
    bat = {"rural": [], "urbana": []}
    cur = None
    for ln in text.split("Table 3")[1].splitlines():
        if "Standalone network" in ln:
            cur = "rural"
        elif "Grid-connected network" in ln:
            cur = "urbana"
        tk = ln.split()
        if cur and len(tk) == 6 and tk[2] in "ABC":
            bat[cur].append((int(tk[1]), tk[2], float(tk[3]), float(tk[4]), float(tk[5])))
    return pv, bat


def parse_table4(text):
    """Table 4 (Montano p10) / Table 5 (Grisales p13): CCG, CMDG, CMB, gamma."""
    res = {}
    for ln in text.splitlines():
        tk = ln.split()
        if tk[:1] == ["Grid-connected"] and len(tk) == 5:
            res["urbana"] = [float(t) for t in tk[1:]]
        elif tk[:1] == ["Standalone"] and len(tk) == 5:
            res["rural"] = [float(t) for t in tk[1:]]
    return res


def parse_grisales_branches(text, start, stop):
    rows = []
    seg = text[text.index(start):]
    if stop:
        seg = seg[:seg.index(stop)]
    for ln in seg.splitlines():
        if re.fullmatch(r"\d+ \d+ [\d.]+ [\d.]+ [\d.]+", ln.strip()):
            rows.append(ln.split())
    return rows


def grisales_fix_decimal(tok):
    """Heuristica SOLO para R en Grisales: el preprint pierde el punto ('17114'->1.7114,
    '14.680'->1.4680). Devuelve (valor, corregido?)."""
    if re.fullmatch(r"\d{5}", tok):
        return float(tok[0] + "." + tok[1:]), True
    m = re.fullmatch(r"(\d\d)\.(\d{3})", tok)
    if m:
        return float(m.group(1)[0] + "." + m.group(1)[1] + m.group(2)), True
    return float(tok), False


# ----------------------------------------------------------------------------- comparacion
def eq(a, b):
    if a is None or b is None:
        return False
    if isinstance(a, str) or isinstance(b, str):
        return str(a) == str(b)
    return abs(a - b) <= TOL * max(abs(a), abs(b))


def fmt(v):
    return "" if v is None else v


def audit(red, branches_pdf, pv_pdf, bat_pdf, par_pdf, pages, fuente, ref_net=None):
    """Genera filas [campo, valor_codigo, valor_pdf, coincide, pagina_pdf, nota].
    branches_pdf: lista de dicts i,j,R,P,I (valores numericos o 'ILEGIBLE'), en orden de tabla."""
    N = NET[red].NETWORK
    rows = []

    def add(campo, vc, vp, pag, nota=""):
        ok = eq(vc, vp) if not (isinstance(vp, str) and vp == "ILEGIBLE") else False
        rows.append([campo, fmt(vc), fmt(vp), ok, pag, nota])

    by_label = {(b["i"], b["j"]): (k, b) for k, b in enumerate(branches_pdf)}
    code_pairs = set()
    for k, (i, j, R, Im) in enumerate(N["branches"]):
        code_pairs.add((i, j))
        if (i, j) in by_label:
            _, b = by_label[(i, j)]
            nota = ""
        else:
            b = branches_pdf[k] if k < len(branches_pdf) else None
            nota = (f"rama ({i},{j}) del codigo NO esta en {fuente} con ese rotulo; comparado con la fila "
                    f"#{k + 1} de la tabla, rotulada ({b['i']},{b['j']})" if b else "sin fila")
        if b:
            add(f"R({i},{j})", R, b["R"], b["pag"], b.get("notaR", "") or nota)
            add(f"Imax({i},{j})", Im, b["I"], b["pag"], nota)
        else:
            add(f"R({i},{j})", R, None, "", nota)
            add(f"Imax({i},{j})", Im, None, "", nota)
    for k, b in enumerate(branches_pdf):
        if (b["i"], b["j"]) not in code_pairs:
            rows.append([f"rama_solo_{fuente}({b['i']},{b['j']})", "", f"R={b['R']} Imax={b['I']}", False,
                         b["pag"], f"fila #{k + 1} de la tabla sin rama de igual rotulo en el codigo"])
    # cargas por nodo j
    loads_pdf = {b["j"]: b for b in branches_pdf}
    for n, p in sorted(N["P_load_peak_kw"].items()):
        if n == N["slack_node"]:
            continue
        b = loads_pdf.get(n)
        if b is None:
            add(f"Pload({n})", p, None, "", f"nodo sin fila con j={n} en {fuente}")
        else:
            add(f"Pload({n})", p, b["P"], b["pag"], b.get("notaP", ""))
    for n in sorted(set(loads_pdf) - set(N["P_load_peak_kw"])):
        add(f"Pload({n})", None, loads_pdf[n]["P"], loads_pdf[n]["pag"], "nodo solo en la fuente")
    # PV
    pvc = dict(N["pv_generators"]); pvp = dict(pv_pdf)
    for n in sorted(set(pvc) | set(pvp)):
        add(f"PV({n}).P_kw", pvc.get(n), pvp.get(n), pages["pv"])
    # baterias
    bc = {b[0]: b for b in N["batteries"]}; bp = {b[0]: b for b in bat_pdf}
    for n in sorted(set(bc) | set(bp)):
        c = bc.get(n); p = bp.get(n)
        for idx, nm in ((1, "tipo"), (2, "P_kw"), (3, "t_carga_h"), (4, "t_descarga_h")):
            add(f"Bat({n}).{nm}", c[idx] if c else None, p[idx] if p else None, pages["bat"])
    # parametros
    for nm, vc, vp, pag, nota in par_pdf(N):
        add(nm, vc, vp, pag, nota)
    return rows


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


# ----------------------------------------------------------------------------- main
def main():
    global NET
    # ---- Montano
    p9 = txt("montano", 9); p10 = txt("montano", 10); p8 = txt("montano", 8)
    urb, rur = parse_montano_branches(p9)
    assert len(urb) == 32 and len(rur) == 26, (len(urb), len(rur))
    pv, bat = parse_montano_der(p9)
    t4 = parse_table4(p10)
    assert "±10%" in p8 or "10%" in p8 and "12.66 kV" in p8 and "23 kV" in p8

    def mk_branches(rows, pag):
        out = []
        for r in rows:
            d = dict(i=int(r[0]), j=int(r[1]), R=float(r[2]), pag=pag)
            if r[3] == "19 125":
                d["P"] = "ILEGIBLE"
                d["notaP"] = "PDF muestra '19 125' (espacio fino, sin punto): probablemente 191.25; Grisales (p11) dice 19125"
            else:
                d["P"] = float(r[3])
            d["I"] = float(r[4])
            out.append(d)
        return out
    mont = {"medellin": mk_branches(urb, 9), "capurgana": mk_branches(rur, 9)}
    red_key = {"medellin": "urbana", "capurgana": "rural"}
    # transcripcion
    for red in NET:
        k = red_key[red]
        rows = []
        for n, b in enumerate(mont[red], 1):
            rows.append(["rama", n, f"{b['i']}-{b['j']}", "R", b["R"], 9])
            rows.append(["rama", n, f"{b['i']}-{b['j']}", "P_j", b["P"], 9])
            rows.append(["rama", n, f"{b['i']}-{b['j']}", "Imax", b["I"], 9])
        for n, p in pv[k]:
            rows.append(["pv", n, "", "P_DG_kw", p, 9])
        for b in bat[k]:
            for nm, v in zip(("tipo", "P_kw", "tc_h", "td_h"), b[1:]):
                rows.append(["bateria", b[0], "", nm, v, 9])
        for nm, v in zip(("C_CG_usd_kwh", "C_MDG_usd_kwh", "C_MB_usd_kwh", "gamma_kg_kwh"), t4[k]):
            rows.append(["param", "", "", nm, v, 10])
        base_kv = 12.66 if red == "medellin" else 23.0
        rows.append(["param", "", "", "V_base_kv", base_kv, 8])
        rows.append(["param", "", "", "limite_tension", "+-10% de la nominal (0.9-1.1 pu)", 8])
        write_csv(os.path.join(OUT, f"tablas_montano2024_{red}.csv"),
                  ["tipo", "indice", "rotulo", "campo", "valor", "pagina_pdf"], rows)

    def params_montano(red):
        k = red_key[red]
        def f(N):
            t = t4[k]
            base = 12.66 if red == "medellin" else 23.0
            return [("C_energy_usd_kwh", N["C_energy_usd_kwh"], t[0], 10, ""),
                    ("C_maint_pv_usd_kwh", N["C_maint_pv_usd_kwh"], t[1], 10, ""),
                    ("C_maint_bat_usd_kwh", N["C_maint_bat_usd_kwh"], t[2], 10, ""),
                    ("co2_factor_kg_kwh", N["co2_factor_kg_kwh"], t[3], 10, ""),
                    ("V_base_kv", N["V_base_kv"], base, 8, "texto de Sec. 4"),
                    ("V_slack_kv", N["V_slack_kv"], base, 8, "texto de Sec. 4 (V_slack = base)"),
                    ("V_min_pu", N["V_min_pu"], 0.9, 8, "+-10% de la tension nominal (NTC 1340)"),
                    ("V_max_pu", N["V_max_pu"], 1.1, 8, "+-10% de la tension nominal (NTC 1340)")]
        return f

    hdr = ["campo", "valor_codigo", "valor_pdf", "coincide", "pagina_pdf", "nota"]
    for NET, suf in ((NET_ORIG, ""), (NET_V2, "_v2")):   # código original y residual tras corregir
        for red in NET:
            k = red_key[red]
            rows = audit(red, mont[red], pv[k], bat[k], params_montano(red),
                         {"pv": 9, "bat": 9}, "Montano")
            write_csv(os.path.join(OUT, f"auditoria_{red}{suf}.csv"), hdr, rows)
            print(f"[Montano{suf}] {red}: {sum(1 for r in rows if not r[3])} discrepancias de {len(rows)} campos")
    NET = NET_ORIG

    # ---- Grisales
    g11 = txt("grisales", 11); g12 = txt("grisales", 12); g13 = txt("grisales", 13)
    gb = {
        "capurgana": (parse_grisales_branches(g11, "Table 1: Electrical", None), 11),
        "medellin": (parse_grisales_branches(g12, "Table 2: Electrical", "Table 3"), 12),
    }
    # tabla 3/4 de Grisales: mismo formato que Montano
    gpv = {"rural": [], "urbana": []}
    for ln in g12.split("Table 3")[1].split("Table 4")[0].splitlines():
        tk = ln.split()
        if len(tk) == 5 and all(re.fullmatch(r"[\d.]+", t) for t in tk):
            gpv["rural"].append((int(tk[1]), float(tk[2])))
            gpv["urbana"].append((int(tk[3]), float(tk[4])))
    gbat = {"rural": [], "urbana": []}
    cur = None
    for ln in g12.split("Table 4")[1].splitlines():
        if "Standalone network" in ln:
            cur = "rural"
        elif "Grid-connected network" in ln:
            cur = "urbana"
        tk = ln.split()
        if cur and len(tk) == 6 and tk[2] in "ABC":
            gbat[cur].append((int(tk[1]), tk[2], float(tk[3]), float(tk[4]), float(tk[5])))
    g5 = {}
    lines = [l.strip() for l in g13.splitlines()]
    for a, l in enumerate(lines):
        if l == "Grid-connected":
            g5["urbana"] = [float(t) for t in lines[a + 1].split()]
        if l.startswith("Standalone "):
            g5["rural"] = [float(t) for t in l.split()[1:]]

    for red in NET:
        k = red_key[red]
        raw, pag = gb[red]
        branches = []
        for r in raw:
            Rv, fixed = grisales_fix_decimal(r[2])
            d = dict(i=int(r[0]), j=int(r[1]), R=Rv, P=float(r[3]), I=float(r[4]), pag=pag)
            if fixed:
                d["notaR"] = f"preprint imprime R='{r[2]}' (decimal omitido/desplazado); leido como {Rv}"
            if r[3] == "19125":
                d["P"] = "ILEGIBLE"
                d["notaP"] = "preprint imprime '19125' (sin punto); probablemente 191.25"
            branches.append(d)
        n_expected = 32 if red == "medellin" else 26
        assert len(branches) == n_expected, (red, len(branches))

        def params_g(N, k=k, red=red):
            t = g5[k]; base = 12.66 if red == "medellin" else 23.0
            return [("C_energy_usd_kwh", N["C_energy_usd_kwh"], t[0], 13, "Tabla 5 Grisales"),
                    ("C_maint_pv_usd_kwh", N["C_maint_pv_usd_kwh"], t[1], 13, ""),
                    ("C_maint_bat_usd_kwh", N["C_maint_bat_usd_kwh"], t[2], 13, ""),
                    ("co2_factor_kg_kwh", N["co2_factor_kg_kwh"], t[3], 13, ""),
                    ("V_base_kv", N["V_base_kv"], base, 11, "texto Sec. 4.1/4.2"),
                    ("V_min_pu", N["V_min_pu"], 0.9, 11, "+-10% (NTC 1340), solo texto de 4.1"),
                    ("V_max_pu", N["V_max_pu"], 1.1, 11, "+-10% (NTC 1340), solo texto de 4.1")]
        rows = audit(red, branches, gpv[k], gbat[k], params_g, {"pv": 12, "bat": 12}, "Grisales")
        write_csv(os.path.join(OUT, f"auditoria_{red}_grisales.csv"), hdr, rows)
        print(f"[Grisales] {red}: {sum(1 for r in rows if not r[3])} discrepancias de {len(rows)} campos")

    # ---- Factibilidad con despacho cero: datos originales (sufijo _original) y networks_v2 (sin sufijo)
    for red, mod, suf in [(r, NET_ORIG[r], "_original") for r in REDES] + [(r, NET_V2[r], "") for r in REDES]:
        N = mod.NETWORK
        fe = []; pico = {}
        for t in range(24):
            P_net = v1._build_P_net(N, mod.PV_PROFILE_PU, mod.DEMAND_PROFILE_PU, t, {})
            V, I, _, _, conv = pf.run(N, P_net)
            viol = pf.check_constraints(N, V, I)
            vb = N["V_base_kv"]
            vs = {n: v / vb for n, v in V.items() if n != N["slack_node"]}
            nmin = min(vs, key=vs.get)
            imax = {(i, j): im for (i, j, _, im) in N["branches"]}
            rat = {b: abs(I[b]) / imax[b] for b in I}
            wb = max(rat, key=rat.get)
            fe.append([t + 1, round(vs[nmin], 5), round(max(vs.values()), 5), nmin, f"({wb[0]},{wb[1]})",
                       round(abs(I[wb]), 3), imax[wb], round(rat[wb], 4),
                       sum(1 for s in viol if s.startswith("Current")),
                       sum(1 for s in viol if s.startswith("Voltage")), conv])
            for b, a in I.items():
                if b not in pico or abs(a) > pico[b][0]:
                    pico[b] = (abs(a), t + 1)
        write_csv(os.path.join(OUT, f"factibilidad_base_{red}{suf}.csv"),
                  ["hora", "Vmin_pu", "Vmax_pu", "nodo_Vmin", "rama_peor", "I_rama_peor_A", "Imax_rama_peor_A",
                   "ratio_I_Imax", "n_viol_corriente", "n_viol_tension", "convergio"], fe)
        imax = {(i, j): im for (i, j, _, im) in N["branches"]}
        pr = sorted(((f"({b[0]},{b[1]})", round(a, 3), h, imax[b], round(a / imax[b], 4))
                     for b, (a, h) in pico.items()), key=lambda r: -r[4])
        write_csv(os.path.join(OUT, f"corriente_pico_ramas_{red}{suf}.csv"),
                  ["rama", "I_pico_A", "hora_pico", "Imax_A", "ratio"], pr)
        hv = [r[0] for r in fe if r[8] or r[9]]
        print(f"[Factibilidad{suf}] {red}: horas con violacion {len(hv)}/24; "
              f"max ratio {max(r[7] for r in fe)}; Vmin global {min(r[1] for r in fe)}; "
              f"no convergio: {[r[0] for r in fe if not r[10]]}")
        print("   top10:", pr[:10])


if __name__ == "__main__":
    main()
