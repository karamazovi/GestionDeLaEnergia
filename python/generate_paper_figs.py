# -*- coding: utf-8 -*-
"""
Genera individualmente red33_medellin.png y red27_capurgana.png en Template_2023/
partiendo de las definiciones exactas de red en Python.
"""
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

def draw_single(N, filename):
    fig, ax = plt.subplots(figsize=(8, 5))
    br = N["branches"]
    pos = tree_layout(br, N.get("slack_node", 1))
    pv = {n for n, *_ in N.get("pv_generators", [])}
    bess = {n for n, *_ in N.get("batteries", [])}
    slack = N.get("slack_node", 1)

    for i, j, *_ in br:
        x = [pos[i][0], pos[j][0]]; y = [pos[i][1], pos[j][1]]
        ax.plot(x, y, "-", color="#888888", lw=1.2, zorder=1)

    for n, (x, y) in pos.items():
        if n in (pv | bess) or n == slack:
            continue
        ax.scatter(x, y, s=110, c="#dfe7ef", edgecolors="#33485e", lw=1.0, zorder=2)
        ax.text(x, y, str(n), fontsize=7.0, ha="center", va="center", zorder=4)

    for n in pv:
        x, y = pos[n]
        ax.scatter(x, y, s=220, marker="^", c="#f2c037", edgecolors="black", lw=1.0, zorder=3)
        ax.text(x, y, str(n), fontsize=7.0, ha="center", va="center", zorder=4, fontweight="bold")

    for n in bess:
        x, y = pos[n]
        ax.scatter(x, y, s=220, marker="s", c="#5aa469", edgecolors="black", lw=1.0, zorder=3)
        ax.text(x, y, str(n), fontsize=7.0, ha="center", va="center", color="white", zorder=4, fontweight="bold")

    x, y = pos[slack]
    ax.scatter(x, y, s=450, marker="*", c="#c0392b", edgecolors="black", lw=1.2, zorder=5)
    ax.text(x, y - 0.9, str(slack), fontsize=8, ha="center", va="top", zorder=5, fontweight="bold")

    legend = [
        Line2D([0],[0], marker="*", color="w", markerfacecolor="#c0392b", markeredgecolor="black", markersize=16, label="Slack (Grid / Diesel)"),
        Line2D([0],[0], marker="^", color="w", markerfacecolor="#f2c037", markeredgecolor="black", markersize=12, label="PV Generator"),
        Line2D([0],[0], marker="s", color="w", markerfacecolor="#5aa469", markeredgecolor="black", markersize=11, label="BESS Unit"),
        Line2D([0],[0], marker="o", color="w", markerfacecolor="#dfe7ef", markeredgecolor="#33485e", markersize=11, label="Load Node"),
    ]
    ax.legend(handles=legend, loc="lower center", ncol=4, fontsize=9, frameon=True, bbox_to_anchor=(0.5, -0.15))
    ax.axis("off")
    plt.tight_layout()
    
    out = os.path.join(os.path.dirname(__file__), "..", "Template_2023", filename)
    plt.savefig(out, dpi=300, bbox_inches="tight")
    plt.close()
    print("Guardado exitosamente:", os.path.abspath(out))

if __name__ == "__main__":
    draw_single(M.NETWORK, "red33_medellin.png")
    draw_single(C.NETWORK, "red27_capurgana.png")
