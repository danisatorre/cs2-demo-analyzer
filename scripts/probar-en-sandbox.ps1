# Abre el ejecutable de dist\ en Windows Sandbox: un Windows limpio, sin Python ni Node.
# Las carpetas se comparten en solo lectura y todo se borra al cerrar la ventana.
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot
$app = Join-Path $root "dist\CS2 Demo Analyzer"
$demos = Join-Path $root "demos"
if (-not (Test-Path $app)) { throw "Primero ejecuta scripts\construir.ps1" }
if (-not (Get-Command WindowsSandbox.exe -ErrorAction SilentlyContinue)) {
    throw "Windows Sandbox no esta activado. Activalo en 'Activar o desactivar las caracteristicas de Windows'."
}

$desktop = "C:\Users\WDAGUtilityAccount\Desktop"
$folders = foreach ($folder in @($app, $demos) | Where-Object { Test-Path $_ }) {
    "<MappedFolder><HostFolder>$folder</HostFolder><SandboxFolder>$desktop\$(Split-Path $folder -Leaf)</SandboxFolder><ReadOnly>true</ReadOnly></MappedFolder>"
}
$file = Join-Path $root "dist\prueba.wsb"
@"
<Configuration>
  <MemoryInMB>8192</MemoryInMB>
  <MappedFolders>$($folders -join '')</MappedFolders>
  <LogonCommand><Command>explorer.exe "$desktop\CS2 Demo Analyzer\CS2 Demo Analyzer.exe"</Command></LogonCommand>
</Configuration>
"@ | Set-Content -Encoding UTF8 $file
Start-Process $file
