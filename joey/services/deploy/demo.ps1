# Loads .env into this process without printing any value, and echoes each command before running it.
Get-Content .env | Where-Object { $_ -match '^[A-Z_]+=' } | ForEach-Object { $k, $v = $_ -split '=', 2; Set-Item "env:$k" $v }
function Run([string]$cmd) { Write-Host ""; Write-Host "PS> $cmd" -ForegroundColor Yellow; Invoke-Expression $cmd }
function Note([string]$text) { Write-Host ""; Write-Host "# $text" -ForegroundColor Cyan }
# Short names for the two request helpers so the command lines stay readable in screenshots.
$script:helpers = $PSScriptRoot
function api { & .venv\Scripts\python.exe "$script:helpers\api.py" @args }
function flow { & .venv\Scripts\python.exe "$script:helpers\flow.py" }
function envnames([string]$image) { ((docker image inspect $image --format '{{json .Config.Env}}' | ConvertFrom-Json) | ForEach-Object { ($_ -split '=')[0] }) -join ', ' }
