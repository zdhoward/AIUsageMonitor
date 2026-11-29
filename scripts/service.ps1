<#
.SYNOPSIS
  Manage the aimon monitoring service.
.EXAMPLE
  .\scripts\service.ps1 start       # start in the background (no console window)
  .\scripts\service.ps1 stop
  .\scripts\service.ps1 restart
  .\scripts\service.ps1 status      # health JSON from http://127.0.0.1:8797/healthz
  .\scripts\service.ps1 install     # start automatically at logon (per-user scheduled task)
  .\scripts\service.ps1 uninstall   # remove the logon task
#>
param([ValidateSet('start', 'stop', 'restart', 'status', 'install', 'uninstall')][string]$Action = 'status')
$ErrorActionPreference = 'Stop'
$serviceDir = Resolve-Path "$PSScriptRoot\..\service"
$taskName = 'AI Usage Monitor (aimon)'

function Find-Pythonw {
  $py = (Get-Command python -ErrorAction Stop).Source
  $pyw = Join-Path (Split-Path $py) 'pythonw.exe'
  if (Test-Path $pyw) { return $pyw }
  return $py
}

function Get-AimonProcess {
  Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" |
    Where-Object { $_.CommandLine -match '\s-m\s+aimon(?:\s|$)' }
}

function Get-AimonTask {
  Get-ScheduledTask | Where-Object { $_.TaskPath -eq '\' -and $_.TaskName -eq $taskName }
}

function Start-Aimon {
  $task = Get-AimonTask
  if ($task) {
    if ($task.State -eq 'Running') { Write-Host 'aimon task already running'; return }
    if (Get-AimonProcess) {
      if ((Get-AimonTask).State -eq 'Running') { Write-Host 'aimon task already running'; return }
      throw 'An aimon process is already running outside the task. Stop that instance before starting the task.'
    }
    if ($task.State -eq 'Disabled') { Enable-ScheduledTask -InputObject $task | Out-Null }
    Start-ScheduledTask -TaskPath '\' -TaskName $taskName
    Write-Host 'aimon task started; logs in logs\aimon.log'
    return
  }

  if (Get-AimonProcess) { Write-Host 'aimon already running'; return }
  Start-Process -FilePath (Find-Pythonw) -ArgumentList '-m', 'aimon' -WorkingDirectory $serviceDir -WindowStyle Hidden
  Write-Host 'aimon started; logs in logs\aimon.log'
}

function Stop-Aimon {
  $task = Get-AimonTask
  if ($task) {
    if ($task.State -ne 'Disabled') { Disable-ScheduledTask -InputObject $task | Out-Null }
    Stop-ScheduledTask -TaskPath '\' -TaskName $taskName
    $deadline = (Get-Date).AddSeconds(10)
    while (Get-AimonProcess) {
      if ((Get-Date) -ge $deadline) { throw 'An aimon process is still running after stopping the scheduled task.' }
      Start-Sleep -Milliseconds 250
    }
    Write-Host 'aimon task stopped and disabled until Start'
    return
  }

  $procs = @(Get-AimonProcess)
  foreach ($p in $procs) { Stop-Process -Id $p.ProcessId -Force -Confirm:$false }
  Write-Host "stopped $($procs.Count) aimon process(es)"
}

switch ($Action) {
  'start' { Start-Aimon }
  'stop' { Stop-Aimon }
  'restart' { Stop-Aimon; Start-Sleep -Seconds 1; Start-Aimon }
  'status' {
    try { Invoke-RestMethod http://127.0.0.1:8797/healthz -TimeoutSec 3 | ConvertTo-Json -Depth 4 }
    catch { Write-Host 'aimon not reachable on 127.0.0.1:8797' }
  }
  'install' {
    $taskAction = New-ScheduledTaskAction -Execute (Find-Pythonw) -Argument '-m aimon' -WorkingDirectory $serviceDir
    $logon = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
    # Watchdog: RestartCount only covers launch failures, so a process killed from outside stays down.
    # This trigger re-runs the task every 5 minutes; IgnoreNew skips it while the service is running.
    # With the task installed, Start uses it and Stop disables it until the next Start.
    $watchdog = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5)
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
      -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) `
      -MultipleInstances IgnoreNew -StartWhenAvailable
    Register-ScheduledTask -TaskName $taskName -Action $taskAction -Trigger @($logon, $watchdog) -Settings $settings `
      -Description 'Local AI usage monitor feeding the ESP32 display (<local-path>)' -Force | Out-Null
    Write-Host "registered logon task '$taskName'"
  }
  'uninstall' {
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
    Write-Host "removed logon task '$taskName'"
  }
}
