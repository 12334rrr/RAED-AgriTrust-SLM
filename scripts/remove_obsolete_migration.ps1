param([switch]$Apply)
$ErrorActionPreference = 'Stop'
$taskRoot = (Resolve-Path -LiteralPath (Split-Path -Parent $PSScriptRoot)).ProviderPath
$taskMigrationRoot = [IO.Path]::GetFullPath((Join-Path $taskRoot 'outputs/migration'))
$taskOldPath = [IO.Path]::GetFullPath((Join-Path $taskMigrationRoot 'raed-transfer-20261014-01'))
$taskNewZip = [IO.Path]::GetFullPath((Join-Path $taskMigrationRoot 'compact-20261019-01.zip'))
$taskNewKey = Join-Path $taskRoot 'outputs/migration-keys/compact-20261019-01.key'
$taskExpectedHash = 'd752b757f16cffb1f7db4166fd6858173311fa355aeded19b5192a773cec602f'
if (-not (Test-Path -LiteralPath $taskOldPath)) {
    Write-Output 'The obsolete migration package is already absent.'
    return
}
if (-not (Test-Path -LiteralPath $taskNewZip)) { throw 'Keep the verified new ZIP locally before removing the old package.' }
if (-not (Test-Path -LiteralPath $taskNewKey) -or (Get-Item -LiteralPath $taskNewKey).Length -ne 32) { throw 'Retain the separate new 32-byte transfer key before cleanup.' }
if ((Get-Item -LiteralPath $taskNewZip).Length -ne 808081336) { throw 'New ZIP length differs from the verified delivery.' }
if ((Get-FileHash -LiteralPath $taskNewZip -Algorithm SHA256).Hash -ne $taskExpectedHash) { throw 'New ZIP hash verification failed.' }
$taskResolvedOld = (Resolve-Path -LiteralPath $taskOldPath).ProviderPath
if ($taskResolvedOld -ne $taskOldPath -or (Split-Path -Parent $taskResolvedOld) -ne $taskMigrationRoot) { throw 'Deletion target escaped the exact obsolete package directory.' }
foreach ($taskPath in @($taskRoot,(Join-Path $taskRoot 'outputs'),$taskMigrationRoot,$taskOldPath)) {
    if ((Get-Item -LiteralPath $taskPath -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Links and junctions are not permitted in the cleanup path.' }
}
$taskItems = @(Get-ChildItem -LiteralPath $taskOldPath -Recurse -Force)
if (@($taskItems | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint }).Count) { throw 'Old package contains links or junctions; nothing was deleted.' }
$taskFiles = @($taskItems | Where-Object { -not $_.PSIsContainer })
$taskBytes = ($taskFiles | Measure-Object -Property Length -Sum).Sum
if ($taskFiles.Count -ne 51 -or $taskBytes -ne 65014709422) { throw 'Old directory contents differ from the reviewed obsolete package; nothing was deleted.' }
Write-Output "Verified new ZIP. Exact obsolete target: $taskOldPath"
Write-Output "Obsolete package: $($taskFiles.Count) files, $taskBytes logical bytes."
if (-not $Apply) {
    Write-Output 'Preview only. Run this script with -Apply in your own PowerShell to delete that directory.'
    return
}
Remove-Item -LiteralPath $taskOldPath -Recurse -Force
if (Test-Path -LiteralPath $taskOldPath) { throw 'Old package removal did not finish.' }
Write-Output 'Obsolete package removed. Working data, key files and the new ZIP were retained.'
