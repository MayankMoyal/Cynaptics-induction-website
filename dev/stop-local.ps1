param([int]$Port=8000)
$ErrorActionPreference='Stop'
$python=(Resolve-Path "$PSScriptRoot\.venv\Scripts\python.exe").Path
$listener=Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if (!$listener) { Write-Output "No listener on port $Port"; return }
$server=Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
$launcher=Get-CimInstance Win32_Process -Filter "ProcessId=$($server.ParentProcessId)"
if (($server.ExecutablePath -ne $python -and $launcher.ExecutablePath -ne $python) -or
    $server.CommandLine -notmatch 'local\.py"?\s' -or $server.CommandLine -notmatch '--portal') {
    throw "The listener on $Port is not this project's portal."
}
Stop-Process -Id $server.ProcessId -ErrorAction Stop
Write-Output "Stopped the local portal on port $Port."
