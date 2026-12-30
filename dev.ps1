$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$python=Join-Path $PWD '.venv/Scripts/python.exe'
if (!(Test-Path -LiteralPath $python)) {throw 'Python environment missing. Follow docs/installation.md'}
if (!(Get-Command npm.cmd -ErrorAction SilentlyContinue)) {throw 'Node.js and npm are required for development'}
if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) {throw 'Port 8000 is in use. Close the other app before starting development.'}
$api=Start-Process -FilePath $python -ArgumentList '-m backend.dev_server' -WindowStyle Hidden -PassThru -RedirectStandardError "$PWD/api.log"
try {
  $ready=$false
  for ($attempt=0; $attempt -lt 60; $attempt++) {
    if ($api.HasExited) {throw 'API stopped. Check api.log for startup or migration errors'}
    try {
      $health=Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/health' -TimeoutSec 2
      if ($health.state -eq 'ready') {$ready=$true; break}
    } catch { }
    Start-Sleep -Milliseconds 500
  }
  if (!$ready) {throw 'API readiness timed out. Check api.log'}
  npm.cmd run dev
} finally {
  if (!$api.HasExited) {Stop-Process -Id $api.Id}
}
