$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$entryPoint = Join-Path $projectRoot "run_app.py"
$distPath = Join-Path $projectRoot "dist"
$buildPath = Join-Path $projectRoot "build"

Push-Location $projectRoot
try {
    python -m PyInstaller `
        --noconfirm `
        --clean `
        --onefile `
        --windowed `
        --name ConcentricCircles `
        --distpath $distPath `
        --workpath $buildPath `
        --specpath $buildPath `
        $entryPoint
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller zakończył działanie z kodem $LASTEXITCODE."
    }
}
finally {
    Pop-Location
}
