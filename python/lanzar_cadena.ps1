# Cadena despues de E4 (T06): T16 convergencia -> T17 modelo v1/v2 -> T08 anual -> T11 escalabilidad (va al final, sola,
# porque mide tiempos). Espera a que termine run_v2.py --exp E4 y verifica las 780 unidades antes de empezar.
# Uso, desde la raiz:  powershell -File python\lanzar_cadena.ps1 [-Workers 4]
# Reanudable: cada etapa salta lo que ya existe. Logs en results_v2\logs\<etapa>.out/.err
param([int]$Workers = 4)
$py = "C:\Users\josem\miniforge3\envs\ems-jes\python.exe"
$env:PATH = "C:\Users\josem\miniforge3\envs\ems-jes\Library\bin;" + $env:PATH
while (Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object CommandLine -match 'run_v2\.py --exp E4') {
  Start-Sleep -Seconds 120
}
$n = (Get-ChildItem results_v2\E4\medellin, results_v2\E4\capurgana -Filter *_F.csv -ErrorAction SilentlyContinue).Count
if ($n -lt 780) { Write-Host "E4 incompleto ($n/780): no se lanza la cadena"; exit 1 }
Write-Host "$(Get-Date -Format 'dd/MM HH:mm') E4 completo (780/780)"
foreach ($e in @(@("T16", "python\t16_convergencia_v2.py"), @("T17", "python\t17_modelo_v2.py"),
                 @("T08", "python\t08_anual_v2.py"), @("T11", "python\t11_escala_v2.py"))) {
  Write-Host "$(Get-Date -Format 'dd/MM HH:mm') $($e[0]) empieza"
  $p = Start-Process -NoNewWindow -Wait -PassThru -FilePath $py -ArgumentList "$($e[1]) --workers $Workers" `
    -RedirectStandardOutput "results_v2\logs\$($e[0]).out" -RedirectStandardError "results_v2\logs\$($e[0]).err"
  if ($p.ExitCode -ne 0) { Write-Host "$($e[0]) fallo (ver results_v2\logs\$($e[0]).err)"; exit 1 }
  Write-Host "$(Get-Date -Format 'dd/MM HH:mm') $($e[0]) terminada"
}
Write-Host "Cadena terminada"
