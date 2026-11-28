"""
run_capurgana.py — Pipeline completo E2 Capurganá:
  1. run_experiments.py E2 capurgana (30 runs, 300 gen)
  2. stats_hvdir.py capurgana (HV directo + Friedman/Wilcoxon/Vargha)
  3. plot_results.py capurgana (figuras en inglés)
  4. copia figuras a Template_2023 con sufijo _cap
"""
import os, sys, shutil, subprocess

HERE = os.path.dirname(__file__)
ROOT = os.path.join(HERE, "..")
FIG  = os.path.join(ROOT, "results", "figures")
TPL  = os.path.join(ROOT, "Template_2023")
PY   = sys.executable

FIGMAP = {"radar":"fig_radar", "boxplot_hv":"fig_boxplot",
          "pareto_scatter":"fig_pareto", "hv_vs_cv":"fig_hvcv"}

def step(cmd):
    print(f"\n>>> {' '.join(cmd)}", flush=True)
    r = subprocess.run(cmd, cwd=HERE)
    if r.returncode != 0:
        print(f"[ERROR] fallo: {cmd}", flush=True); sys.exit(r.returncode)

def main():
    step([PY, "run_experiments.py", "--experiment", "E2",
          "--network", "capurgana", "--runs", "30", "--ngen", "300"])
    step([PY, "stats_hvdir.py", "--network", "capurgana", "--runs", "30"])
    step([PY, "plot_results.py", "--network", "capurgana", "--runs", "30"])
    for gen, latex in FIGMAP.items():
        src = os.path.join(FIG, f"{gen}_capurgana.png")
        dst = os.path.join(TPL, f"{latex}_cap.png")
        if os.path.exists(src):
            shutil.copy(src, dst); print(f"  copiado -> {os.path.basename(dst)}", flush=True)
    print("\n[DONE-CAPURGANA] pipeline completo.", flush=True)

if __name__ == "__main__":
    main()
