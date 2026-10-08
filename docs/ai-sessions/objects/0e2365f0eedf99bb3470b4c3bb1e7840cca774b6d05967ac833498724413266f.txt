param(
    [string]$PythonPath = 'python',
    [string]$RunId = 'full-20261008-v3',
    [ValidateRange(1, 65535)][int]$Port = 8765,
    [switch]$Stop,
    [switch]$OpenBrowser
)
$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path -Parent $PSScriptRoot
$taskUrl = "http://127.0.0.1:$Port"
$taskOutput = Join-Path $taskRoot 'outputs/data-dashboard'
$taskPidFile = Join-Path $taskOutput "server-$Port.pid"

if ($Stop) {
    if (-not (Test-Path -LiteralPath $taskPidFile)) { throw 'No recorded dashboard process for this port.' }
    $taskPid = [int](Get-Content -Raw -LiteralPath $taskPidFile).Trim()
    $taskProcess = Get-CimInstance Win32_Process -Filter "ProcessId=$taskPid"
    if ($null -eq $taskProcess) { Write-Output 'Dashboard process has already stopped.'; return }
    $taskCommand = $taskProcess.CommandLine.Replace('/', '\')
    if ($taskCommand -notmatch '(^|\s)-m\s+raed_agritrust\.dashboard(\s|$)' -or -not $taskCommand.Contains($taskRoot)) {
        throw 'The recorded process does not belong to this project dashboard; it was not stopped.'
    }
    Stop-Process -Id $taskPid
    Write-Output "Stopped dashboard process $taskPid."
    return
}

try { $taskExisting = Invoke-RestMethod -Uri "$taskUrl/api/info" -TimeoutSec 2 } catch { $taskExisting = $null }
if ($null -ne $taskExisting) {
    if ($taskExisting.app -ne 'raed-data-dashboard' -or $taskExisting.root -ne $taskRoot -or $taskExisting.run_id -ne $RunId) { throw 'This port is serving a different snapshot or project.' }
    Write-Output "Dashboard is already running: $taskUrl"
    if ($OpenBrowser) { Start-Process $taskUrl }
    return
}

$taskInterpreter = (Get-Command $PythonPath -ErrorAction Stop).Source
New-Item -ItemType Directory -Path $taskOutput -Force | Out-Null
$taskPriorPythonPath = $env:PYTHONPATH
$taskPriorEncoding = $env:PYTHONIOENCODING
try {
    $env:PYTHONPATH = Join-Path $taskRoot 'src'
    $env:PYTHONIOENCODING = 'utf-8'
    $taskArguments = @('-u', '-m', 'raed_agritrust.dashboard', '--root', ('"' + $taskRoot + '"'), '--run-id', $RunId, '--port', $Port)
    $taskWorker = Start-Process -FilePath $taskInterpreter -ArgumentList $taskArguments -WorkingDirectory $taskRoot -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $taskOutput "server-$Port.stdout.log") -RedirectStandardError (Join-Path $taskOutput "server-$Port.stderr.log")
    Set-Content -LiteralPath $taskPidFile -Value $taskWorker.Id -Encoding ascii
} finally {
    $env:PYTHONPATH = $taskPriorPythonPath
    $env:PYTHONIOENCODING = $taskPriorEncoding
}
$taskReady = $false
for ($taskAttempt = 0; $taskAttempt -lt 25; $taskAttempt++) {
    if ($taskWorker.HasExited) { throw "Dashboard exited. See $taskOutput/server-$Port.stderr.log" }
    try {
        $taskHealth = Invoke-RestMethod -Uri "$taskUrl/api/info" -TimeoutSec 2
        $taskReady = $taskHealth.app -eq 'raed-data-dashboard' -and $taskHealth.run_id -eq $RunId -and $taskHealth.root -eq $taskRoot
    } catch { }
    if ($taskReady) { break }
    Start-Sleep -Milliseconds 200
}
if (-not $taskReady) { throw "Dashboard has not answered yet. Check $taskOutput/server-$Port.stderr.log" }
Write-Output "Dashboard: $taskUrl"
Write-Output 'Charts are ready. On first launch, the local record browsing index is built in the background.'
if ($OpenBrowser) { Start-Process $taskUrl }
