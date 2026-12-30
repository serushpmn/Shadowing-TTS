$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$python=Join-Path $PWD '.venv/Scripts/python.exe'
& $python -m alembic upgrade head
if ($LASTEXITCODE) {throw 'Migration failed'}
$api=Start-Process -FilePath $python -ArgumentList '-m uvicorn backend.main:app --no-access-log --host 127.0.0.1 --port 8000' -WindowStyle Hidden -PassThru -RedirectStandardError "$PWD/api.log"
try {
  Start-Sleep -Seconds 2
  if ($api.HasExited) {throw 'API stopped. Check api.log'}
  npm.cmd run dev
} finally {
  if (!$api.HasExited) {Stop-Process -Id $api.Id}
}
