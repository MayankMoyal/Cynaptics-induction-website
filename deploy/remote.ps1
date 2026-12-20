# Run from PowerShell when ready. SSH command template: ssh -p <port> <user>@<host>
# Password: enter at the interactive SSH prompt only.
param([string]$SshDestination = "", [int]$Port = 22, [switch]$CheckOnly)
$ErrorActionPreference = "Stop"
if ($SshDestination -notmatch '^[\w.-]+@[\w.-]+$' -or $Port -lt 1 -or $Port -gt 65535) {
    throw "Set -SshDestination user@host and the SSH port"
}
Push-Location (Split-Path $PSScriptRoot -Parent)
try {
    $archive = Join-Path (Get-Location) "dist/release.tar.gz"
    New-Item -ItemType Directory -Force dist | Out-Null
    tar.exe -czf $archive --exclude=".env*" --exclude=__pycache__ --exclude="*.db*" --exclude=node_modules --exclude="*.zip" --exclude=tests --exclude=".pytest_cache" backend shared starter_kit eval-images deploy
    if ($LASTEXITCODE) { throw "Packaging failed" }
    scp -P $Port $archive "${SshDestination}:~/cynaptics-release.tar.gz"
    if ($LASTEXITCODE) { throw "Upload failed" }
    $stage = 'set -e; cd ~/cynaptics; test -f .env || { echo Missing server .env; exit 1; }; release=$(mktemp -d release.XXXXXXXX); tar -xzf ~/cynaptics-release.tar.gz -C $release; cd $release; ln -s ../.env .env; '
    if ($CheckOnly) {
        $stage += 'bash deploy/deploy.sh --check'
    } else {
        $stage += 'bash deploy/deploy.sh; ln -sfn $release ../current'
    }
    ssh -t -p $Port $SshDestination $stage
    if ($LASTEXITCODE) { throw "Server deployment failed" }
} finally { Pop-Location }
