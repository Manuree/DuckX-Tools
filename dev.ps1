# Editor-agnostic Blender dev helpers. Run from any terminal:
#   .\dev.ps1           # open Blender + enable addon + watch reload
#   .\dev.ps1 check     # headless enable check, then exit
#   .\dev.ps1 reload    # hot-reload addon in an already-running Blender
#
# Override the Blender path once for the whole machine:
#   [Environment]::SetEnvironmentVariable("DUCKX_BLENDER", "C:\path\to\blender.exe", "User")

param(
    [Parameter(Position = 0)]
    [ValidateSet("run", "check", "reload")]
    [string]$Command = "run"
)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
Set-Location $Root

$Blender = $env:DUCKX_BLENDER
if (-not $Blender) {
    $Blender = "C:\Program Files\Blender Launche\stable\blender-5.2.0-lts.fbe6228777e7\blender.exe"
}

if ($Command -ne "reload" -and -not (Test-Path -LiteralPath $Blender)) {
    Write-Error @"
Blender not found: $Blender
Set DUCKX_BLENDER to your blender.exe path, e.g.:
  `$env:DUCKX_BLENDER = 'C:\path\to\blender.exe'
"@
}

switch ($Command) {
    "reload" {
        $trigger = Join-Path $Root ".reload_trigger"
        Set-Content -Path $trigger -Value "reload"
        Write-Host "[dev] touched $trigger (Blender must already be running via .\dev.ps1)"
    }
    "check" {
        Write-Host "[dev] headless check via $Blender"
        & $Blender --background --python (Join-Path $Root "dev_run.py")
        exit $LASTEXITCODE
    }
    default {
        Write-Host "[dev] launching $Blender"
        & $Blender --python (Join-Path $Root "dev_run.py")
        exit $LASTEXITCODE
    }
}
