# Installs only the Stellaris Auto Planner (SAP) local mod files.
# It never touches launcher-v2.sqlite, Steam, or any pdx_* mod.
param(
    [string]$StellarisModDir = (Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'Paradox Interactive\Stellaris\mod')
)

$ErrorActionPreference = 'Stop'

function Find-FirstExisting([string[]]$Paths) {
    foreach ($p in $Paths) {
        if (Test-Path -LiteralPath $p) { return (Resolve-Path -LiteralPath $p).Path }
    }
    return $null
}

$srcDir = Find-FirstExisting @(
    (Join-Path $PSScriptRoot 'StellarisAutoPlanner'),
    (Join-Path $PSScriptRoot '..\mod\StellarisAutoPlanner')
)
$srcMod = Find-FirstExisting @(
    (Join-Path $PSScriptRoot 'StellarisAutoPlanner.mod'),
    (Join-Path $PSScriptRoot '..\mod\StellarisAutoPlanner.mod')
)

if (-not $srcDir) { throw "StellarisAutoPlanner folder not found next to this script or in ..\mod\" }
if (-not $srcMod) { throw "StellarisAutoPlanner.mod not found next to this script or in ..\mod\" }

if (-not (Test-Path -LiteralPath $StellarisModDir)) {
    New-Item -ItemType Directory -Path $StellarisModDir -Force | Out-Null
}
$StellarisModDir = (Resolve-Path -LiteralPath $StellarisModDir).Path
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$dstDir = Join-Path $StellarisModDir 'StellarisAutoPlanner'
$dstMod = Join-Path $StellarisModDir 'StellarisAutoPlanner.mod'

if (Test-Path -LiteralPath $dstDir) {
    $bak = Join-Path $StellarisModDir "StellarisAutoPlanner_bak_$stamp"
    Move-Item -LiteralPath $dstDir -Destination $bak
    Write-Host "Backed up old folder to $bak"
}
if (Test-Path -LiteralPath $dstMod) {
    $bakMod = Join-Path $StellarisModDir "StellarisAutoPlanner.mod.bak_$stamp"
    Move-Item -LiteralPath $dstMod -Destination $bakMod
    Write-Host "Backed up old descriptor to $bakMod"
}

Copy-Item -LiteralPath $srcDir -Destination $dstDir -Recurse
Copy-Item -LiteralPath $srcMod -Destination $dstMod

# sanity check: every script file was copied
$srcCount = (Get-ChildItem -LiteralPath $srcDir -Recurse -File).Count
$dstCount = (Get-ChildItem -LiteralPath $dstDir -Recurse -File).Count
if ($srcCount -ne $dstCount) { throw "Copy verification failed: $srcCount source files vs $dstCount copied files" }

Write-Host ""
Write-Host "Installed Stellaris Auto Planner:"
Write-Host "  $dstDir"
Write-Host "  $dstMod"
Write-Host "Files copied: $dstCount"
Write-Host ""
Write-Host "Next steps:"
Write-Host "  1. Restart the Stellaris launcher (this script does NOT edit launcher-v2.sqlite)."
Write-Host "  2. Enable 'Stellaris Auto Planner (SAP)' in your playset."
Write-Host "  3. Start the game. Planet decisions appear on standard-district owned planets;"
Write-Host "     fleet decisions appear on the capital planet."
Write-Host "Do not run the game and the launcher installer at the same time from two sessions."
