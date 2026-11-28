"""t12_figuras.py - T12: figuras finales del manuscrito, solo desde CSV de results_v2.

    C:\\Users\\josem\\AppData\\Local\\Programs\\Python\\Python312\\python.exe python\\t12_figuras.py
(el matplotlib del entorno ems-jes se cae al dibujar; ver figs_exploratorias.py)
Salida: JES_submission\\figures\\fig_<nombre>.pdf
"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R2 = os.path.join(ROOT, "results_v2")
OUT = os.path.join(ROOT, "JES_submission", "figures")
os.makedirs(OUT, exist_ok=True)

# paleta validada (dataviz, modo claro), orden fijo; tinta de texto aparte
PAL = ["#257de0", "#f47230", "#00b894", "#f2a600", "#6a4ce2"]
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
plt.rcParams.update({
    "font.size": 8, "font.family": "serif", "axes.edgecolor": AXIS, "axes.labelcolor": INK, "xtick.color": INK2,
    "ytick.color": INK2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.5, "axes.spines.top": False,
    "axes.spines.right": False, "axes.titlesize": 9, "axes.titlecolor": INK, "legend.frameon": False,
    "lines.linewidth": 1.5, "savefig.bbox": "tight", "pdf.fonttype": 42})
NETS = {"medellin": "(a) Grid-connected, 33-node", "capurgana": "(b) Isolated, 27-node"}
NAME = {"agemoea2": "AGE-MOEA-II", "nsga2": "NSGA-II", "moead": "MOEA/D", "mopso": "MOPSO"}
W2 = (7.0, 2.6)          # dos paneles a doble columna (Elsevier: 190 mm)


def cfg_label(a, o):
    return NAME[a] if o == "na" else f"{NAME[a]} + {o.upper()}"


def fig_convergencia():
    order = [("agemoea2", "de"), ("nsga2", "de"), ("moead", "de"), ("mopso", "na"), ("nsga2", "sbx")]
    fig, axs = plt.subplots(1, 2, figsize=W2, sharey=True)
    for ax, red in zip(axs, NETS):
        c = pd.read_csv(os.path.join(R2, "E10", f"conv_{red}.csv"))
        for col, (a, o) in zip(PAL, order):
            g = c[(c.algo == a) & (c.op == o)].groupby("n_eval").hv_rel
            x = g.median().index / 1000
            ax.fill_between(x, g.min(), g.max(), color=col, alpha=0.15, lw=0)
            ax.plot(x, g.median(), color=col, label=cfg_label(a, o))
        ax.axhline(1.0, color=INK2, ls="--", lw=0.8)
        ax.axvline(60, color=INK2, ls=":", lw=0.8)
        ax.text(62, 0.32, "60k (standard budget)", color=INK2, fontsize=7)
        ax.text(3, 1.008, "exact grid", color=INK2, fontsize=7, ha="left", va="bottom")
        ax.set_title(NETS[red], loc="left")
        ax.set_xlabel("Evaluations (thousands)")
        ax.set_xlim(0, 300)
    axs[0].set_ylabel(r"HV$_\mathrm{rel}$ (median, min--max of 5 seeds)")
    axs[0].set_ylim(0.3, 1.06)
    h, l = axs[0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=5, fontsize=7, bbox_to_anchor=(0.5, -0.13))
    fig.savefig(os.path.join(OUT, "fig_convergence.pdf"))
    plt.close(fig)


def fig_soc():
    lab = {"v2": "Full model (reference)", "sin_terminal": "No terminal SoC", "lineal": "Linear ageing",
           "v1": "Earlier model"}
    fig, axs = plt.subplots(1, 2, figsize=W2, sharey=True)
    for ax, red in zip(axs, NETS):
        s = pd.read_csv(os.path.join(R2, "E1b", f"soc_topsis_{red}.csv"))
        for col, v in zip(PAL, lab):
            g = s[s.variante == v].groupby("h").soc
            ax.fill_between(g.mean().index, g.min(), g.max(), color=col, alpha=0.15, lw=0)
            ax.plot(g.mean().index, g.mean(), color=col, label=lab[v])
        ax.axhline(0.2, color=INK2, ls="--", lw=0.8)
        ax.text(0.3, 0.205, "minimum SoC = 0.2", color=INK2, fontsize=7, va="bottom")
        ax.set_title(NETS[red], loc="left")
        ax.set_xlabel("Hour")
        ax.set_xlim(0, 24)
        ax.set_xticks(range(0, 25, 4))
    axs[0].set_ylabel("Aggregate SoC of the TOPSIS schedule")
    axs[0].set_ylim(0, 1)
    axs[0].legend(loc="upper left", fontsize=7)
    fig.savefig(os.path.join(OUT, "fig_soc.pdf"))
    plt.close(fig)


def fig_anual():
    fig, axs = plt.subplots(1, 2, figsize=W2, sharey=True)
    for ax, red in zip(axs, NETS):
        d = pd.read_csv(os.path.join(R2, "E6", f"dias_{red}.csv")).sort_values("k")
        x = d.k.to_numpy() + 1
        for tr, mk, lab in ((True, "o", "Training day"), (False, "s", "Unseen day")):
            q = d[d.entrenamiento == tr]
            ax.errorbar(q.k + 1, q.hv_rel_media, yerr=q.hv_rel_sd, fmt=mk, color=PAL[0], ms=5, capsize=2, lw=1,
                        mfc=PAL[0] if tr else "white", label=f"{lab}: mean $\\pm$ s.d. of 10 runs")
        ax.plot(x, d.hv_rel_union, ls="none", marker="D", ms=4, color=PAL[1], label="Union of the 10 runs")
        for xi, w in zip(x, d.peso):
            ax.text(xi, 0.815, f"{100 * w:.0f}%", ha="center", fontsize=6.5, color=INK2)
        ax.set_title(NETS[red], loc="left")
        ax.set_xlabel("Typical day (weight below)")
        ax.set_xticks(x)
    axs[0].set_ylabel(r"HV$_\mathrm{rel}$, AGE-MOEA-II + DE")
    axs[0].set_ylim(0.8, 1.01)
    h, l = axs[0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=3, fontsize=7, bbox_to_anchor=(0.5, -0.13))
    fig.savefig(os.path.join(OUT, "fig_annual.pdf"))
    plt.close(fig)


def layout_radial(branches, slack):
    """Posiciones (x, y) de un alimentador radial: la rama más larga sigue en la fila del padre y cada lateral baja o
    sube a la fila libre más cercana (empieza bajo su nodo padre). ponytail: empaquetado voraz por intervalos, sin
    minimizar cruces; basta para árboles de ~30 nodos como estos."""
    ch = {}
    for i, j, *_ in branches:
        ch.setdefault(i, []).append(j)

    def depth(n):
        return 1 + max((depth(c) for c in ch.get(n, [])), default=0)

    pos, occ = {slack: (0, 0)}, {0: [(0, 0)]}

    def free(r, a, b):
        return all(b < lo or a > hi for lo, hi in occ.get(r, []))

    def place(n, side):
        x, y = pos[n]
        kids = sorted(ch.get(n, []), key=depth, reverse=True)
        for k, c in enumerate(kids):
            if k == 0:                                   # la rama principal sigue en la misma fila
                pos[c] = (x + 1, y)
                occ[y][-1] = (occ[y][-1][0], x + 1)
            else:                                        # lateral: fila libre más cercana hacia su lado
                s = side or (1 if k % 2 else -1)
                L, r = depth(c), y
                while True:
                    r += s
                    if free(r, x, x + L - 1) and all(free(q, x, x) for q in range(y + s, r, s)):
                        break
                pos[c] = (x, r)
                occ.setdefault(r, []).append((x, x))
            place(c, side or (1 if k % 2 else -1) if k else side)
    place(slack, 0)
    return pos


def fig_sistemas():
    import importlib
    import sys
    sys.path.insert(0, os.path.join(ROOT, "python"))
    PV, BAT, SLK = PAL[1], PAL[2], PAL[4]
    fig = plt.figure(figsize=(7.0, 4.6))
    gs = fig.add_gridspec(2, 2, height_ratios=[1, 1], hspace=0.3, wspace=0.12)
    for col, red in enumerate(NETS):
        m = importlib.import_module(f"networks_v2.{red}")
        N = m.NETWORK
        pos = layout_radial(N["branches"], N["slack_node"])
        ax = fig.add_subplot(gs[0, col])
        ax.grid(False)
        ax.set_axis_off()
        for i, j, *_ in N["branches"]:
            (x0, y0), (x1, y1) = pos[i], pos[j]
            ax.plot([x0, x0, x1] if y0 != y1 else [x0, x1], [y0, y1, y1] if y0 != y1 else [y0, y1],
                    color=AXIS, lw=1.0, zorder=1)
        pv = {n for n, _ in N["pv_generators"]}
        bat = {b[0]: b for b in N["batteries"]}
        for n, (x, y) in pos.items():
            ax.plot(x, y, "o", ms=3.5, color=INK2, mec="white", mew=0.5, zorder=2)
            ax.text(x, y + 0.28, str(n), ha="center", va="bottom", fontsize=5.5, color=INK2)
        x, y = pos[N["slack_node"]]
        ax.plot(x, y, "s", ms=7, color=SLK, zorder=3)
        ax.text(x - 0.5, y, "grid" if N["type"] == "grid_connected" else "diesel", ha="right", va="center",
                fontsize=6.5, color=INK)
        for n in pv:                                    # marcadores sobre el nodo; si hay PV y batería, lado a lado
            x, y = pos[n]
            ax.plot(x - (0.22 if n in bat else 0), y, "^", ms=6.5, color=PV, mec="white", mew=0.5, zorder=3)
        for n in bat:
            x, y = pos[n]
            ax.plot(x + (0.22 if n in pv else 0), y, "D", ms=5.5, color=BAT, mec="white", mew=0.5, zorder=3)
        ys = [p[1] for p in pos.values()]
        ax.set_ylim(min(ys) - 0.5, max(ys) + 0.7)
        ax.set_xlim(-1.6, max(p[0] for p in pos.values()) + 0.6)
        ax.set_title(NETS[red], loc="left")

        ax2 = fig.add_subplot(gs[1, col], sharey=None if col == 0 else fig.axes[1])
        h = np.arange(1, 25)
        ax2.step(h, m.PV_PROFILE_PU, where="mid", color=PV, label="PV (p.u. of installed)")
        ax2.step(h, m.DEMAND_PROFILE_PU, where="mid", color=PAL[0], label="Demand (p.u. of peak)")
        if any(c != 1.0 for c in m.COST_PROFILE_PU):
            ax2.step(h, m.COST_PROFILE_PU, where="mid", color=PAL[3], label="Energy price (p.u. of maximum)")
        ax2.set_xlim(0.5, 24.5)
        ax2.set_xticks([1, 6, 12, 18, 24])
        ax2.set_ylim(0, 1.05)
        ax2.set_xlabel("Hour")
        if col == 0:
            ax2.set_ylabel("Per unit")
        else:
            ax2.tick_params(labelleft=False)
    from matplotlib.lines import Line2D
    hs = [Line2D([], [], ls="none", marker="s", color=SLK, ms=6, label="Slack node"),
          Line2D([], [], ls="none", marker="^", color=PV, ms=6, label="PV unit"),
          Line2D([], [], ls="none", marker="D", color=BAT, ms=5, label="Battery")]
    h2, l2 = fig.axes[1].get_legend_handles_labels()      # Medellín: PV, demanda y precio
    fig.legend(hs + h2, [x.get_label() for x in hs] + l2, loc="lower center", ncol=3, fontsize=7,
               bbox_to_anchor=(0.5, -0.06))
    fig.savefig(os.path.join(OUT, "fig_systems.pdf"))
    fig.savefig(os.path.join(OUT, "fig_systems.png"), dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    fig_sistemas()
    fig_convergencia()
    fig_soc()
    fig_anual()
