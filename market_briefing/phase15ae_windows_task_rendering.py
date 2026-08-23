from __future__ import annotations

from pathlib import Path


def render_checked_wrapper(
    *,
    root: Path,
    phase_dir_relative: str,
    date_kst: str,
    title: str,
    log_prefix: str,
    child_script: str,
    live_window: bool,
) -> str:
    guard = _live_window_guard(date_kst) if live_window else ""
    guard_call = "  Assert-Phase15AELiveWindow\n" if live_window else ""
    return f"""# Phase 15AE {date_kst} Windows scheduled task wrapper: {title}
$ErrorActionPreference = 'Stop'

$Root = '{_ps(root)}'
$PhaseDir = Join-Path $Root '{_ps(phase_dir_relative)}'
$LogDir = Join-Path $PhaseDir 'scheduled_task_logs'
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

$Stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$LogPath = Join-Path $LogDir "{log_prefix}_$Stamp.log"
Start-Transcript -Path $LogPath -Append | Out-Null

{guard}function Invoke-CheckedScript {{
  param([string]$ScriptPath)
  powershell -NoProfile -ExecutionPolicy Bypass -File $ScriptPath
  $exitCode = $LASTEXITCODE
  if ($exitCode -ne 0) {{
    throw "$ScriptPath failed with exit code $exitCode"
  }}
}}

try {{
  Set-Location $Root
  Write-Output "Phase 15AE {title} started at $(Get-Date -Format o)"
{guard_call}  Invoke-CheckedScript -ScriptPath (Join-Path $PhaseDir '{child_script}')
  Write-Output "Phase 15AE {title} completed at $(Get-Date -Format o)"
}} finally {{
  Stop-Transcript | Out-Null
}}
"""


def render_fetch_verify_restore_wrapper(
    *,
    root: Path,
    phase_dir_relative: str,
    date_kst: str,
) -> str:
    return f"""# Phase 15AE {date_kst} Windows scheduled task wrapper: 16:35 fetch, verify, and restore
$ErrorActionPreference = 'Continue'

$Root = '{_ps(root)}'
$PhaseDir = Join-Path $Root '{_ps(phase_dir_relative)}'
$LogDir = Join-Path $PhaseDir 'scheduled_task_logs'
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

$Stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$LogPath = Join-Path $LogDir "1635_fetch_verify_restore_$Stamp.log"
Start-Transcript -Path $LogPath -Append | Out-Null

$fetchExit = 0
$verifyExit = 0
$restoreExit = 0

try {{
  Set-Location $Root
  Write-Output "Phase 15AE fetch/verify/restore started at $(Get-Date -Format o)"

  powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PhaseDir 'gcloud_15ae_manifest_fetch.dry_run.ps1')
  $fetchExit = $LASTEXITCODE
  if ($fetchExit -ne 0) {{
    Write-Output "Manifest fetch failed with exit code $fetchExit. Restore will still run."
  }}

  python -m market_briefing phase15ae-limited-live-rollout-verification `
    --phase15ae-report (Join-Path $PhaseDir 'phase15ae_limited_live_rollout_plan.json') `
    --manifest-dir (Join-Path $PhaseDir 'downloaded_manifests') `
    --output-dir 'outputs\\phase15ae_limited_live_rollout' `
    --strict-after-rollout
  $verifyExit = $LASTEXITCODE
  if ($verifyExit -ne 0) {{
    Write-Output "Verification failed with exit code $verifyExit. Restore will still run."
  }}
}} finally {{
  Write-Output "Phase 15AE restore started at $(Get-Date -Format o)"
  powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PhaseDir 'gcloud_15ae_restore_dry_run.operator_run.ps1')
  $restoreExit = $LASTEXITCODE
  Write-Output "Phase 15AE restore finished with exit code $restoreExit at $(Get-Date -Format o)"
  Stop-Transcript | Out-Null
}}

if ($fetchExit -ne 0 -or $verifyExit -ne 0 -or $restoreExit -ne 0) {{
  exit 1
}}
exit 0
"""


def _live_window_guard(date_kst: str) -> str:
    return f"""function Assert-Phase15AELiveWindow {{
  $now = Get-Date
  $notBefore = [datetime]'{date_kst} 10:25:00'
  $notAfter = [datetime]'{date_kst} 10:34:59'
  if ($now -lt $notBefore -or $now -gt $notAfter) {{
    throw "Refusing late or early live isolation. now=$($now.ToString('o')) allowed=$($notBefore.ToString('o'))..$($notAfter.ToString('o'))"
  }}
}}

"""


def _ps(value: Path | str) -> str:
    return str(value).replace("'", "''")
