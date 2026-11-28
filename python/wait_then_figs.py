"""
wait_then_figs.py — Espera a que termine la corrida E2 actual de una red y
luego genera las figuras (en inglés) y las copia al directorio de la plantilla LaTeX.

Uso:
    python wait_then_figs.py --network medellin --runs 30 --copy-suffix ""
    python wait_then_figs.py --network capurgana --runs 30 --copy-suffix "_cap"

Detección de fin: el archivo results/statistical/summary_hv_<net>.csv se reescribe
al final del experimento; esperamos a que su mtime supere el instante de arranque.
"""
import os, sys, time, shutil, subprocess, argparse

HERE = os.path.dirname(__file__)
ROOT = os.path.join(HERE, "..")
STAT = os.path.join(ROOT, "results", "statistical")
FIG  = os.path.join(ROOT, "results", "figures")
TPL  = os.path.join(ROOT, "Template_2023")

# Mapa figura generada -> nombre esperado en LaTeX
FIGMAP = {
    "radar":       "fig_radar",
    "boxplot_hv":  "fig_boxplot",
    "pareto_scatter": "fig_pareto",
    "hv_vs_cv":    "fig_hvcv",
}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--network", required=True)
    ap.add_argument("--runs", type=int, default=30)
    ap.add_argument("--copy-suffix", default="")
    ap.add_argument("--timeout-h", type=float, default=30.0)
    args = ap.parse_args()

    summary = os.path.join(STAT, f"summary_hv_{args.network}.csv")
    t0 = time.time()
    base_mtime = os.path.getmtime(summary) if os.path.exists(summary) else 0.0
    print(f"[wait] esperando fin de E2 {args.network} (summary mtime base={base_mtime:.0f}) ...", flush=True)

    deadline = t0 + args.timeout_h * 3600
    while time.time() < deadline:
        if os.path.exists(summary) and os.path.getmtime(summary) > base_mtime + 1:
            # margen: esperar 20s a que termine de escribir todos los CSV
            time.sleep(20)
            print(f"[wait] E2 {args.network} TERMINADO (summary actualizado).", flush=True)
            break
        time.sleep(30)
    else:
        print(f"[wait] TIMEOUT esperando {args.network}", flush=True)
        sys.exit(2)

    # Generar figuras (en inglés, red-aware)
    print(f"[figs] generando figuras {args.network} ...", flush=True)
    r = subprocess.run([sys.executable, os.path.join(HERE, "plot_results.py"),
                        "--network", args.network, "--runs", str(args.runs)],
                       cwd=HERE)
    if r.returncode != 0:
        print("[figs] ERROR en plot_results.py", flush=True); sys.exit(3)

    # Copiar al directorio de la plantilla con los nombres esperados
    sfx = args.copy_suffix
    for gen, latex in FIGMAP.items():
        src = os.path.join(FIG, f"{gen}_{args.network}.png")
        dst = os.path.join(TPL, f"{latex}{sfx}.png")
        if os.path.exists(src):
            shutil.copy(src, dst)
            print(f"  copiado {os.path.basename(src)} -> {os.path.basename(dst)}", flush=True)
        else:
            print(f"  [WARN] no existe {src}", flush=True)

    print(f"[DONE] figuras {args.network} listas.", flush=True)

if __name__ == "__main__":
    main()
