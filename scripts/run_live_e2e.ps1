$ErrorActionPreference = "Stop"
$root = "d:\Artha\ARTHA-Platform"
$e2eDir = Join-Path $root ".tmp_e2e"
if (Test-Path $e2eDir) { Remove-Item -Recurse -Force $e2eDir }
New-Item -ItemType Directory -Force -Path $e2eDir | Out-Null

$dbPath = (Join-Path $e2eDir "artha_e2e.db") -replace "\\", "/"
$evPath = Join-Path $e2eDir "evidence"
New-Item -ItemType Directory -Force -Path $evPath | Out-Null

$env:ARTHA_ENV = "development"
$env:ARTHA_DATABASE_URL = "sqlite:///$dbPath"
$env:ARTHA_EVIDENCE_DIR = $evPath
$env:ARTHA_JWT_SECRET_KEY = "E2E_LOCAL_TEST_SECRET_MIN_32_CHARACTERS_LONG"

$py = Join-Path $root "backend\.venv\Scripts\python.exe"
$backendDir = Join-Path $root "backend"
$webDir = Join-Path $root "apps\web"

$uvicornProc = $null
$nextProc = $null

try {
    Write-Host "[1/4] Applying Alembic migrations to isolated E2E SQLite DB..."
    Push-Location $backendDir
    & $py -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw "Alembic upgrade failed" }

    Write-Host "[2/4] Seeding synthetic E2E analyst & customer users..."
    & $py -c @"
from app.core.database import SessionLocal
from app.modules.artha_guard.security import hash_password
from app.models import User

db = SessionLocal()
for email, role, pw in [
    ('e2e_analyst@artha.local', 'analyst', 'ArthaE2E!Pass99'),
    ('e2e_customer@artha.local', 'customer', 'ArthaCust!Pass99'),
]:
    if not db.query(User).filter(User.email == email).first():
        db.add(User(
            email=email,
            display_name=f'E2E {role.title()}',
            password_hash=hash_password(pw),
            role=role,
            status='active',
        ))
db.commit()
db.close()
"@
    if ($LASTEXITCODE -ne 0) { throw "Seeding failed" }
    Pop-Location

    Write-Host "[3/4] Starting FastAPI (:8000) and Next.js (:3000)..."
    $uvicornProc = Start-Process -FilePath $py -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000" -WorkingDirectory $backendDir -PassThru -WindowStyle Hidden
    $nextProc = Start-Process -FilePath "cmd.exe" -ArgumentList "/c", "npm run start -- -p 3000 -H 127.0.0.1" -WorkingDirectory $webDir -PassThru -WindowStyle Hidden

    $ready = $false
    for ($i = 0; $i -lt 30; $i++) {
        try {
            $b = Invoke-WebRequest -Uri "http://127.0.0.1:8000/v1/health" -UseBasicParsing -TimeoutSec 2
            $w = Invoke-WebRequest -Uri "http://127.0.0.1:3000/login" -UseBasicParsing -TimeoutSec 2
            if ($b.StatusCode -eq 200 -and $w.StatusCode -eq 200) {
                $ready = $true
                break
            }
        } catch {}
        Start-Sleep -Seconds 1
    }
    if (-not $ready) { throw "Servers failed to become ready within 30s" }

    Write-Host "[4/4] Running Playwright live E2E suite..."
    Push-Location $webDir
    npx playwright test
    $pwExit = $LASTEXITCODE
    Pop-Location
    if ($pwExit -ne 0) { exit $pwExit }
}
finally {
    if ($uvicornProc -and -not $uvicornProc.HasExited) { Stop-Process -Id $uvicornProc.Id -Force -ErrorAction SilentlyContinue }
    if ($nextProc -and -not $nextProc.HasExited) { Stop-Process -Id $nextProc.Id -Force -ErrorAction SilentlyContinue }
    Get-NetTCPConnection -LocalPort 3000 -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
    if (Test-Path $e2eDir) { Remove-Item -Recurse -Force $e2eDir -ErrorAction SilentlyContinue }
}
