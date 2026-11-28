# T06: seleccion robusta (t06_seleccion_v2.py) y luego el brazo tuned del factorial (run_v2.py --exp E4, 30 semillas).
# Uso, desde la raiz del proyecto:  powershell -File python\lanzar_t06_tuned.ps1 [-Workers 4]
# Reanudable: las dos etapas saltan lo que ya existe. Logs en results_v2\logs\T06_sel.* y E4_tuned.*
param([int]$Workers = 4)
$py = "C:\Users\josem\miniforge3\envs\ems-jes\python.exe"
$env:PATH = "C:\Users\josem\miniforge3\envs\ems-jes\Library\bin;" + $env:PATH
$p = Start-Process -NoNewWindow -Wait -PassThru -FilePath $py -ArgumentList "python\t06_seleccion_v2.py --workers $Workers" `
  -RedirectStandardOutput results_v2\logs\T06_sel.out -RedirectStandardError results_v2\logs\T06_sel.err
if ($p.ExitCode -ne 0) { Write-Host "T06 seleccion fallo (ver results_v2\logs\T06_sel.err)"; exit 1 }
Write-Host "T06 seleccion terminada: results_v2\E4\best_params_final.csv"
$p = Start-Process -NoNewWindow -Wait -PassThru -FilePath $py -ArgumentList "python\run_v2.py --exp E4 --network all --runs 30 --workers $Workers" `
  -RedirectStandardOutput results_v2\logs\E4_tuned.out -RedirectStandardError results_v2\logs\E4_tuned.err
if ($p.ExitCode -ne 0) { Write-Host "E4 tuned fallo (ver results_v2\logs\E4_tuned.err)"; exit 1 }
Write-Host "E4 tuned terminado: results_v2\E4\<red>\metrics.csv"
