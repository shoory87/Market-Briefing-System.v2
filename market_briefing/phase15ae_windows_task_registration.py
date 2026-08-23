from __future__ import annotations

from pathlib import Path


def render_register_script(
    *,
    root: Path,
    phase_dir_relative: str,
    date_kst: str,
    stamp: str,
) -> str:
    isolate, monitoring, fetch_restore, restore = task_names(stamp)
    return "\n".join(
        [
            f"# Phase 15AE {date_kst} Windows Task Scheduler registration",
            "# This registers local Windows tasks. It does not call GCP or Telegram now.",
            "$ErrorActionPreference = 'Stop'",
            "",
            f"$Root = '{_ps(root)}'",
            f"$PhaseDir = Join-Path $Root '{_ps(phase_dir_relative)}'",
            "$TaskPath = '\\MarketSignalNoteV2\\'",
            "$UserId = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name",
            "",
            "$localTz = [System.TimeZoneInfo]::Local.Id",
            "if ($localTz -ne 'Korea Standard Time' -and $env:PHASE15AE_ALLOW_NON_KST_LOCAL_TIME -ne '1') {",
            '  throw "Local Windows timezone is \'$localTz\'. Expected \'Korea Standard Time\' for KST schedule. Set PHASE15AE_ALLOW_NON_KST_LOCAL_TIME=1 only if you intentionally accept local-time scheduling."',
            "}",
            "",
            _register_function(),
            "",
            _register_call(
                name=isolate,
                at=f"{date_kst} 10:30:00",
                script="windows_task_15ae_1030_isolate.operator_run.ps1",
                description="MarketSignalNote V2 Phase 15AE: isolate 3 target scheduled jobs and enable Telegram live/budget 8 with confirm-live-send args.",
                limit="New-TimeSpan -Minutes 20",
                start_when_available=False,
            ),
            "",
            _register_call(
                name=monitoring,
                at=f"{date_kst} 10:35:00",
                script="windows_task_15ae_1035_monitoring.dry_run.ps1",
                description="MarketSignalNote V2 Phase 15AE: verify target live/budget 8, confirm-live-send args, and non-target paused before first window.",
                limit="New-TimeSpan -Minutes 20",
                start_when_available=True,
            ),
            "",
            _register_call(
                name=fetch_restore,
                at=f"{date_kst} 16:35:00",
                script="windows_task_15ae_1635_fetch_verify_restore.operator_run.ps1",
                description="MarketSignalNote V2 Phase 15AE: fetch manifests, verify rollout, and restore dry-run defaults.",
                limit="New-TimeSpan -Hours 2",
                start_when_available=True,
            ),
            "",
            _register_call(
                name=restore,
                at=f"{date_kst} 17:05:00",
                script="windows_task_15ae_1705_restore_failsafe.operator_run.ps1",
                description="MarketSignalNote V2 Phase 15AE: restore dry-run defaults failsafe.",
                limit="New-TimeSpan -Minutes 30",
                start_when_available=True,
            ),
            "",
            "Get-ScheduledTask -TaskPath $TaskPath |",
            f"  Where-Object {{ $_.TaskName -like 'Phase15AE-{stamp}-*' }} |",
            "  Sort-Object TaskName |",
            "  Select-Object TaskName, State, TaskPath",
            "",
        ]
    )


def render_status_script(*, date_stamp: str) -> str:
    return f"""# Phase 15AE {date_stamp} Windows Task Scheduler status
$ErrorActionPreference = 'Stop'

$TaskPath = '\\MarketSignalNoteV2\\'
Get-ScheduledTask -TaskPath $TaskPath |
  Where-Object {{ $_.TaskName -like 'Phase15AE-{date_stamp}-*' }} |
  Sort-Object TaskName |
  ForEach-Object {{
    $Info = Get-ScheduledTaskInfo -TaskPath $_.TaskPath -TaskName $_.TaskName
    [PSCustomObject]@{{
      TaskName = $_.TaskName
      State = $_.State
      NextRunTime = $Info.NextRunTime
      LastRunTime = $Info.LastRunTime
      LastTaskResult = $Info.LastTaskResult
      NumberOfMissedRuns = $Info.NumberOfMissedRuns
    }}
  }} |
  Format-Table -AutoSize
"""


def render_unregister_script(*, date_stamp: str) -> str:
    task_lines = ",\n  ".join(f"'{name}'" for name in task_names(date_stamp))
    return f"""# Phase 15AE {date_stamp} Windows Task Scheduler cleanup
$ErrorActionPreference = 'Stop'

$TaskPath = '\\MarketSignalNoteV2\\'
$Tasks = @(
  {task_lines}
)

foreach ($TaskName in $Tasks) {{
  $Existing = Get-ScheduledTask -TaskPath $TaskPath -TaskName $TaskName -ErrorAction SilentlyContinue
  if ($Existing) {{
    Unregister-ScheduledTask -TaskPath $TaskPath -TaskName $TaskName -Confirm:$false
    Write-Output "Unregistered $TaskName"
  }}
}}
"""


def task_names(date_stamp: str) -> tuple[str, str, str, str]:
    return (
        f"Phase15AE-{date_stamp}-1030-IsolateTargetsLive",
        f"Phase15AE-{date_stamp}-1035-MonitoringGuard",
        f"Phase15AE-{date_stamp}-1635-FetchVerifyRestore",
        f"Phase15AE-{date_stamp}-1705-RestoreFailsafe",
    )


def _ps(value: Path | str) -> str:
    return str(value).replace("'", "''")


def _register_function() -> str:
    return """function Register-Phase15Task {
  param(
    [string]$Name,
    [datetime]$At,
    [string]$ScriptPath,
    [string]$Description,
    [timespan]$ExecutionTimeLimit,
    [bool]$StartWhenAvailable = $true
  )

  if (-not (Test-Path -LiteralPath $ScriptPath)) {
    throw "Missing script: $ScriptPath"
  }
  if ($At -le (Get-Date)) {
    throw "Refusing to register past task $Name at $At"
  }

  $Action = New-ScheduledTaskAction `
    -Execute 'powershell.exe' `
    -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$ScriptPath`"" `
    -WorkingDirectory $Root
  $Trigger = New-ScheduledTaskTrigger -Once -At $At
  $SettingsArgs = @{
    AllowStartIfOnBatteries = $true
    DontStopIfGoingOnBatteries = $true
    ExecutionTimeLimit = $ExecutionTimeLimit
    MultipleInstances = 'IgnoreNew'
    WakeToRun = $true
  }
  if ($StartWhenAvailable) {
    $SettingsArgs.StartWhenAvailable = $true
  }
  $Settings = New-ScheduledTaskSettingsSet @SettingsArgs
  $Principal = New-ScheduledTaskPrincipal `
    -UserId $UserId `
    -LogonType Interactive `
    -RunLevel Limited

  $Existing = Get-ScheduledTask -TaskPath $TaskPath -TaskName $Name -ErrorAction SilentlyContinue
  if ($Existing) {
    Unregister-ScheduledTask -TaskPath $TaskPath -TaskName $Name -Confirm:$false
  }

  Register-ScheduledTask `
    -TaskPath $TaskPath `
    -TaskName $Name `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Principal $Principal `
    -Description $Description | Out-Null
}"""


def _register_call(
    *,
    name: str,
    at: str,
    script: str,
    description: str,
    limit: str,
    start_when_available: bool,
) -> str:
    available = "$true" if start_when_available else "$false"
    return "\n".join(
        [
            "Register-Phase15Task `",
            f"  -Name '{name}' `",
            f"  -At ([datetime]'{at}') `",
            f"  -ScriptPath (Join-Path $PhaseDir '{script}') `",
            f"  -Description '{description}' `",
            f"  -ExecutionTimeLimit ({limit}) `",
            f"  -StartWhenAvailable {available}",
        ]
    )
