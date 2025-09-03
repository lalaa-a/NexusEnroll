$ErrorActionPreference = "Stop"
function Run-Service($svc, $port) {
  Write-Host "==> Starting $svc on :$port"
  Push-Location "services\$svc"
  python -m venv .venv
  .\.venv\Scripts\python -m pip install --upgrade pip
  .\.venv\Scripts\pip install -r requirements.txt
  $env:NE_STUDENT_URL = "http://127.0.0.1:8004"
  $env:NE_DEPT_URL    = "http://127.0.0.1:8002"
  $env:NE_CATALOG_URL = "http://127.0.0.1:8003"
  $env:NE_ENROLL_URL  = "http://127.0.0.1:8006"
  $env:NE_NOTIFY_URL  = "http://127.0.0.1:8007"
  $p = Start-Process -FilePath .\.venv\Scripts\python `
        -ArgumentList "-m","uvicorn","main:app","--host","0.0.0.0","--port",$port `
        -PassThru -WindowStyle Minimized
  Pop-Location
  if (!(Test-Path ".\.pids")) { New-Item -ItemType Directory ".\.pids" | Out-Null }
  "$($p.Id)" | Out-File ".\.pids\$svc.pid" -Encoding ascii
}

if (!(Test-Path ".\.pids")) { New-Item -ItemType Directory ".\.pids" | Out-Null }

Run-Service "auth_service"         8001
Run-Service "department_service"   8002
Run-Service "catalog_service"      8003
Run-Service "student_service"      8004
Run-Service "instructor_service"   8005
Run-Service "enrollment_service"   8006
Run-Service "notification_service" 8007
Run-Service "reports_service"      8008

Write-Host "==> Serving frontend on :8080"
Push-Location "frontend"
$p = Start-Process -FilePath python -ArgumentList "-m","http.server","8080" -PassThru -WindowStyle Minimized
Pop-Location
"$($p.Id)" | Out-File ".\.pids\frontend.pid" -Encoding ascii

Write-Host "`nAll services launching. Open http://127.0.0.1:8080`nTo stop: .\stop-all.ps1"