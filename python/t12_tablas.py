"""t12_tablas.py - T12: tablas LaTeX del manuscrito generadas desde results_v2 (sin transcribir cifras a mano).

    python python\\t12_tablas.py
Escribe JES_submission\\tables\\tab_hv_e3.tex (HV relativo, IGD+ y tiempo de las 13 configuraciones de E3).
"""
import os

import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
R2 = os.path.join(ROOT, "results_v2")
OUT = os.path.join(ROOT, "JES_submission", "tables")
NAME = {"nsga2": "NSGA-II", "nsga3": "NSGA-III", "moead": "MOEA/D", "rvea": "RVEA", "agemoea2": "AGE-MOEA-II",
        "smsemoa": "SMS-EMOA", "mopso": "MOPSO"}
OPN = {"sbx": "SBX", "de": "DE", "na": "--"}


def label(a, o):
    return NAME[a] if o == "na" else f"{NAME[a]} + {OPN[o]}"


def tab_hv_e3():
    s = {r: pd.read_csv(os.path.join(R2, "E3", f"summary_{r}.csv")).set_index(["algo", "op"])
         for r in ("medellin", "capurgana")}
    order = s["medellin"].sort_values("hv_rel_media", ascending=False).index
    best = {r: s[r].hv_rel_media.idxmax() for r in s}
    lines = [r"\begin{table}[t]", r"\centering\footnotesize\setlength{\tabcolsep}{1.8pt}",
             r"\caption{Default arm of the factorial experiment (E3): hypervolume relative to the exact front "
             r"(mean $\pm$ s.d. over 30 seeds), IGD$^+$ against the exact front and mean wall-clock time per run. "
             r"Best configuration per system in bold. Times were measured with four runs in parallel on four "
             r"physical cores and are comparable only within the table.}",
             r"\label{tab:hv}",
             r"\begin{tabular}{lcccccc}", r"\toprule",
             r" & \multicolumn{3}{c}{Grid-connected (33-node)} & \multicolumn{3}{c}{Isolated (27-node)} \\",
             r"\cmidrule(lr){2-4}\cmidrule(lr){5-7}",
             r"Configuration & HV$_\mathrm{rel}$ & IGD$^+$ & Time (s) & HV$_\mathrm{rel}$ & IGD$^+$ & Time (s) \\",
             r"\midrule"]
    for k in order:
        cells = [label(*k)]
        for r in ("medellin", "capurgana"):
            x = s[r].loc[k]
            hv = f"{x.hv_rel_media:.3f} $\\pm$ {x.hv_rel_std:.3f}"
            cells += [f"\\textbf{{{hv}}}" if k == best[r] else hv, f"{x.igd_plus_media:.3f}", f"{x.tiempo_media:.0f}"]
        lines.append(" & ".join(cells) + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}", r"\end{table}"]
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "tab_hv_e3.tex"), "w", encoding="utf-8") as f:
        f.write("% Generado por python/t12_tablas.py desde results_v2/E3/summary_<red>.csv. No editar a mano.\n")
        f.write("\n".join(lines).replace("& -0.0 ", "& 0.0 ").replace("& +0.0 ", "& 0.0 ") + "\n")


def tab_tuned():
    s = {r: pd.read_csv(os.path.join(R2, "E4", f"ajuste_vs_defecto_{r}.csv")).set_index(["algo", "op"])
         for r in ("medellin", "capurgana")}
    order = s["medellin"].sort_values("hv_rel_aj", ascending=False).index
    lines = [r"\begin{table}[t]", r"\centering\footnotesize\setlength{\tabcolsep}{4pt}",
             r"\caption{Tuned arm (E4) against the default arm (E3) on the test day: HV$_\mathrm{rel}$ (mean over "
             r"30 paired seeds) and the change $\Delta$. A $+$ or $-$ marks a significant "
             r"change (Wilcoxon signed-rank, Holm-corrected over the 13 configurations of each system, "
             r"$p<0.05$); $=$ marks no significant change.}",
             r"\label{tab:tuned}",
             r"\begin{tabular}{lcccccc}", r"\toprule",
             r" & \multicolumn{3}{c}{Grid-connected (33-node)} & \multicolumn{3}{c}{Isolated (27-node)} \\",
             r"\cmidrule(lr){2-4}\cmidrule(lr){5-7}",
             r"Configuration & Default & Tuned & $\Delta$ & Default & Tuned & $\Delta$ \\",
             r"\midrule"]
    for k in order:
        cells = [label(*k)]
        for r in ("medellin", "capurgana"):
            x = s[r].loc[k]
            d = x.hv_rel_aj - x.hv_rel_def
            cells += [f"{x.hv_rel_def:.3f}", f"{x.hv_rel_aj:.3f}",
                      f"{d:+.3f}\\,({x.signo})"]
        lines.append(" & ".join(cells) + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}", r"\end{table}"]
    with open(os.path.join(OUT, "tab_tuned.tex"), "w", encoding="utf-8") as f:
        f.write("% Generado por python/t12_tablas.py desde results_v2/E4/ajuste_vs_defecto_<red>.csv. "
                "No editar a mano.\n")
        f.write("\n".join(lines).replace("& -0.0 ", "& 0.0 ").replace("& +0.0 ", "& 0.0 ") + "\n")


def tab_sens():
    vlab = {"base": r"Base",
            "c_pack_usd_kwh=100": r"$c^{\mathrm{pack}}=100$", "c_pack_usd_kwh=300": r"$c^{\mathrm{pack}}=300$",
            "k_p=1": r"$k_p=1$", "k_p=2": r"$k_p=2$",
            "soc_min=0.1": r"$\underline{\mathrm{SoC}}=0.1$", "soc_min=0.3": r"$\underline{\mathrm{SoC}}=0.3$"}
    s = {r: pd.read_csv(os.path.join(R2, "E11", f"resumen_{r}.csv")).set_index(["representante", "variante"])
         for r in ("medellin", "capurgana")}
    lines = [r"\begin{table}[t]", r"\centering\footnotesize\setlength{\tabcolsep}{3pt}",
             r"\caption{One-at-a-time sensitivity on the test day (NSGA-II with DE, tuned; mean of 10 seeds, each "
             r"variant optimised and evaluated with its own model). Battery throughput of the TOPSIS schedule, and "
             r"change in ageing cost $f_4$ against the base model for the TOPSIS and "
             r"minimum-loss schedules. Base: $c^{\mathrm{pack}}=200$~USD/kWh, $k_p=1.5$, $\underline{\mathrm{SoC}}=0.2$.}",
             r"\label{tab:sens}",
             r"\begin{tabular}{lcccccc}", r"\toprule",
             r" & \multicolumn{3}{c}{Grid-connected (33-node)} & \multicolumn{3}{c}{Isolated (27-node)} \\",
             r"\cmidrule(lr){2-4}\cmidrule(lr){5-7}",
             r" & \multicolumn{2}{c}{TOPSIS} & Min.\ loss & \multicolumn{2}{c}{TOPSIS} & Min.\ loss \\",
             r"Variant & Thr.\ (kWh) & $\Delta f_4$ (\%) & $\Delta f_4$ (\%) & Thr.\ (kWh) & $\Delta f_4$ (\%) & "
             r"$\Delta f_4$ (\%) \\",
             r"\midrule"]
    for v, lab in vlab.items():
        cells = [lab]
        for r in ("medellin", "capurgana"):
            t, m = s[r].loc[("topsis", v)], s[r].loc[("min_perdidas", v)]
            cells += [f"{t.throughput_kwh:.0f}", "--" if v == "base" else f"{t.OF4_vs_base_pct:+.1f}",
                      "--" if v == "base" else f"{m.OF4_vs_base_pct:+.1f}"]
        lines.append(" & ".join(cells) + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}", r"\end{table}"]
    with open(os.path.join(OUT, "tab_sens.tex"), "w", encoding="utf-8") as f:
        f.write("% Generado por python/t12_tablas.py desde results_v2/E11/resumen_<red>.csv. No editar a mano.\n")
        f.write("\n".join(lines).replace("& -0.0 ", "& 0.0 ").replace("& +0.0 ", "& 0.0 ") + "\n")


def _redes():
    import importlib
    import sys
    sys.path.insert(0, os.path.join(ROOT, "python"))
    return {r: importlib.import_module(f"networks_v2.{r}") for r in ("medellin", "capurgana")}


def tab_systems():
    """Tabla 1: resumen de las dos redes (networks_v2) y del caso base con despacho cero (results_v2/E0)."""
    m = _redes()
    N = {r: m[r].NETWORK for r in m}
    fb = {r: pd.read_csv(os.path.join(R2, "E0", f"factibilidad_base_{r}.csv")) for r in m}
    cp = {r: pd.read_csv(os.path.join(R2, "E0", f"corriente_pico_ramas_{r}.csv")).iloc[0] for r in m}

    def row(lab, f):
        return f"{lab} & {f('medellin')} & {f('capurgana')} \\\\"
    rows = [
        row("Slack source", lambda r: "utility grid" if N[r]["type"] == "grid_connected" else "diesel generator"),
        row("Nodes / branches", lambda r: f"{len(N[r]['P_load_peak_kw'])} / {len(N[r]['branches'])}"),
        row("Base voltage (kV)", lambda r: f"{N[r]['V_base_kv']:g}"),
        row("Peak demand (kW)", lambda r: f"{sum(N[r]['P_load_peak_kw'].values()):,.1f}".replace(",", r"\,")),
        row("PV nodes", lambda r: ", ".join(str(n) for n, _ in N[r]["pv_generators"])),
        row("PV rating (kW)", lambda r: ", ".join(f"{p:g}" for _, p in N[r]["pv_generators"])),
        row("Battery nodes", lambda r: ", ".join(str(b[0]) for b in N[r]["batteries"])),
        row("Battery power (kW)", lambda r: ", ".join(f"{b[2]:g}" for b in N[r]["batteries"])),
        row("Battery energy (kWh)", lambda r: ", ".join(f"{p * t:.0f}" for _, _, p, _, t in N[r]["batteries"])),
        row("Energy price (USD/kWh)", lambda r: (f"{N[r]['C_energy_usd_kwh']:g} $\\times$ profile"
                                                 if any(c != 1 for c in m[r].COST_PROFILE_PU)
                                                 else f"{N[r]['C_energy_usd_kwh']:g}, flat")),
        row("PV maintenance (USD/kWh)", lambda r: f"{N[r]['C_maint_pv_usd_kwh']:g}"),
        row("CO$_2$ factor (kg/kWh)", lambda r: f"{N[r]['co2_factor_kg_kwh']:g}"),
        r"\midrule",
        row("Max.\\ loading, base case",
            lambda r: f"{100 * cp[r].ratio:.1f}\\% ({cp[r].rama.replace(',', '--').strip('()')}, h {cp[r].hora_pico})"),
        row("Min.\\ voltage, base case (p.u.)", lambda r: f"{fb[r].Vmin_pu.min():.3f}"),
    ]
    lines = [r"\begin{table}[t]", r"\centering\footnotesize\setlength{\tabcolsep}{4pt}",
             r"\caption{Test systems \cite{montano2024comparison}. Every battery has a round-trip efficiency of "
             r"0.95 and operates between SoC 0.2 and 0.9; voltage limits are 0.9--1.1~p.u. The last two rows are "
             r"the base case without battery dispatch on the test day (h: hour of the peak). Branch data are given in "
             r"\ref{app:data}.}",
             r"\label{tab:systems}",
             r"\begin{tabular}{@{}lll@{}}", r"\toprule",
             r" & Grid-connected & Isolated \\", r"\midrule", *rows,
             r"\bottomrule", r"\end{tabular}", r"\end{table}"]
    with open(os.path.join(OUT, "tab_systems.tex"), "w", encoding="utf-8") as f:
        f.write("% Generado por python/t12_tablas.py desde python/networks_v2 y results_v2/E0. No editar a mano.\n")
        f.write("\n".join(lines) + "\n")


def tab_branches():
    """Apéndice A: ramas de las dos redes (R, I_max) y carga pico del nodo receptor."""
    m = _redes()
    cols = []
    for r in ("medellin", "capurgana"):
        N = m[r].NETWORK
        cols.append([f"{i}--{j} & {R:.4f} & {I:g} & {N['P_load_peak_kw'][j]:g}" for i, j, R, I in N["branches"]])
    n = max(map(len, cols))
    cols = [c + [" & & &"] * (n - len(c)) for c in cols]
    lines = [r"\begin{table}[h]", r"\centering\scriptsize\setlength{\tabcolsep}{4pt}",
             r"\caption{Branch data: resistance $R$, ampacity $\bar I$ and peak load $P_j$ of the receiving node "
             r"$j$, after the audit of Section~\ref{sec:systems}.}",
             r"\label{tab:branches}",
             r"\begin{tabular}{@{}cccc@{\hspace{8mm}}cccc@{}}", r"\toprule",
             r"\multicolumn{4}{c}{Grid-connected (33-node)} & \multicolumn{4}{c}{Isolated (27-node)} \\",
             r"\cmidrule(r{8mm}){1-4}\cmidrule{5-8}",
             r"Branch & $R$ ($\Omega$) & $\bar I$ (A) & $P_j$ (kW) & Branch & $R$ ($\Omega$) & $\bar I$ (A) & "
             r"$P_j$ (kW) \\", r"\midrule",
             *[f"{a} & {b} \\\\" for a, b in zip(*cols)],
             r"\bottomrule", r"\end{tabular}", r"\end{table}"]
    with open(os.path.join(OUT, "tab_branches.tex"), "w", encoding="utf-8") as f:
        f.write("% Generado por python/t12_tablas.py desde python/networks_v2. No editar a mano.\n")
        f.write("\n".join(lines) + "\n")


def tab_params():
    """Apéndice B: hiperparámetros ajustados (E4/best_params_final.csv)."""
    import json
    sym = {"eta_c": r"$\eta_c$", "p_c": r"$p_c$", "F": r"$F$", "CR": r"$CR$", "eta_m": r"$\eta_m$",
           "p_m": r"$p_m n$", "n_neighbors": r"$T$", "prob_neighbor_mating": r"$\delta$", "c1": r"$c_1$", "c2": r"$c_2$",
           "w_max": r"$w_{\max}$", "w_min": r"$w_{\min}$"}
    b = pd.read_csv(os.path.join(R2, "E4", "best_params_final.csv"))
    b["k"] = [label(a, o) for a, o in zip(b.algo, b.op)]
    rows = []
    for _, r in b.sort_values("k").iterrows():
        p = json.loads(r.params)
        cells = []
        for k in sym:
            if k in p:
                v = p[k] * 72 if k == "p_m" else p[k]            # p_m en múltiplos de 1/n (n = 72 variables)
                cells.append(f"{sym[k]} {v:.0f}" if k == "n_neighbors" else f"{sym[k]} {v:.2f}")
        rows.append(f"{r.k} & " + ", ".join(cells) + r" \\")
    lines = [r"\begin{table}[h]", r"\centering\footnotesize",
             r"\caption{Tuned hyper-parameters (Section~\ref{sec:tuning}). $p_m$ is given in multiples of $1/n$, with "
             r"$n=72$ decision variables; $T$ is the MOEA/D neighbourhood size.}", r"\label{tab:params}",
             r"\begin{tabular}{@{}ll@{}}", r"\toprule", r"Configuration & Selected setting \\", r"\midrule", *rows,
             r"\bottomrule", r"\end{tabular}", r"\end{table}"]
    with open(os.path.join(OUT, "tab_params.tex"), "w", encoding="utf-8") as f:
        f.write("% Generado por python/t12_tablas.py desde results_v2/E4/best_params_final.csv. No editar a mano.\n")
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    tab_params()
    tab_systems()
    tab_branches()
    tab_hv_e3()
    tab_tuned()
    tab_sens()
