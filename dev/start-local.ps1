param([int]$Port = 8000, [string]$Origin = 'http://localhost:5173', [switch]$Check, [switch]$Portal)
$ErrorActionPreference = 'Stop'
$options = @('--port', "$Port", '--origin', $Origin)
if ($Check) { $options += '--check' }
if ($Portal) { $options += '--portal' }
& "$PSScriptRoot\.venv\Scripts\python.exe" -B "$PSScriptRoot\local.py" @options
if ($LASTEXITCODE -ne 0) { throw "Local API exited with code $LASTEXITCODE" }
