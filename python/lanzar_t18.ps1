# T18 (sensibilidad): espera a que termine lanzar_cadena.ps1 (T11 mide tiempos y debe ir sola) y luego corre.
# Uso, desde la raiz:  powershell -File python\lanzar_t18.ps1 [-Workers 4]
param([int]$Workers = 4)
$py = "C:\Users\josem\miniforge3\envs\ems-jes\python.exe"
$env:PATH = "C:\Users\josem\miniforge3\envs\ems-jes\Library\bin;" + $env:PATH
while (Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" | Where-Object CommandLine -match 'lanzar_cadena\.ps1') {
  Start-Sleep -Seconds 120
}
Write-Host "$(Get-Date -Format 'dd/MM HH:mm') T18 empieza"
$p = Start-Process -NoNewWindow -Wait -PassThru -FilePath $py -ArgumentList "python\t18_sensibilidad_v2.py --workers $Workers" `
  -RedirectStandardOutput results_v2\logs\T18.out -RedirectStandardError results_v2\logs\T18.err
if ($p.ExitCode -ne 0) { Write-Host "T18 fallo (ver results_v2\logs\T18.err)"; exit 1 }
Write-Host "$(Get-Date -Format 'dd/MM HH:mm') T18 terminada"
