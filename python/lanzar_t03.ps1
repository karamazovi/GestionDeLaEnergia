# Lanza T03 en secuencia: normalizacion y luego piloto. Ejecutar desde cualquier carpeta:
#   powershell -File python\lanzar_t03.ps1
# Los logs van a results_v2\logs\. Es reanudable: se puede relanzar si se interrumpe.
$Raiz = Split-Path -Parent $PSScriptRoot
$Env_ = "C:\Users\josem\miniforge3\envs\ems-jes"
$env:PATH = "$Env_\Library\bin;$Env_;" + $env:PATH
Set-Location $Raiz
New-Item -ItemType Directory -Force results_v2\logs | Out-Null
$py = "$Env_\python.exe"

$p1 = Start-Process -NoNewWindow -Wait -PassThru -FilePath $py `
  -ArgumentList "python\run_v2.py --exp norm --network all --pop 200 --ngen 300 --workers 4" `
  -RedirectStandardOutput results_v2\logs\T03_norm.out -RedirectStandardError results_v2\logs\T03_norm.err
if ($p1.ExitCode -ne 0) { Write-Host "norm fallo (codigo $($p1.ExitCode)); revisa results_v2\logs\T03_norm.err"; exit 1 }

$p2 = Start-Process -NoNewWindow -Wait -PassThru -FilePath $py `
  -ArgumentList "python\run_v2.py --exp pilot --network all --runs 5 --pop 200 --ngen 100 --workers 4" `
  -RedirectStandardOutput results_v2\logs\T03_pilot.out -RedirectStandardError results_v2\logs\T03_pilot.err
if ($p2.ExitCode -ne 0) { Write-Host "pilot fallo (codigo $($p2.ExitCode)); revisa results_v2\logs\T03_pilot.err"; exit 1 }

& $py python\t03_resumen.py
