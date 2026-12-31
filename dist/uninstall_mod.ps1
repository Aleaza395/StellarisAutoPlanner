# Removes only the Stellaris Auto Planner (SAP) local mod files.
# It never touches launcher-v2.sqlite, Steam, or any pdx_* mod.
param(
    [string]$StellarisModDir = (Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'Paradox Interactive\Stellaris\mod')
)

$ErrorActionPreference = 'Stop'
if (-not (Test-Path -LiteralPath $StellarisModDir)) {
    Write-Host "Mod directory not found: $StellarisModDir"
    exit 0
}
$StellarisModDir = (Resolve-Path -LiteralPath $StellarisModDir).Path
$dstDir = Join-Path $StellarisModDir 'StellarisAutoPlanner'
$dstMod = Join-Path $StellarisModDir 'StellarisAutoPlanner.mod'

if (Test-Path -LiteralPath $dstDir) {
    Remove-Item -LiteralPath $dstDir -Recurse -Force
    Write-Host "Removed $dstDir"
}
if (Test-Path -LiteralPath $dstMod) {
    Remove-Item -LiteralPath $dstMod -Force
    Write-Host "Removed $dstMod"
}
Write-Host "Done. Disable/remove the mod from the launcher playset and restart the launcher."
Write-Host "Backup folders named StellarisAutoPlanner_bak_* are left untouched; delete them manually if not needed."
