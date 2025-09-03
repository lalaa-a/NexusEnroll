$ErrorActionPreference = "SilentlyContinue"
Get-ChildItem ".\.pids\*.pid" | ForEach-Object {
  $pid = Get-Content $_.FullName
  if ($pid) {
    Write-Host "Stopping PID $pid ($($_.Name))"
    Stop-Process -Id $pid -Force
  }
}
Remove-Item -Recurse -Force ".\.pids"
Write-Host "Stopped all NexusEnroll processes."