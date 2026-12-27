$ErrorActionPreference = 'Stop'
$Project = (Get-Location).Path
if (!(Test-Path (Join-Path $Project 'app\main.py'))) {
    throw 'Run this script from the Tomato-Live project root (the folder containing app\main.py).'
}

Write-Host "`n=== Tomato Live: repair and verification ===" -ForegroundColor Cyan
$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$backup = Join-Path $Project "tomato_live_repair_backup_$stamp"
New-Item -ItemType Directory -Path $backup | Out-Null
Copy-Item (Join-Path $Project 'app\workers\dispatch.py') $backup
Copy-Item (Join-Path $Project 'app\api\orders.py') $backup
Copy-Item (Join-Path $Project 'app\celery_app.py') $backup
Write-Host "Backup created: $backup" -ForegroundColor Green

# Fix worker/model field mismatch: DeliveryPartner model uses is_available (Boolean).
$dispatchPath = Join-Path $Project 'app\workers\dispatch.py'
$dispatch = Get-Content $dispatchPath -Raw
$dispatch = $dispatch.Replace('DeliveryPartner.availability == "available"', 'DeliveryPartner.is_available == True')
$dispatch = $dispatch.Replace('DeliveryPartner.availability == ''available''', 'DeliveryPartner.is_available == True')
Set-Content $dispatchPath $dispatch -Encoding utf8

# Expose the required POST status endpoint while retaining the existing PATCH endpoint.
$ordersPath = Join-Path $Project 'app\api\orders.py'
$orders = Get-Content $ordersPath -Raw
if ($orders -notmatch '@router\.post\("/\{order_id\}/status"\)') {
    $needle = '@router.patch("/{order_id}/status")'
    if ($orders.Contains($needle)) {
        $orders = $orders.Replace($needle, '@router.post("/{order_id}/status")' + "`r`n" + $needle)
        Set-Content $ordersPath $orders -Encoding utf8
    } else {
        throw 'Could not locate the existing PATCH status route. No further changes made.'
    }
}

# Make Celery load app/.env reliably regardless of the shell's working directory.
$celeryPath = Join-Path $Project 'app\celery_app.py'
$celery = Get-Content $celeryPath -Raw
$celery = $celery -replace 'load_dotenv\("app/\.env",\s*override=True\)', 'load_dotenv(os.path.join(os.path.dirname(__file__), ".env"), override=True)'
Set-Content $celeryPath $celery -Encoding utf8

Write-Host "`n=== Python syntax check ===" -ForegroundColor Cyan
python -m compileall -q app
if ($LASTEXITCODE -ne 0) { throw 'Python syntax check failed. Restore files from the backup folder.' }
Write-Host 'Python syntax: PASS' -ForegroundColor Green

Write-Host "`n=== Dispatch model-field check ===" -ForegroundColor Cyan
if ((Get-Content $dispatchPath -Raw) -match 'DeliveryPartner\.availability') {
    throw 'Old invalid DeliveryPartner.availability reference remains.'
}
if ((Get-Content $dispatchPath -Raw) -notmatch 'DeliveryPartner\.is_available') {
    throw 'Expected DeliveryPartner.is_available check was not found.'
}
Write-Host 'Dispatch field: PASS' -ForegroundColor Green

Write-Host "`n=== Required route check ===" -ForegroundColor Cyan
python -c "from app.main import app; paths={(m, r.path) for r in app.routes for m in getattr(r,'methods',set())}; required=[('POST','/api/orders/{order_id}/status'),('POST','/api/orders/'),('GET','/api/orders/{order_id}/track'),('POST','/api/riders/{rider_id}/location'),('POST','/api/riders/{rider_id}/offers/{offer_id}/accept')]; missing=[x for x in required if x not in paths]; print('Missing routes:', missing); raise SystemExit(1 if missing else 0)"
if ($LASTEXITCODE -ne 0) { throw 'One or more required routes are missing. Review the output above.' }
Write-Host 'Required routes: PASS' -ForegroundColor Green

Write-Host "`n=== Redis connectivity check ===" -ForegroundColor Cyan
python -c "from dotenv import load_dotenv; import os, redis; load_dotenv('app/.env', override=True); u=os.getenv('REDIS_URL'); assert u, 'REDIS_URL missing in app/.env'; print('Redis ping:', redis.from_url(u, socket_connect_timeout=8).ping())"
if ($LASTEXITCODE -ne 0) { Write-Warning 'Redis check failed. Verify app/.env REDIS_URL privately; do not paste credentials into chat.' }

Write-Host "`n=== Completed ===" -ForegroundColor Green
Write-Host 'Repairs and local checks completed. This does NOT prove full end-to-end behavior or cloud deployment.' -ForegroundColor Yellow
Write-Host 'Next: keep PostgreSQL and Redis available, then start API and worker in separate terminals:'
Write-Host '  python -m uvicorn app.main:app --reload'
Write-Host '  celery -A app.celery_app.celery_app worker --loglevel=INFO --pool=solo'
Write-Host 'Swagger: http://127.0.0.1:8000/docs'
