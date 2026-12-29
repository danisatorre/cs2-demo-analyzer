# Construye dist\CS2 Demo Analyzer y su .zip. Necesita Node.js y uv; quien use el resultado, no.
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot
$name = "CS2 Demo Analyzer"
$out = Join-Path $root "dist\$name"

function Invoke-Step([string]$title, [scriptblock]$command) {
    Write-Host "== $title"
    & $command
    if ($LASTEXITCODE -ne 0) { throw "Ha fallado: $title" }
}

Push-Location $root
try {
    Invoke-Step "Dependencias de Python" { uv sync --frozen }
    Invoke-Step "Dependencias de la interfaz" { npm --prefix frontend ci --no-audit --no-fund }
    Invoke-Step "Interfaz" { npm --prefix frontend run build }
    Invoke-Step "Ejecutable" { uv run --no-sync pyinstaller packaging\cs2da.spec --noconfirm --log-level WARN }
    Invoke-Step "Licencias" { uv run --no-sync python packaging\licencias.py "$out\LICENCIAS.txt" }
    Copy-Item packaging\app.config "$out\$name.exe.config"
    Copy-Item packaging\LEEME.txt $out

    $version = (Get-Item "$out\$name.exe").VersionInfo.ProductVersion
    $zip = Join-Path $root "dist\CS2-Demo-Analyzer-$version.zip"
    if (Test-Path $zip) { Remove-Item $zip }
    # El tar de Windows, y no el de Git, que no sabe crear .zip.
    Invoke-Step "Zip" { & "$env:SystemRoot\System32\tar.exe" -a -c -f $zip -C (Join-Path $root "dist") $name }
    Write-Host ("Listo: {0} ({1:N0} MB)" -f $zip, ((Get-Item $zip).Length / 1MB))
}
finally { Pop-Location }
