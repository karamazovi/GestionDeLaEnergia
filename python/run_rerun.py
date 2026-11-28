# -*- coding: utf-8 -*-
"""Re-ejecución con presupuesto IGUAL (60 000 FEs) — solo algoritmos afectados.
  Medellín : NSGA-III, MOEAD, RVEA   (NSGA-II y MOPSO se reutilizan, config idéntica)
  Capurganá: NSGA-III, MOEAD, RVEA, MOPSO   (NSGA-II se reutiliza)
Luego regenera estadísticas (HV directo) y figuras (en inglés) para ambas redes.
"""
import os, sys, shutil, subprocess
HERE = os.path.dirname(__file__)
ROOT = os.path.join(HERE, "..")
FIG  = os.path.join(ROOT, "results", "figures")
TPL  = os.path.join(ROOT, "Template_2023")
PY   = sys.executable
FIGMAP = {"radar":"fig_radar","boxplot_hv":"fig_boxplot","pareto_scatter":"fig_pareto","hv_vs_cv":"fig_hvcv"}

def step(cmd):
    print(f"\n>>> {' '.join(cmd)}", flush=True)
    r = subprocess.run(cmd, cwd=HERE)
    if r.returncode != 0:
        print(f"[ERROR] {cmd}", flush=True); sys.exit(r.returncode)

def figs(net, suffix):
    step([PY, "stats_hvdir.py", "--network", net, "--runs", "30"])
    step([PY, "plot_results.py", "--network", net, "--runs", "30"])
    for gen, latex in FIGMAP.items():
        src = os.path.join(FIG, f"{gen}_{net}.png")
        dst = os.path.join(TPL, f"{latex}{suffix}.png")
        if os.path.exists(src):
            shutil.copy(src, dst); print(f"  copiado -> {os.path.basename(dst)}", flush=True)

# 1) Medellín: re-correr afectados
step([PY, "run_experiments.py", "--experiment", "E2", "--network", "medellin",
      "--runs", "30", "--ngen", "300", "--algos", "NSGA-III,MOEAD,RVEA"])
# 2) Capurganá: re-correr afectados + MOPSO (faltaba)
step([PY, "run_experiments.py", "--experiment", "E2", "--network", "capurgana",
      "--runs", "30", "--ngen", "300", "--algos", "NSGA-III,MOEAD,RVEA,MOPSO"])
# 3) estadísticas + figuras
print("\n=== Regenerando estadísticas y figuras (Medellín) ===", flush=True)
figs("medellin", "")
print("\n=== Regenerando estadísticas y figuras (Capurganá) ===", flush=True)
figs("capurgana", "_cap")
print("\n[DONE-RERUN] re-ejecución con 60k FEs completada para ambas redes.", flush=True)
