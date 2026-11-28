"""t15_resumen_grafico_v2.py - T15: resumen gráfico de JES, solo desde CSV de results_v2.

    C:\\Users\\josem\\AppData\\Local\\Programs\\Python\\Python312\\python.exe python\\t15_resumen_grafico_v2.py
Salida: JES_submission\\figures\\graphical_abstract.pdf y .png (Elsevier pide >= 1328x531 px, 13x5 cm legible)
"""
import os

import matplotlib
import matplotlib.ticker
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R2 = os.path.join(ROOT, "results_v2")
OUT = os.path.join(ROOT, "JES_submission", "figures")

PAL = ["#257de0", "#f47230", "#00b894"]           # la misma paleta validada de t12_figuras
INK, INK2, GRID, AXIS, GREY = "#191919", "#666666", "#e7e7e7", "#c2c2c2", "#9a9a9a"
plt.rcParams.update({
    "font.size": 11, "font.family": "serif", "axes.edgecolor": AXIS, "axes.labelcolor": INK, "xtick.color": INK2,
    "ytick.color": INK2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.spines.top": False,
    "axes.spines.right": False, "axes.titlesize": 12, "axes.titlecolor": INK, "legend.frameon": False,
    "pdf.fonttype": 42})
NAME = {"agemoea2": "AGE-MOEA-II", "nsga2": "NSGA-II", "nsga3": "NSGA-III", "moead": "MOEA/D",
        "smsemoa": "SMS-EMOA", "rvea": "RVEA"}
NETS = {"medellin": "grid-tied", "capurgana": "isolated"}


def frente_mediano(red, algo, op):
    """Frente F de la semilla cuyo HV_rel es la mediana (la más cercana) de las 30."""
    u = pd.read_csv(os.path.join(R2, "E3", f"units_{red}.csv"))
    u = u[(u.algo == algo) & (u.op == op)]
    s = int(u.loc[(u.hv_rel - u.hv_rel.median()).abs().idxmin(), "seed"])
    return pd.read_csv(os.path.join(R2, "E3", red, f"{algo}_{op}_s{s}_F.csv"))


def main():
    fig, axs = plt.subplots(1, 3, figsize=(13.0, 4.6), gridspec_kw=dict(width_ratios=[1.15, 1.0, 0.85], wspace=0.42))

    # (1) cobertura: frente exacto frente al mejor MOEA, proyección costo-envejecimiento, red conectada.
    # ponytail: es una proyección 2D de un frente 4D, así que los puntos se entrelazan; lo que se lee es la cobertura
    ax = axs[0]
    ex = pd.read_csv(os.path.join(R2, "E2", "medellin", "exact_front.csv"))
    ax.scatter(ex.OF1, ex.OF4, s=9, color=GREY, lw=0, label="exact front (certified)")
    for op, c, lab in (("sbx", PAL[1], "AGE-MOEA-II + SBX"), ("de", PAL[0], "AGE-MOEA-II + DE")):
        f = frente_mediano("medellin", "agemoea2", op)
        ax.scatter(f.OF1, f.OF4, s=14, color=c, lw=0, label=lab)
    ax.set_xlabel("Daily cost (USD)")
    ax.set_ylabel("Daily ageing cost (USD)")
    ax.set_title("Coverage of the exact front")
    ax.legend(loc="upper right", fontsize=9.5, handletextpad=0.2, markerscale=1.6)

    # (2) SBX -> DE en HV relativo, por algoritmo y red
    ax = axs[1]
    rows = []
    for red in NETS:
        s = pd.read_csv(os.path.join(R2, "E3", f"summary_{red}.csv")).pivot(index="algo", columns="op",
                                                                           values="hv_rel_media")
        rows.append(s[["sbx", "de"]].rename(columns=lambda c: f"{c}_{red}"))
    t = pd.concat(rows, axis=1).loc[list(NAME)]
    for i, algo in enumerate(t.index):
        for dy, red, mk in ((-0.17, "medellin", "o"), (0.17, "capurgana", "s")):
            y = i + dy
            a, b = t.loc[algo, f"sbx_{red}"], t.loc[algo, f"de_{red}"]
            ax.plot([a, b], [y, y], color=AXIS, lw=1.4, zorder=1)
            ax.scatter([a], [y], marker=mk, s=34, color=PAL[1], zorder=2)
            ax.scatter([b], [y], marker=mk, s=34, color=PAL[0], zorder=2)
    ax.set_yticks(range(len(t)))
    ax.set_yticklabels([NAME[a] for a in t.index])
    ax.set_ylim(len(t) + 0.55, -0.6)       # fila vacía abajo para la leyenda
    ax.set_xlim(0, 1.0)
    ax.set_xlabel("Hypervolume / exact hypervolume")
    ax.set_title("Operator: SBX → DE")
    ax.grid(axis="y", visible=False)
    ax.scatter([], [], marker="o", color=INK2, s=30, label="grid-tied")
    ax.scatter([], [], marker="s", color=INK2, s=30, label="isolated")
    ax.scatter([], [], marker="o", color=PAL[1], s=30, label="SBX")
    ax.scatter([], [], marker="o", color=PAL[0], s=30, label="DE")
    ax.legend(loc="lower right", fontsize=9.5, handletextpad=0.1, ncol=2, columnspacing=0.6)

    # (3) error de costo sin SoC terminal frente a la suboptimalidad mediana de los MOEA (escala log)
    ax = axs[2]
    br = pd.read_csv(os.path.join(R2, "E3", "brecha_escala.csv")).set_index("red")
    x = range(2)
    for j, (red, lab) in enumerate(NETS.items()):
        e = pd.read_csv(os.path.join(R2, "E1b", f"resumen_{red}.csv"))
        err = e[e.variante == "sin_terminal"].OF1_error_declarado_pct.abs().max()
        sub = br.loc[red, "mediana_mejora_pct"]
        w, off = 0.36, (-0.19 if j == 0 else 0.19)
        for k, v in enumerate((err, sub)):
            ax.bar(k + off, v, width=w, color=PAL[0] if j == 0 else PAL[2], label=lab if k == 0 else None)
            ax.text(k + off, v * 1.25, (f"{v:.2g}%" if v >= 0.01 else f"{v:.1g}%"), ha="center", va="bottom", fontsize=9.5, color=INK)
    ax.set_yscale("log")
    ax.set_xlim(-0.55, 1.55)
    ax.set_ylim(0.001, 100)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}%"))
    ax.set_xticks(list(x))
    ax.set_xticklabels(["no terminal\nSoC: hidden\ncost", "MOEA cost\ngap\n(median)"])
    ax.set_ylabel("Share of daily cost")
    ax.set_title("Model error vs solver error")
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper right", fontsize=9.5)

    for ext, kw in (("pdf", {}), ("png", {"dpi": 300})):
        fig.savefig(os.path.join(OUT, f"graphical_abstract.{ext}"), bbox_inches="tight", **kw)


if __name__ == "__main__":
    main()
