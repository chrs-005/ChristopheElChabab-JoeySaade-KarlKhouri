# login_attempt.ps1 <username> <password>: one login from the host, showing the status and the rate-limit headers.
# The JSON body goes through a temporary file because Windows PowerShell 5.1 strips quotes from native arguments.
param([string]$Username, [string]$Password)
$file = [IO.Path]::GetTempFileName()
@{ username_or_email = $Username; password = $Password } | ConvertTo-Json -Compress | Set-Content -LiteralPath $file -Encoding ascii -NoNewline
$r = curl.exe -s -i -H "Content-Type: application/json" --data-binary "@$file" http://127.0.0.1:8101/api/Joey-Saade/users/login
Remove-Item -LiteralPath $file
$status = ($r | Select-Object -First 1).Trim()
$headers = ($r | Where-Object { $_ -match '^(x-ratelimit-|retry-after)' } | ForEach-Object { $_.Trim() }) -join '  '
"$status  $headers"
