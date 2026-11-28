"""Figuras exploratorias (no son las finales de T12).
Uso: C:\\Users\\josem\\AppData\\Local\\Programs\\Python\\Python312\\python.exe python\\figs_exploratorias.py
(el matplotlib del entorno ems-jes se cae al dibujar con 0xc06d007f, una DLL que no carga; pendiente de reparar sin E4 corriendo)
Lee solo CSV de results_v2 y los perfiles heredados de ../ems_phd (solo lectura). Salida: results_v2/figs/*.png"""
import glob
import importlib.util
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R2 = os.path.join(ROOT, "results_v2")
OUT = os.path.join(R2, "figs")
os.makedirs(OUT, exist_ok=True)

# paleta validada (dataviz, modo claro), orden fijo
C1, C2, C3, C4, C7 = "#257de0", "#f47230", "#00b894", "#f2a600", "#6a4ce2"
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": AXIS, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.spines.top": False,
    "axes.spines.right": False, "axes.titlesize": 11, "axes.titlecolor": INK, "legend.frameon": False,
    "lines.linewidth": 2, "figure.dpi": 130, "savefig.bbox": "tight"})
REDES = {"medellin": "Medellín (conectada)", "capurgana": "Capurganá (aislada, diésel)"}


def _ems_phd(red):
    p = os.path.join(ROOT, "..", "ems_phd", "networks", f"{red}.py")
    spec = importlib.util.spec_from_file_location(f"old_{red}", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def fig_perfiles():
    mon = pd.read_csv(os.path.join(R2, "E0", "perfiles_montano2024_fig2_fig3.csv"))
    cc = pd.read_csv(os.path.join(R2, "E8", "perfiles_cc_digitalizados.csv"))
    cc = cc[cc.variante == "A"]
    h = np.arange(24)                                  # índice 0 = primera hora del día
    fig, ax = plt.subplots(2, 2, figsize=(10, 6.4), sharex=True)
    for j, red in enumerate(REDES):
        old = _ems_phd(red)
        dt = pd.read_csv(os.path.join(R2, "E6", f"dias_tipo_{red}.csv"))
        nasa = (dt[[f"pv_h{k:02d}" for k in range(24)]].to_numpy() * dt.peso.to_numpy()[:, None]).sum(0)
        a = ax[0, j]
        a.plot(h, old.PV_PROFILE_PU, color=C2, ls="--", label="heredado (ems_phd)")
        a.plot(h, mon[f"pv_{red}"], color=C1, label="Montano 2024, Fig. 2 (vectorial)")
        a.plot(h, nasa, color=C3, label="NASA POWER 2015–2024 (media días tipo)")
        if red == "medellin":
            a.plot(h, cc.pv_pu, ls="none", marker="o", ms=4, color=C7, label="Cortés-Caicedo 2024, Fig. 3")
        a.set_title(f"PV — {REDES[red]}")
        a.set_ylabel("p.u. de la potencia instalada")
        a.set_ylim(0, 1.05)
        b = ax[1, j]
        b.plot(h, old.DEMAND_PROFILE_PU, color=C2, ls="--", label="heredado (ems_phd)")
        b.plot(h, mon[f"dem_{red}"], color=C1, label="Montano 2024, Fig. 2")
        if red == "medellin":
            b.plot(h, cc.demanda_pu, ls="none", marker="o", ms=4, color=C7, label="Cortés-Caicedo 2024")
        b.set_title(f"Demanda — {REDES[red]}")
        b.set_ylabel("p.u. de la demanda pico")
        b.set_xlabel("hora (índice 0 = primera hora)")
        b.set_ylim(0, 1.05)
        b.set_xticks(range(0, 24, 3))
    ax[0, 0].legend(fontsize=8, loc="upper left")
    ax[1, 0].legend(fontsize=8, loc="lower right")
    fig.savefig(os.path.join(OUT, "f1_perfiles.png"))
    plt.close(fig)


def _units():
    return {r: pd.read_csv(os.path.join(R2, "E3", f"units_{r}.csv")) for r in REDES}


OPC = {"de": C1, "sbx": C2, "na": C3}
OPN = {"de": "DE + PM", "sbx": "SBX + PM", "na": "MOPSO (sin operador)"}
ALG = {"nsga2": "NSGA-II", "nsga3": "NSGA-III", "moead": "MOEA/D", "rvea": "RVEA", "agemoea2": "AGE-MOEA-II",
       "smsemoa": "SMS-EMOA", "mopso": "MOPSO"}


def fig_hv_configs(U):
    fig, ax = plt.subplots(1, 2, figsize=(11, 5.2))
    rng = np.random.default_rng(0)
    for a, red in zip(ax, REDES):
        u = U[red]
        g = u.groupby(["algo", "op"]).hv_rel.mean().sort_values()
        for y, ((al, op), m) in enumerate(g.items()):
            v = u[(u.algo == al) & (u.op == op)].hv_rel.to_numpy()
            a.scatter(v, y + rng.uniform(-0.18, 0.18, len(v)), s=9, color=OPC[op], alpha=0.55, lw=0)
            a.plot([m, m], [y - 0.32, y + 0.32], color=INK, lw=2)
        a.set_yticks(range(len(g)))
        a.set_yticklabels([f"{ALG[al]} · {op.upper() if op != 'na' else '—'}" for al, op in g.index])
        a.axvline(1.0, color=INK2, lw=1, ls=":")
        a.text(0.995, len(g) - 0.6, "frente exacto = 1", ha="right", va="center", color=INK2, fontsize=8)
        a.set_xlim(0, 1.02)
        a.set_xlabel("HV relativo al frente exacto (30 semillas; raya = media)")
        a.set_title(REDES[red])
    for op in ("de", "sbx", "na"):
        ax[0].scatter([], [], color=OPC[op], s=20, label=OPN[op])
    ax[0].legend(loc="lower right", fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "f2_hv_configuraciones.png"))
    plt.close(fig)


def fig_interaccion(U):
    fig, ax = plt.subplots(1, 2, figsize=(10, 4.2), sharey=True)
    orden = ["nsga2", "nsga3", "moead", "rvea", "agemoea2", "smsemoa"]
    for a, red in zip(ax, REDES):
        u = U[red]
        for op in ("sbx", "de"):
            m = [u[(u.algo == al) & (u.op == op)].hv_rel.mean() for al in orden]
            s = [u[(u.algo == al) & (u.op == op)].hv_rel.std() for al in orden]
            a.errorbar(range(6), m, yerr=s, color=OPC[op], marker="o", ms=6, capsize=3, label=OPN[op])
        mp = u[u.algo == "mopso"].hv_rel.mean()
        a.axhline(mp, color=C3, lw=1.5, ls="--", label="MOPSO")
        a.set_xticks(range(6))
        a.set_xticklabels([ALG[x] for x in orden], rotation=25)
        a.set_title(REDES[red])
        a.set_ylim(0, 1.0)
    ax[0].set_ylabel("HV relativo medio (± desv.)")
    ax[0].legend(fontsize=8, loc="lower left")
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "f3_interaccion_algo_operador.png"))
    plt.close(fig)


def _feasible_F(red, algo, op):
    out = []
    for fF in glob.glob(os.path.join(R2, "E3", red, f"{algo}_{op}_s*_F.csv")):
        F = pd.read_csv(fF).to_numpy(float)
        G = pd.read_csv(fF[:-6] + "_G.csv").to_numpy(float)
        out.append(F[(G <= 1e-9).all(axis=1)])
    return np.vstack(out)


def fig_frente(U):
    mejor = {r: U[r].groupby(["algo", "op"]).hv_rel.mean().idxmax() for r in REDES}
    pares = [(0, 1, "OF1 costo (USD/día)", "OF2 pérdidas (kWh/día)"),
             (0, 3, "OF1 costo (USD/día)", "OF4 degradación (USD/día)")]
    fig, ax = plt.subplots(2, 2, figsize=(10.5, 8))
    for j, red in enumerate(REDES):
        ex = pd.read_csv(os.path.join(R2, "E2", red, "exact_front.csv"))[["OF1", "OF2", "OF3", "OF4"]].to_numpy()
        al, op = mejor[red]
        Fm = _feasible_F(red, al, op)
        Fs = _feasible_F(red, al, "sbx") if al != "mopso" else None
        for i, (p, q, xl, yl) in enumerate(pares):
            a = ax[i, j]
            if Fs is not None:
                a.scatter(Fs[:, p], Fs[:, q], s=4, color=C2, alpha=0.25, lw=0, label=f"{ALG[al]} + SBX (30 semillas)")
            a.scatter(Fm[:, p], Fm[:, q], s=4, color=C3, alpha=0.3, lw=0, label=f"{ALG[al]} + {op.upper()} (30 semillas)")
            a.scatter(ex[:, p], ex[:, q], s=9, color=C1, lw=0, label="frente exacto (T04)")
            a.set_xlabel(xl)
            a.set_ylabel(yl)
            if i == 0:
                a.set_title(REDES[red])
    for a in ax[0]:
        a.legend(fontsize=8, markerscale=3, loc="upper right")
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "f4_frente_exacto_vs_moea.png"))
    plt.close(fig)


def fig_t09():
    base = pd.read_csv(os.path.join(R2, "E8", "caso_base.csv")).set_index("var")
    fig, ax = plt.subplots(figsize=(7.5, 5.2))
    for d, c, lab in (("A_cmb0", C1, "frente exacto, C_MB = 0"), ("A", C2, "frente exacto, C_MB = 0.2913 USD/kWh")):
        f = pd.read_csv(os.path.join(R2, "E8", d, "exact_front_bi.csv"))
        f = f[f.estado_nlp == "ok"].sort_values("OF2")
        ax.plot(f.OF1, f.OF2, color=c, marker="o", ms=3, label=lab)
    # puntos que reporta Cortés-Caicedo 2025, Tabla 3 (A, B, C del frente), copiados literal (formulaciones_extraccion.md)
    cc = {"NSGA-II (CC2025)": [(6851.2594, 1258.7924), (6803.5274, 1295.2462), (6773.1551, 1378.2148)],
          "MOPSO (CC2024)": [(6831.3586, 1282.1532), (6808.4824, 1305.5722), (6801.5734, 1330.3520)],
          "MOALO (CC2024)": [(6831.3875, 1287.6348), (6820.1180, 1298.1673), (6811.6183, 1324.5104)]}
    for (k, pts), c, mk in zip(cc.items(), (C7, C3, C4), ("s", "^", "D")):
        x, y = zip(*pts)
        ax.scatter(x, y, color=c, marker=mk, s=40, edgecolor="white", lw=1, label=k, zorder=3)
    ax.scatter(6865.0130, 1357.8724, color=INK, marker="x", s=60, label="caso base sin baterías (CC)", zorder=4)
    ax.scatter(base.loc["A", "OF1"], base.loc["A", "OF2"], facecolor="none", edgecolor=INK2, s=90,
               label="caso base replicado (variante A)", zorder=4)
    ax.set_xlabel("costo (USD/día)")
    ax.set_ylabel("pérdidas (kWh/día)")
    ax.set_title("Medellín, formulación de Cortés-Caicedo (variante A)")
    ax.legend(fontsize=8)
    fig.savefig(os.path.join(OUT, "f5_cortes_caicedo.png"))
    plt.close(fig)


def fig_t07():
    cmap = LinearSegmentedColormap.from_list("div", ["#1b64be", "#efefef", "#e76624"])
    objs = ["OF1 costo", "OF2 pérdidas", "OF3 CO₂", "OF4 degrad."]
    fig, ax = plt.subplots(1, 2, figsize=(11, 4.6), gridspec_kw={"wspace": 0.08})
    for k, (a, red) in enumerate(zip(ax, REDES)):
        c = pd.read_csv(os.path.join(R2, "E5", f"corr_{red}.csv"))
        c = c[c.conjunto == "pool"]
        M = np.eye(4)
        for _, r in c.iterrows():
            i, j = int(r.obj_i[2]) - 1, int(r.obj_j[2]) - 1
            M[i, j] = M[j, i] = r.kendall_tau
        im = a.imshow(M, cmap=cmap, vmin=-1, vmax=1)
        for i in range(4):
            for j in range(4):
                a.text(j, i, f"{M[i, j]:.2f}", ha="center", va="center", fontsize=9,
                       color="white" if abs(M[i, j]) > 0.6 else INK)
        a.set_xticks(range(4))
        a.set_xticklabels(objs, rotation=30)
        a.set_yticks(range(4))
        a.set_yticklabels(objs if k == 0 else [])
        a.grid(False)
        a.set_title(REDES[red])
    fig.colorbar(im, ax=ax, shrink=0.8, label="τ (−1 conflicto, +1 mismo orden)")
    fig.savefig(os.path.join(OUT, "f6_correlaciones_kendall.png"))
    plt.close(fig)


if __name__ == "__main__":
    U = _units()
    fig_perfiles()
    fig_hv_configs(U)
    fig_interaccion(U)
    fig_frente(U)
    fig_t09()
    fig_t07()
    print("\n".join(sorted(glob.glob(os.path.join(OUT, "*.png")))))
