$ErrorActionPreference = 'Stop'
$pilotRoot = $PSScriptRoot
$serverExe = Join-Path $pilotRoot 'local-model/runtime/llama-server.exe'
$modelFile = Join-Path $pilotRoot 'local-model/Qwen3-0.6B-Q8_0.gguf'
$serverArgs = @('-m', $modelFile, '--host', '127.0.0.1', '--port', '18080', '--alias', 'agentshield-tiny', '-c', '16384', '-n', '512', '--parallel', '1', '--threads', '4', '--jinja', '--reasoning', 'off', '--seed', '42', '--log-timestamps')
@{ executable=$serverExe; argv=$serverArgs; model_sha256=(Get-FileHash -LiteralPath $modelFile).Hash; runtime_zip_sha256=(Get-FileHash -LiteralPath (Join-Path $pilotRoot 'local-model/runtime.zip')).Hash; model_source='https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/resolve/main/Qwen3-0.6B-Q8_0.gguf'; runtime_source='https://github.com/ggml-org/llama.cpp/releases/download/b11696/llama-b11696-bin-win-cpu-x64.zip' } | ConvertTo-Json -Depth 5 | Set-Content (Join-Path $pilotRoot 'local-config.json')
$serverProcess = Start-Process -FilePath $serverExe -ArgumentList $serverArgs -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $pilotRoot 'server.stdout.txt') -RedirectStandardError (Join-Path $pilotRoot 'server.stderr.txt')
$serverProcess.Id | Set-Content (Join-Path $pilotRoot 'server.pid')
Write-Output "Local server PID: $($serverProcess.Id)"
