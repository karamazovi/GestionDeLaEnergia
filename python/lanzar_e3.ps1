# Lanza E3 (T05): factorial algoritmo x operador, 13 configuraciones x 2 redes x 30 semillas x 60 000 evaluaciones.
# Ejecutar desde cualquier carpeta, en una terminal aparte (no dentro del chat):
#   powershell -File python\lanzar_e3.ps1
# Logs en results_v2\logs\E3.out y E3.err. Es reanudable: cada unidad escribe sus archivos y, si ya
# existen, se salta; se puede relanzar si se interrumpe. Al final corre t03_resumen.py --exp E3.
$Raiz = Split-Path -Parent $PSScriptRoot
$Env_ = "C:\Users\josem\miniforge3\envs\ems-jes"
$env:PATH = "$Env_\Library\bin;$Env_;" + $env:PATH
Set-Location $Raiz
New-Item -ItemType Directory -Force results_v2\logs | Out-Null
$py = "$Env_\python.exe"

$p = Start-Process -NoNewWindow -Wait -PassThru -FilePath $py `
  -ArgumentList "python\run_v2.py --exp E3 --network all --algos all --operator sbx,de --runs 30 --workers 4" `
  -RedirectStandardOutput results_v2\logs\E3.out -RedirectStandardError results_v2\logs\E3.err
if ($p.ExitCode -ne 0) { Write-Host "E3 fallo o tuvo unidades fallidas (codigo $($p.ExitCode)); revisa results_v2\logs\E3.out/.err y los *_error.txt. Relanza para reanudar."; exit 1 }

& $py python\t03_resumen.py --exp E3
