param(
    [string]$Plan = (Join-Path $PSScriptRoot 'suite-plan.json'),
    [string]$Out,
    [string]$Resume,
    [double]$Hours = 0,
    [switch]$Execute
)
$ErrorActionPreference = 'Stop'
$suiteArgs = @('-X', 'utf8', (Join-Path $PSScriptRoot 'run_suite.py'))
if ($Resume) { $suiteArgs += @('--resume', $Resume) } else { $suiteArgs += @('--plan', $Plan) }
if ($Out) { $suiteArgs += @('--out', $Out) }
if ($Hours -gt 0) { $suiteArgs += @('--hours', "$Hours") }
if (-not $Execute) {
    & python @suiteArgs
    exit $LASTEXITCODE
}
$startedHere = $false
$suiteExit = 1
try {
    $healthy = $false
    try { $healthy = (Invoke-RestMethod 'http://127.0.0.1:18080/health' -TimeoutSec 2).status -eq 'ok' } catch {}
    if (-not $healthy) {
        & (Join-Path $PSScriptRoot 'agentshield-smoke/start_local.ps1')
        $startedHere = $true
        for ($attempt = 0; $attempt -lt 60; $attempt++) {
            try { $healthy = (Invoke-RestMethod 'http://127.0.0.1:18080/health' -TimeoutSec 2).status -eq 'ok' } catch {}
            if ($healthy) { break }
            Start-Sleep -Seconds 1
        }
        if (-not $healthy) { throw 'Local server failed to become healthy. Inspect shared server.stderr.txt.' }
    }
    & python @suiteArgs --execute
    $suiteExit = $LASTEXITCODE
} finally {
    if ($startedHere) {
        $suiteServerId = [int](Get-Content (Join-Path $PSScriptRoot 'agentshield-smoke/server.pid'))
        $suiteServer = Get-Process -Id $suiteServerId -ErrorAction SilentlyContinue
        if ($suiteServer -and $suiteServer.ProcessName -eq 'llama-server') { Stop-Process -Id $suiteServerId }
    }
}
exit $suiteExit
