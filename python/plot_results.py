"""
plot_results.py — Visualizaciones de alta calidad (Q1 / IEEE / Elsevier) para el experimento H1.

Genera:
  1. Radar chart (araña) — comparación multi-indicador (HV, IGD+, Spacing, HV directo, Estabilidad)
  2. Box plots — distribución de HV por algoritmo con puntos individuales
  3. Proyecciones 2D de frentes de Pareto — en unidades físicas (OF1 vs OF2, OF1 vs OF3, etc.)
  4. Scatter Quality vs. Stability — HV medio vs. CV% con umbral de certificación (15%)

Uso:
    python plot_results.py --network medellin --runs 30
    python plot_results.py --network capurgana --runs 30
"""

import os, sys, argparse
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches

_HERE    = os.path.dirname(__file__)
_H1_ROOT = os.path.join(_HERE, "..")
_EMS_PHD = os.path.join(_H1_ROOT, "..", "ems_phd")
for p in [_HERE, _EMS_PHD]:
    if p not in sys.path:
        sys.path.insert(0, p)

from pymoo.indicators.hv import HV
from metrics import _non_dominated_filter

RESULTS_DIR = os.path.join(_H1_ROOT, "results")
FIG_DIR     = os.path.join(RESULTS_DIR, "figures")
os.makedirs(FIG_DIR, exist_ok=True)

# ─── Estilos globales y paleta de publicación ────────────────────────────────
plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
    "mathtext.fontset": "dejavusans",
    "axes.edgecolor": "#333333",
    "axes.linewidth": 0.8,
    "grid.color": "#E0E0E0",
    "grid.linestyle": "--",
    "grid.linewidth": 0.6,
})

ALGO_NAMES  = ["NSGA-II", "NSGA-III", "MOEA/D (DEX)", "RVEA", "MOPSO"]
ALGO_KEYS   = ["nsgaii",  "nsgaiii",  "moead",        "rvea", "mopso"]
COLORS      = ["#0055B8", "#FF7F0E", "#2CA02C",       "#D62728", "#9467BD"]
MARKERS     = ["o",       "s",        "^",             "D",       "v"]

REF_POINT   = np.array([1.5, 1.5, 1.5, 1.5])

OBJ_RAW_BY_NET = {
    "medellin": {
        "ideal": np.array([7_000.0, 750.0, 6_750.0, 150.0]),
        "scale": np.array([4_500.0, 400.0, 120.0,   450.0]),
    },
    "capurgana": {
        "ideal": np.array([14_000.0, 900.0, 11_000.0, 150.0]),
        "scale": np.array([12_000.0, 500.0, 3_000.0,  800.0]),
    },
}
OBJ_RAW = OBJ_RAW_BY_NET["medellin"]

NET_LABEL = {
    "medellin":  "Medellín 33-Node DC Microgrid",
    "capurgana": "Capurganá 27-Node Autonomous Microgrid",
}


def load_fronts(network="medellin", n_runs=30):
    raw_dir = os.path.join(RESULTS_DIR, "raw")
    fronts  = {k: [] for k in ALGO_KEYS}
    for key in ALGO_KEYS:
        for r in range(n_runs):
            fpath = os.path.join(raw_dir, f"{key}_{network}_run{r:02d}_pareto.csv")
            if os.path.exists(fpath):
                fronts[key].append(pd.read_csv(fpath).values)
    return fronts


def compute_metrics(fronts):
    from metrics import build_reference_front, normalize_front, compute_all
    all_f = [f for key in fronts for f in fronts[key]]
    if not all_f:
        return {}, np.zeros(4), np.ones(4)
    PF_ref = build_reference_front(all_f)
    _, ideal, nadir = normalize_front(PF_ref)
    PF_ref_norm, _, _ = normalize_front(PF_ref, ideal, nadir)

    results = {}
    for key, name in zip(ALGO_KEYS, ALGO_NAMES):
        hvs, igds, sps = [], [], []
        for F in fronts[key]:
            F_norm, _, _ = normalize_front(F, ideal, nadir)
            m = compute_all(F_norm, PF_ref_norm)
            hvs.append(m["hv"])
            igds.append(m["igd_plus"])
            sps.append(m["spacing"])
        results[name] = {
            "hv":     np.array(hvs),
            "igd":    np.array(igds),
            "sp":     np.array(sps),
        }
    return results, ideal, nadir


def hv_direct(fronts):
    out = {}
    for key, name in zip(ALGO_KEYS, ALGO_NAMES):
        hvs = []
        for F in fronts[key]:
            mask = np.all(F < REF_POINT, axis=1)
            hv   = float(HV(REF_POINT)(F[mask])) if mask.any() else 0.0
            hvs.append(hv)
        out[name] = np.array(hvs)
    return out


# ─── 1. Radar Chart ───────────────────────────────────────────────────────────

def plot_radar(metrics, hv_dir, save_path, net_label="Medellín 33-Node DC Microgrid"):
    categories = ["HV\n(norm.)", "IGD⁺\n(inv.)", "Spacing\n(inv.)", "HV\n(direct)", "Stability\n(100−CV%)"]
    N = len(categories)
    angles = [n / float(N) * 2 * np.pi for n in range(N)]
    angles += angles[:1]

    raw = {}
    for name in ALGO_NAMES:
        if name not in metrics or len(metrics[name]["hv"]) == 0:
            raw[name] = [0, 1, 1, 0, 100]
            continue
        m     = metrics[name]
        hv_n  = m["hv"].mean()
        igd_n = m["igd"].mean()
        sp_n  = m["sp"].mean()
        hv_d  = hv_dir[name].mean()
        cv    = hv_dir[name].std() / hv_d * 100 if hv_d > 0 else 100.0
        raw[name] = [hv_n, igd_n, sp_n, hv_d, cv]

    arr = np.array([raw[n] for n in ALGO_NAMES])
    normed = np.zeros_like(arr)
    for c in range(5):
        col = arr[:, c]
        mn, mx = col.min(), col.max()
        if mx == mn:
            normed[:, c] = 0.5
        elif c in (0, 3):  # mayor es mejor
            normed[:, c] = (col - mn) / (mx - mn + 1e-12)
        else:            # menor es mejor → invertir
            normed[:, c] = 1.0 - (col - mn) / (mx - mn + 1e-12)

    fig, ax = plt.subplots(figsize=(7.5, 7.5), subplot_kw=dict(polar=True), dpi=300)
    ax.set_facecolor("#FFFFFF")
    fig.patch.set_facecolor("white")

    for i, (name, color, marker) in enumerate(zip(ALGO_NAMES, COLORS, MARKERS)):
        values = list(normed[i]) + [normed[i, 0]]
        ax.plot(angles, values, "-o", linewidth=2.2, color=color, label=name, markersize=6, mec="white", mew=1.0)
        ax.fill(angles, values, alpha=0.10, color=color)

    ax.set_xticks(angles[:-1])
    ax.set_xticklabels(categories, size=10, fontweight="bold", color="#222222")
    ax.set_yticks([0.25, 0.5, 0.75, 1.0])
    ax.set_yticklabels(["0.25", "0.50", "0.75", "1.00"], size=8, color="#666666")
    ax.set_ylim(0, 1.05)
    ax.grid(True, linestyle="--", alpha=0.5, color="#CCCCCC")
    
    ax.set_title(f"Multi-Objective Performance Profile\n({net_label})", size=12.5, fontweight="bold", pad=25, color="#111111")
    ax.legend(loc="upper right", bbox_to_anchor=(1.30, 1.12), fontsize=9.5, frameon=True, facecolor="white", edgecolor="#E0E0E0", framealpha=0.95)

    winner_idx = normed.argmax(axis=0)
    for c, angle in enumerate(angles[:-1]):
        winner = ALGO_NAMES[winner_idx[c]]
        wcolor = COLORS[winner_idx[c]]
        ax.annotate(f"★ {winner}", xy=(angle, 1.08), xycoords="data", ha="center", va="center", fontsize=8, color=wcolor, fontweight="bold")

    plt.tight_layout()
    plt.savefig(save_path, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close()
    print(f"  [fig] radar → {save_path}")


# ─── 2. Box Plots HV ──────────────────────────────────────────────────────────

def plot_boxplot_hv(hv_dir, save_path, net_label="Medellín 33-Node DC Microgrid"):
    fig, ax = plt.subplots(figsize=(8.5, 4.8), dpi=300)
    ax.set_facecolor("#FFFFFF")
    fig.patch.set_facecolor("white")

    data  = [hv_dir[n] for n in ALGO_NAMES]
    bplot = ax.boxplot(data, patch_artist=True, notch=False,
                       medianprops=dict(color="#111111", linewidth=2.0),
                       whiskerprops=dict(color="#444444", linewidth=1.2),
                       capprops=dict(color="#444444", linewidth=1.2),
                       flierprops=dict(marker="o", markersize=3, alpha=0.4))

    for patch, color in zip(bplot["boxes"], COLORS):
        patch.set_facecolor(color)
        patch.set_alpha(0.45)
        patch.set_edgecolor(color)
        patch.set_linewidth(1.5)

    for i, (name, color) in enumerate(zip(ALGO_NAMES, COLORS)):
        y = hv_dir[name]
        x = np.random.normal(i + 1, 0.04, size=len(y))
        ax.scatter(x, y, color=color, alpha=0.75, s=22, zorder=3, edgecolors="white", linewidths=0.5)

    ax.set_xticks(range(1, len(ALGO_NAMES)+1))
    ax.set_xticklabels(ALGO_NAMES, fontsize=10.5, fontweight="500")
    ax.set_ylabel("Hypervolume (HV) [ref = [1.5]⁴]", fontsize=10.5, fontweight="500")
    ax.set_title(f"Hypervolume Distribution across 30 Independent Runs\n({net_label})", fontsize=12, fontweight="bold", pad=12)
    ax.grid(axis="y", linestyle="--", alpha=0.4)

    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    for i, name in enumerate(ALGO_NAMES):
        m, cv = hv_dir[name].mean(), (hv_dir[name].std()/hv_dir[name].mean()*100 if hv_dir[name].mean()>0 else 0)
        max_y = hv_dir[name].max() if len(hv_dir[name])>0 else 4.0
        ax.text(i+1, max_y + 0.08, f"Mean: {m:.2f}\nCV: {cv:.1f}%", ha="center", va="bottom", fontsize=8.0, color="#333333", fontweight="500")

    plt.tight_layout()
    plt.savefig(save_path, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close()
    print(f"  [fig] boxplot → {save_path}")


# ─── 3. Frentes de Pareto 2D ──────────────────────────────────────────────────

def to_raw(F_norm):
    return F_norm * OBJ_RAW["scale"] + OBJ_RAW["ideal"]


def plot_pareto(fronts, save_path, net_label="Medellín 33-Node DC Microgrid"):
    pairs = [(0,1,"OF1: Operating Cost (USD/day)","OF2: Power Losses (kWh)"),
             (0,2,"OF1: Operating Cost (USD/day)","OF3: CO₂ Emissions (kg)"),
             (0,3,"OF1: Operating Cost (USD/day)","OF4: Battery Degradation (USD)"),
             (1,2,"OF2: Power Losses (kWh)","OF3: CO₂ Emissions (kg)")]

    fig, axes = plt.subplots(2, 2, figsize=(12, 9.5), dpi=300)
    axes = axes.ravel()
    fig.patch.set_facecolor("white")

    for ax, (ix, iy, lx, ly) in zip(axes, pairs):
        ax.set_facecolor("#FFFFFF")
        for key, name, color, marker in zip(ALGO_KEYS, ALGO_NAMES, COLORS, MARKERS):
            if not fronts[key]:
                continue
            F = to_raw(fronts[key][0])
            ax.scatter(F[:, ix], F[:, iy], c=color, s=22, alpha=0.75, marker=marker, mec="white", mew=0.6, label=name, zorder=3)
        ax.set_xlabel(lx, fontsize=9.5, fontweight="500")
        ax.set_ylabel(ly, fontsize=9.5, fontweight="500")
        ax.grid(True, linestyle="--", alpha=0.35)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

    handles = [mpatches.Patch(color=c, label=n, alpha=0.8) for n, c in zip(ALGO_NAMES, COLORS)]
    fig.legend(handles=handles, loc="lower center", ncol=5, fontsize=10, frameon=True, facecolor="white", edgecolor="#E0E0E0", bbox_to_anchor=(0.5, 0.01))
    fig.suptitle(f"Pareto Front 2D Projections (Run 1 in Physical Units)\n({net_label})", fontsize=13, fontweight="bold", y=0.98)
    
    plt.tight_layout(rect=[0, 0.05, 1, 0.95])
    plt.savefig(save_path, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close()
    print(f"  [fig] pareto scatter → {save_path}")


# ─── 4. Quality vs Stability (HV vs CV%) ──────────────────────────────────────

def plot_hv_cv(hv_dir, save_path, net_label="Medellín 33-Node DC Microgrid"):
    fig, ax = plt.subplots(figsize=(7.5, 4.8), dpi=300)
    ax.set_facecolor("#FFFFFF")
    fig.patch.set_facecolor("white")

    for name, color, marker in zip(ALGO_NAMES, COLORS, MARKERS):
        arr = hv_dir[name]
        mu  = arr.mean()
        cv  = arr.std() / mu * 100 if mu > 0 else 0
        ax.scatter(cv, mu, c=color, s=140, marker=marker, zorder=5, edgecolors="white", linewidths=1.2, label=name)
        ax.annotate(f"  {name}", (cv, mu), fontsize=9.5, color="#111111", fontweight="bold", va="center")

    max_x = max(25, max([hv_dir[n].std()/hv_dir[n].mean()*100 for n in ALGO_NAMES if hv_dir[n].mean()>0] + [20])) + 3
    max_y = max([hv_dir[n].mean() for n in ALGO_NAMES]) * 1.12

    ax.axvline(15, color="#D92B2B", linestyle="--", linewidth=1.5, alpha=0.8, label="Deployment Threshold (CV% = 15%)")
    ax.fill_betweenx([0, max_y], 0, 15, alpha=0.06, color="#2CA02C")

    ax.text(7.5, max_y*0.05, "Robust / Deployment-Stable Region\n(CV% < 15%)", ha="center", va="bottom", fontsize=9, color="#2CA02C", fontweight="bold")

    ax.set_xlabel("Run-to-Run Instability (CV%) [Lower is better]", fontsize=10.5, fontweight="500")
    ax.set_ylabel("Mean Hypervolume (Front Quality) [Higher is better]", fontsize=10.5, fontweight="500")
    ax.set_title(f"Quality vs. Stability Trade-off Analysis\n({net_label})", fontsize=12, fontweight="bold", pad=12)
    ax.legend(fontsize=9.0, frameon=True, facecolor="white", edgecolor="#E0E0E0", loc="lower left")
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.set_xlim(0, max_x)
    ax.set_ylim(0, max_y)

    plt.tight_layout()
    plt.savefig(save_path, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close()
    print(f"  [fig] HV vs CV% → {save_path}")


def print_summary(metrics, hv_dir):
    print("\n" + "="*72)
    print(f"  {'Algoritmo':15s} {'HV_dir':>8s} {'CV%_dir':>8s} {'HV_norm':>8s} {'IGD+':>8s} {'Spacing':>8s}")
    print("="*72)
    for name in ALGO_NAMES:
        if name not in metrics or len(metrics[name]["hv"]) == 0:
            continue
        m      = metrics[name]
        hv_d   = hv_dir[name].mean()
        cv_d   = hv_dir[name].std() / hv_d * 100 if hv_d > 0 else float("nan")
        hv_n   = m["hv"].mean()
        igd    = m["igd"].mean()
        sp     = m["sp"].mean()
        flag   = "✓" if cv_d < 15 else "†"
        print(f"  {name:15s} {hv_d:8.4f} {cv_d:7.1f}% {hv_n:8.4f} {igd:8.4f} {sp:8.4f}  [{flag}]")
    print("="*72)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--network", default="medellin")
    parser.add_argument("--runs",    type=int, default=30)
    parser.add_argument("--tag",     default="")
    args = parser.parse_args()

    print(f"\n[plot] Loading Pareto fronts — Network: {args.network}, {args.runs} runs …")
    fronts = load_fronts(args.network, args.runs)

    print("[plot] Computing indicators …")
    metrics_data, ideal, nadir = compute_metrics(fronts)
    hv_direct_data = hv_direct(fronts)

    print_summary(metrics_data, hv_direct_data)

    tag = f"_{args.tag}" if args.tag else ""
    nlabel = NET_LABEL.get(args.network, args.network)
    OBJ_RAW = OBJ_RAW_BY_NET.get(args.network, OBJ_RAW_BY_NET["medellin"])
    globals()["OBJ_RAW"] = OBJ_RAW

    print("[plot] Generating high-resolution figures (dpi=300) …")
    plot_radar(metrics_data, hv_direct_data, os.path.join(FIG_DIR, f"radar{tag}_{args.network}.png"), nlabel)
    plot_boxplot_hv(hv_direct_data, os.path.join(FIG_DIR, f"boxplot_hv{tag}_{args.network}.png"), nlabel)
    plot_pareto(fronts, os.path.join(FIG_DIR, f"pareto_scatter{tag}_{args.network}.png"), nlabel)
    plot_hv_cv(hv_direct_data, os.path.join(FIG_DIR, f"hv_vs_cv{tag}_{args.network}.png"), nlabel)

    print(f"\n[DONE] High-quality figures saved to {FIG_DIR}/")
