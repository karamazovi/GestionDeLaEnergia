# Lanza E4 (T06): ajuste de hiperparametros con optuna, 13 pares algoritmo/operador (como E3), uno tras otro;
# cada par reparte sus trials entre -Workers procesos sobre el mismo estudio SQLite.
# Ejecutar en una terminal aparte (no dentro del chat):
#   powershell -File python\lanzar_e4.ps1 -Workers 4
# Logs en results_v2\logs\E4.out y E4.err. Reanudable: los estudios (results_v2\E4\optuna_<algo>_<op>.db) guardan
# los trials completos y al relanzar solo se corren los que faltan. Al final queda results_v2\E4\best_params.csv.
param([int]$Workers = 4, [int]$Trials = 150, [int]$NEval = 20000)
$Raiz = Split-Path -Parent $PSScriptRoot
$Env_ = "C:\Users\josem\miniforge3\envs\ems-jes"
$env:PATH = "$Env_\Library\bin;$Env_;" + $env:PATH
Set-Location $Raiz
New-Item -ItemType Directory -Force results_v2\logs | Out-Null
$py = "$Env_\python.exe"
$pares = @()
foreach ($a in "nsga2", "nsga3", "moead", "rvea", "agemoea2", "smsemoa") { foreach ($o in "sbx", "de") { $pares += ,@($a, $o) } }
$pares += ,@("mopso", "na")
$fallos = 0
foreach ($p in $pares) {
  Write-Host "E4 $($p[0])/$($p[1])"
  $r = Start-Process -NoNewWindow -Wait -PassThru -FilePath $py `
    -ArgumentList "python\tune_v2.py --algo $($p[0]) --op $($p[1]) --trials $Trials --n-eval $NEval --workers $Workers --out results_v2\E4" `
    -RedirectStandardOutput "results_v2\logs\E4_$($p[0])_$($p[1]).out" -RedirectStandardError "results_v2\logs\E4_$($p[0])_$($p[1]).err"
  Get-Content "results_v2\logs\E4_$($p[0])_$($p[1]).out" | Add-Content results_v2\logs\E4.out
  Get-Content "results_v2\logs\E4_$($p[0])_$($p[1]).err" | Add-Content results_v2\logs\E4.err
  Remove-Item "results_v2\logs\E4_$($p[0])_$($p[1]).out", "results_v2\logs\E4_$($p[0])_$($p[1]).err"
  if ($r.ExitCode -ne 0) { $fallos++ }
}
if ($fallos -gt 0) { Write-Host "E4: $fallos pares fallaron; revisa results_v2\logs\E4.err y relanza para reanudar."; exit 1 }
Write-Host "E4 terminado: results_v2\E4\best_params.csv"
