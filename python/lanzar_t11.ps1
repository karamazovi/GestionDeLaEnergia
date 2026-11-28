# T11 (escalabilidad): espera a que no quede ningun python corriendo T18 y reanuda T11 sola (mide tiempos).
# Uso, desde la raiz:  powershell -File python\lanzar_t11.ps1 [-Workers 4]
param([int]$Workers = 4)
$py = "C:\Users\josem\miniforge3\envs\ems-jes\python.exe"
$env:PATH = "C:\Users\josem\miniforge3\envs\ems-jes\Library\bin;" + $env:PATH
while (Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object CommandLine -match 't18_sensibilidad') {
  Start-Sleep -Seconds 60
}
Write-Host "$(Get-Date -Format 'dd/MM HH:mm') T11 se reanuda"
$p = Start-Process -NoNewWindow -Wait -PassThru -FilePath $py -ArgumentList "python\t11_escala_v2.py --workers $Workers" `
  -RedirectStandardOutput results_v2\logs\T11b.out -RedirectStandardError results_v2\logs\T11b.err
if ($p.ExitCode -ne 0) { Write-Host "T11 fallo (ver results_v2\logs\T11b.err)"; exit 1 }
Write-Host "$(Get-Date -Format 'dd/MM HH:mm') T11 terminada"
