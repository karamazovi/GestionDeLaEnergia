# -*- coding: utf-8 -*-
"""Genera fig_networks.png: configuración (topología radial) de las redes
Medellín 33 nodos (conectada) y Capurganá 27 nodos (autónoma), marcando
slack (red/diésel), nodos PV y nodos BESS."""
import os, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "ems_phd"))
from networks import medellin as M, capurgana as C

def tree_layout(branches, root=1):
    """Layout de árbol (dendrograma) x=profundidad, y=reparto de hojas."""
    adj = {}
    for i, j, *_ in branches:
        adj.setdefault(i, []).append(j)
        adj.setdefault(j, []).append(i)
    # BFS para padres/orden
    depth = {root: 0}; parent = {root: None}; order = [root]
    seen = {root}; queue = [root]
    while queue:
        u = queue.pop(0)
        for v in sorted(adj.get(u, [])):
            if v not in seen:
                seen.add(v); parent[v] = u; depth[v] = depth[u] + 1
                order.append(v); queue.append(v)
    children = {n: [] for n in order}
    for n in order:
        if parent[n] is not None:
            children[parent[n]].append(n)
    # asignar y por post-orden (hojas consecutivas)
    y = {}; counter = [0]
    def assign(n):
        ch = children[n]
        if not ch:
            y[n] = counter[0]; counter[0] += 1
        else:
            for c in ch: assign(c)
            y[n] = sum(y[c] for c in ch) / len(ch)
    assign(root)
    pos = {n: (depth[n], y[n]) for n in order}
    return pos

def draw(ax, N, title):
    br = N["branches"]
    pos = tree_layout(br, N.get("slack_node", 1))
    pv = {n for n, *_ in N.get("pv_generators", [])}
    bess = {n for n, *_ in N.get("batteries", [])}
    slack = N.get("slack_node", 1)
    # aristas
    for i, j, *_ in br:
        x = [pos[i][0], pos[j][0]]; y = [pos[i][1], pos[j][1]]
        ax.plot(x, y, "-", color="#888888", lw=1.0, zorder=1)
    # nodos normales
    for n, (x, y) in pos.items():
        if n in (pv | bess) or n == slack:
            continue
        ax.scatter(x, y, s=70, c="#dfe7ef", edgecolors="#33485e", lw=0.8, zorder=2)
        ax.text(x, y, str(n), fontsize=5.0, ha="center", va="center", zorder=4)
    # PV
    for n in pv:
        x, y = pos[n]
        ax.scatter(x, y, s=150, marker="^", c="#f2c037", edgecolors="black", lw=0.8, zorder=3)
        ax.text(x, y, str(n), fontsize=5.0, ha="center", va="center", zorder=4)
    # BESS
    for n in bess:
        x, y = pos[n]
        ax.scatter(x, y, s=150, marker="s", c="#5aa469", edgecolors="black", lw=0.8, zorder=3)
        ax.text(x, y, str(n), fontsize=5.0, ha="center", va="center", color="white", zorder=4)
    # slack
    x, y = pos[slack]
    ax.scatter(x, y, s=320, marker="*", c="#c0392b", edgecolors="black", lw=1.0, zorder=5)
    ax.text(x, y - 0.9, str(slack), fontsize=6, ha="center", va="top", zorder=5)
    ax.set_title(title, fontsize=11, fontweight="bold")
    ax.axis("off")

fig, axes = plt.subplots(1, 2, figsize=(13, 6.2))
draw(axes[0], M.NETWORK,
     "(a) Medellín 33-node DC microgrid\n(grid-connected, $V_{base}=12.66$ kV)")
draw(axes[1], C.NETWORK,
     "(b) Capurganá 27-node DC microgrid\n(autonomous diesel, $V_{base}=23$ kV)")

legend = [
    Line2D([0],[0], marker="*", color="w", markerfacecolor="#c0392b", markeredgecolor="black",
           markersize=16, label="Slack (grid / diesel)"),
    Line2D([0],[0], marker="^", color="w", markerfacecolor="#f2c037", markeredgecolor="black",
           markersize=12, label="PV generator"),
    Line2D([0],[0], marker="s", color="w", markerfacecolor="#5aa469", markeredgecolor="black",
           markersize=11, label="BESS unit"),
    Line2D([0],[0], marker="o", color="w", markerfacecolor="#dfe7ef", markeredgecolor="#33485e",
           markersize=11, label="Load node"),
]
fig.legend(handles=legend, loc="lower center", ncol=4, fontsize=10, frameon=True,
           bbox_to_anchor=(0.5, -0.02))
plt.tight_layout(rect=[0, 0.05, 1, 1])
out = os.path.join(os.path.dirname(__file__), "..", "Template_2023", "fig_networks.png")
plt.savefig(out, dpi=200, bbox_inches="tight")
print("guardado:", os.path.abspath(out))
# resumen para la tabla
for nm, N in [("Medellin", M.NETWORK), ("Capurgana", C.NETWORK)]:
    print(nm, "PV:", N["pv_generators"], "BESS:", N["batteries"],
          "Vkv:", N["V_slack_kv"], "co2:", N["co2_factor_kg_kwh"],
          "Cen:", N["C_energy_usd_kwh"])
