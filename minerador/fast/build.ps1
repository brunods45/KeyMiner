# Build the KeyMiner fast core (kmcore.dll) with MSVC (Visual Studio C++ tools).
# Run from anywhere:  powershell -ExecutionPolicy Bypass -File build.ps1
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$vswhere = "C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe"
if (-not (Test-Path $vswhere)) {
    Write-Error "Visual Studio nao encontrado. Instale 'Build Tools for Visual Studio' (workload: Desktop C++)."
    exit 1
}
$vs = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
$vc = Join-Path $vs "VC\Auxiliary\Build\vcvars64.bat"
if (-not (Test-Path $vc)) { Write-Error "vcvars64.bat nao encontrado em $vc"; exit 1 }
Push-Location $here
cmd /c "`"$vc`" >nul 2>&1 && cl /nologo /O2 /LD kmcore.c /Fe:kmcore.dll"
Pop-Location
if (Test-Path (Join-Path $here "kmcore.dll")) { Write-Host "OK: kmcore.dll compilado." }
else { Write-Error "Falha na compilacao." }
