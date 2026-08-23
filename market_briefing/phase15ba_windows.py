from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Phase15BAWindowsContext:
    date_kst: str
    report_dir: Path
    project_root: Path


@dataclass(frozen=True, slots=True)
class Phase15BAWindowsScripts:
    register: str
    status: str
    unregister: str
    prepare_wrapper: str
    restore_wrapper: str
    fetch_verify_wrapper: str
    failsafe_wrapper: str


@dataclass(frozen=True, slots=True)
class _TaskSpec:
    name: str
    at: str
    script: str
    description: str
    limit: str
    start_when_available: bool


def build_phase15ba_windows_scripts(
    context: Phase15BAWindowsContext,
) -> Phase15BAWindowsScripts:
    tasks = _task_specs(context.date_kst)
    return Phase15BAWindowsScripts(
        register=_register_script(context, tasks),
        status=_status_script(tasks),
        unregister=_unregister_script(tasks),
        prepare_wrapper=_checked_wrapper(
            context,
            title="16:10 prepare closing live LLM",
            children=(
                "gcloud_15ba_precheck.dry_run.ps1",
                "gcloud_15ba_prepare_closing_live_llm.operator_run.ps1",
            ),
        ),
        restore_wrapper=_checked_wrapper(
            context,
            title="16:35 restore closing defaults",
            children=("gcloud_15ba_restore_closing_defaults.operator_run.ps1",),
        ),
        fetch_verify_wrapper=_fetch_verify_wrapper(context),
        failsafe_wrapper=_checked_wrapper(
            context,
            title="17:05 restore failsafe",
            children=("gcloud_15ba_restore_closing_defaults.operator_run.ps1",),
        ),
    )


def _task_specs(date_kst: str) -> tuple[_TaskSpec, ...]:
    stamp = date_kst.replace("-", "")
    return (
        _TaskSpec(
            f"Phase15BA-{stamp}-1610-PrepareClosingLiveLlm",
            f"{date_kst} 16:10:00",
            "windows_task_15ba_1610_prepare.operator_run.ps1",
            "Prepare one closing scheduled live-LLM dry-run window.",
            "New-TimeSpan -Minutes 20",
            False,
        ),
        _TaskSpec(
            f"Phase15BA-{stamp}-1635-RestoreClosingDefaults",
            f"{date_kst} 16:35:00",
            "windows_task_15ba_1635_restore.operator_run.ps1",
            "Restore closing sample/budget2/dry-run defaults.",
            "New-TimeSpan -Minutes 20",
            True,
        ),
        _TaskSpec(
            f"Phase15BA-{stamp}-1640-FetchVerify",
            f"{date_kst} 16:40:00",
            "windows_task_15ba_1640_fetch_verify.dry_run.ps1",
            "Fetch and verify the scheduled closing dry-run manifests.",
            "New-TimeSpan -Hours 2",
            True,
        ),
        _TaskSpec(
            f"Phase15BA-{stamp}-1705-RestoreFailsafe",
            f"{date_kst} 17:05:00",
            "windows_task_15ba_1705_restore_failsafe.operator_run.ps1",
            "Repeat the closing safe-default restore as a failsafe.",
            "New-TimeSpan -Minutes 30",
            True,
        ),
    )


def _register_script(
    context: Phase15BAWindowsContext,
    tasks: tuple[_TaskSpec, ...],
) -> str:
    lines = [
        f"# Phase 15BA {context.date_kst} Windows task registration",
        "$ErrorActionPreference = 'Stop'",
        f"$Root = '{_ps(context.project_root)}'",
        f"$PhaseDir = '{_ps(context.report_dir)}'",
        "$TaskPath = '\\MarketSignalNoteV2\\'",
        "$UserId = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name",
        "$LocalTz = [System.TimeZoneInfo]::Local.Id",
        "if ($LocalTz -ne 'Korea Standard Time') { throw \"Expected Korea Standard Time, got $LocalTz\" }",
        _register_function(),
    ]
    for task in tasks:
        lines.append(_register_call(task))
    lines.extend(
        [
            "Get-ScheduledTask -TaskPath $TaskPath | Where-Object { $_.TaskName -like 'Phase15BA-*' } | Sort-Object TaskName | Select-Object TaskName,State,TaskPath",
            "",
        ]
    )
    return "\n\n".join(lines)


def _register_function() -> str:
    return """function Register-Phase15BATask {
  param([string]$Name,[datetime]$At,[string]$ScriptPath,[string]$Description,[timespan]$ExecutionTimeLimit,[bool]$StartWhenAvailable)
  if (-not (Test-Path -LiteralPath $ScriptPath)) { throw "Missing script: $ScriptPath" }
  if ($At -le (Get-Date)) { throw "Refusing past task: $Name" }
  $Existing = Get-ScheduledTask -TaskPath $TaskPath -TaskName $Name -ErrorAction SilentlyContinue
  if ($Existing) { throw "Task already exists: $Name" }
  $Action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$ScriptPath`"" -WorkingDirectory $Root
  $Trigger = New-ScheduledTaskTrigger -Once -At $At
  $SettingsArgs = @{AllowStartIfOnBatteries=$true;DontStopIfGoingOnBatteries=$true;ExecutionTimeLimit=$ExecutionTimeLimit;MultipleInstances='IgnoreNew';WakeToRun=$true}
  if ($StartWhenAvailable) { $SettingsArgs.StartWhenAvailable = $true }
  $Settings = New-ScheduledTaskSettingsSet @SettingsArgs
  $Principal = New-ScheduledTaskPrincipal -UserId $UserId -LogonType Interactive -RunLevel Limited
  Register-ScheduledTask -TaskPath $TaskPath -TaskName $Name -Action $Action -Trigger $Trigger -Settings $Settings -Principal $Principal -Description $Description | Out-Null
}"""


def _register_call(task: _TaskSpec) -> str:
    available = "$true" if task.start_when_available else "$false"
    return (
        "Register-Phase15BATask `\n"
        f"  -Name '{task.name}' `\n"
        f"  -At ([datetime]'{task.at}') `\n"
        f"  -ScriptPath (Join-Path $PhaseDir '{task.script}') `\n"
        f"  -Description '{task.description}' `\n"
        f"  -ExecutionTimeLimit ({task.limit}) `\n"
        f"  -StartWhenAvailable {available}"
    )


def _status_script(tasks: tuple[_TaskSpec, ...]) -> str:
    names = ",".join(f"'{task.name}'" for task in tasks)
    return f"""$ErrorActionPreference = 'Stop'
$TaskPath = '\\MarketSignalNoteV2\\'
$Names = @({names})
$Rows = foreach ($Name in $Names) {{
  $Task = Get-ScheduledTask -TaskPath $TaskPath -TaskName $Name -ErrorAction SilentlyContinue
  if ($null -eq $Task) {{
    [PSCustomObject]@{{TaskName=$Name;Status='NOT_REGISTERED';State=$null;NextRunTime=$null;LastRunTime=$null;LastTaskResult=$null}}
    continue
  }}
  $Info = Get-ScheduledTaskInfo -TaskPath $TaskPath -TaskName $Name
  [PSCustomObject]@{{TaskName=$Name;Status='REGISTERED';State=$Task.State;NextRunTime=$Info.NextRunTime;LastRunTime=$Info.LastRunTime;LastTaskResult=$Info.LastTaskResult}}
}}
$Rows | Format-Table -AutoSize
"""


def _unregister_script(tasks: tuple[_TaskSpec, ...]) -> str:
    names = ",".join(f"'{task.name}'" for task in tasks)
    return f"""$ErrorActionPreference = 'Stop'
$TaskPath = '\\MarketSignalNoteV2\\'
$Names = @({names})
foreach ($Name in $Names) {{
  $Task = Get-ScheduledTask -TaskPath $TaskPath -TaskName $Name -ErrorAction SilentlyContinue
  if ($Task) {{ Unregister-ScheduledTask -TaskPath $TaskPath -TaskName $Name -Confirm:$false }}
}}
"""


def _checked_wrapper(
    context: Phase15BAWindowsContext,
    *,
    title: str,
    children: tuple[str, ...],
) -> str:
    calls = "\n".join(
        f"  Invoke-CheckedScript -ScriptPath (Join-Path $PhaseDir '{child}')"
        for child in children
    )
    return _wrapper_header(context, title) + f"""
function Invoke-CheckedScript {{
  param([string]$ScriptPath)
  powershell -NoProfile -ExecutionPolicy Bypass -File $ScriptPath
  $ExitCode = $LASTEXITCODE
  if ($ExitCode -ne 0) {{ throw "$ScriptPath failed with exit code $ExitCode" }}
}}
try {{
  Set-Location $Root
{calls}
}} finally {{
  Stop-Transcript | Out-Null
}}
"""


def _fetch_verify_wrapper(context: Phase15BAWindowsContext) -> str:
    return _wrapper_header(context, "16:40 fetch and verify") + """
$FetchExit = 0
$VerifyExit = 0
try {
  Set-Location $Root
  powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PhaseDir 'gcloud_15ba_manifest_fetch.dry_run.ps1')
  $FetchExit = $LASTEXITCODE
  if ($FetchExit -eq 0) {
    python -m market_briefing phase15ba-scheduled-closing-verification --phase15ba-report (Join-Path $PhaseDir 'phase15ba_scheduled_closing_plan.json') --manifest-dir (Join-Path $PhaseDir 'downloaded_manifests') --output-dir 'outputs\\phase15ba_scheduled_closing' --strict-after-window
    $VerifyExit = $LASTEXITCODE
  }
} finally {
  Stop-Transcript | Out-Null
}
if ($FetchExit -ne 0 -or $VerifyExit -ne 0) { exit 1 }
exit 0
"""


def _wrapper_header(context: Phase15BAWindowsContext, title: str) -> str:
    safe_title = title.replace(" ", "_").replace(":", "")
    return f"""# Phase 15BA {context.date_kst}: {title}
$ErrorActionPreference = 'Stop'
$Root = '{_ps(context.project_root)}'
$PhaseDir = '{_ps(context.report_dir)}'
$LogDir = Join-Path $PhaseDir 'scheduled_task_logs'
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$Stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$LogPath = Join-Path $LogDir ('{safe_title}_{{0}}.log' -f $Stamp)
Start-Transcript -Path $LogPath -Append | Out-Null
"""


def _ps(value: Path | str) -> str:
    return str(value.resolve() if isinstance(value, Path) else value).replace("'", "''")
