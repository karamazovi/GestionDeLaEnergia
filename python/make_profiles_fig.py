# -*- coding: utf-8 -*-
"""
Genera fig_profiles.png con calidad de publicación (Q1 / IEEE / Elsevier):
Perfiles diarios de generación PV, demanda y costo de energía/combustible
para Medellín y Capurganá (datos: Montano et al. 2024).
"""
import os, sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "ems_phd"))
from networks.medellin  import PV_PROFILE_PU as MPV, DEMAND_PROFILE_PU as MDEM, COST_PROFILE_PU as MCOST
from networks.capurgana import PV_PROFILE_PU as CPV, DEMAND_PROFILE_PU as CDEM, COST_PROFILE_PU as CCOST

# Configuración de estilos globales para gráficos de alta calidad
plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica", "Calibri"],
    "mathtext.fontset": "dejavusans",
    "axes.edgecolor": "#222222",
    "axes.linewidth": 0.9,
    "grid.color": "#E0E0E0",
    "grid.linestyle": "--",
    "grid.linewidth": 0.6,
})

h = np.arange(1, 25)
fig, axes = plt.subplots(1, 3, figsize=(14.5, 4.2), dpi=300)

COLOR_MED = "#0055B8"  # Azul eléctrico profesional
COLOR_CAP = "#D92B2B"  # Rojo carmesí vibrante

# ─── (a) Generación PV ────────────────────────────────────────────────────────
ax = axes[0]
ax.plot(h, MPV, "-o", color=COLOR_MED, lw=2.0, ms=5.0, mfc=COLOR_MED, mec="white", mew=1.2, label="Medellín (Grid-connected)")
ax.plot(h, CPV, "-s", color=COLOR_CAP, lw=2.0, ms=5.0, mfc=COLOR_CAP, mec="white", mew=1.2, label="Capurganá (Autonomous)")
ax.fill_between(h, MPV, color=COLOR_MED, alpha=0.08)
ax.fill_between(h, CPV, color=COLOR_CAP, alpha=0.08)
ax.set_title("(a) Photovoltaic Generation", fontweight="bold", fontsize=11, pad=10, color="#111111")
ax.set_ylabel("PV Generation [p.u.]", fontsize=10.5, fontweight="500")
ax.set_ylim(-0.02, 1.05)

# ─── (b) Demanda de Potencia ──────────────────────────────────────────────────
ax = axes[1]
ax.plot(h, MDEM, "-o", color=COLOR_MED, lw=2.0, ms=5.0, mfc=COLOR_MED, mec="white", mew=1.2, label="Medellín")
ax.plot(h, CDEM, "-s", color=COLOR_CAP, lw=2.0, ms=5.0, mfc=COLOR_CAP, mec="white", mew=1.2, label="Capurganá")
ax.fill_between(h, MDEM, color=COLOR_MED, alpha=0.08)
ax.fill_between(h, CDEM, color=COLOR_CAP, alpha=0.08)
ax.set_title("(b) Power Demand", fontweight="bold", fontsize=11, pad=10, color="#111111")
ax.set_ylabel("Active Power Demand [p.u.]", fontsize=10.5, fontweight="500")
ax.set_ylim(0.25, 1.05)

# ─── (c) Costo de Energía / Combustible ─────────────────────────────────────
ax = axes[2]
ax.plot(h, MCOST, "-o", color=COLOR_MED, lw=2.0, ms=5.0, mfc=COLOR_MED, mec="white", mew=1.2, label="Medellín (Time-of-Use)")
if list(CCOST) != list(MCOST):
    ax.plot(h, CCOST, "-s", color=COLOR_CAP, lw=2.0, ms=5.0, mfc=COLOR_CAP, mec="white", mew=1.2, label="Capurganá (Flat Diesel)")
    ax.fill_between(h, CCOST, color=COLOR_CAP, alpha=0.08)
ax.fill_between(h, MCOST, color=COLOR_MED, alpha=0.08)
ax.set_title("(c) Energy / Fuel Tariff", fontweight="bold", fontsize=11, pad=10, color="#111111")
ax.set_ylabel("Tariff / Cost Profile [p.u.]", fontsize=10.5, fontweight="500")
ax.set_ylim(0.25, 1.15)

# Format common properties across all subplots
for i, ax in enumerate(axes):
    ax.set_xlabel("Time Horizon [h]", fontsize=10.5, fontweight="500")
    ax.set_xlim(0.7, 24.3)
    ax.set_xticks([1, 4, 8, 12, 16, 20, 24])
    ax.grid(True, alpha=0.3)
    ax.set_facecolor("#FFFFFF")
    
    # Clean spines (remove top and right)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#333333")
    ax.spines["bottom"].set_color("#333333")
    ax.tick_params(colors="#222222", labelsize=9.5)
    
    # Custom elegant legend
    ax.legend(frameon=True, facecolor="#FFFFFF", edgecolor="#E0E0E0", framealpha=0.95, fontsize=9.0, loc="upper right" if i != 1 else "lower right")

plt.tight_layout(pad=1.5)

# Save high-res figure directly to Template_2023 and results/figures
out_tpl = os.path.join(os.path.dirname(__file__), "..", "Template_2023", "fig_profiles.png")
out_fig = os.path.join(os.path.dirname(__file__), "..", "results", "figures", "fig_profiles.png")

for path in [out_tpl, out_fig]:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    plt.savefig(path, dpi=300, bbox_inches="tight", facecolor="white")

print(f"[DONE] High-quality fig_profiles.png saved to:\n  -> {os.path.abspath(out_tpl)}")
