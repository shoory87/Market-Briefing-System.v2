from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Phase15BBTaskScriptContext:
    date_kst: str
    project_id: str
    region: str
    service_account: str
    queue_name: str
    task_id: str


@dataclass(frozen=True, slots=True)
class Phase15BBTaskScripts:
    setup: str
    isolate_scheduler: str
    schedule_one_shot: str
    status: str
    cleanup: str


def build_phase15bb_task_scripts(
    context: Phase15BBTaskScriptContext,
) -> Phase15BBTaskScripts:
    return Phase15BBTaskScripts(
        setup=_setup_script(context),
        isolate_scheduler=_isolate_scheduler_script(context),
        schedule_one_shot=_schedule_one_shot_script(context),
        status=_status_script(context),
        cleanup=_cleanup_script(context),
    )


def _header(title: str, context: Phase15BBTaskScriptContext) -> list[str]:
    return [
        "$ErrorActionPreference = 'Stop'",
        "Set-StrictMode -Version Latest",
        f"# {title}",
        f"$Project = '{context.project_id}'",
        f"$Region = '{context.region}'",
        "$JobName = 'market-briefing-closing-briefing'",
        "$SchedulerJob = 'scheduler-market-briefing-closing-briefing'",
        "",
    ]


def _setup_script(context: Phase15BBTaskScriptContext) -> str:
    lines = _header("Phase 15BB operator-approved Cloud Tasks setup", context)
    lines.extend(
        [
            f"$Queue = '{context.queue_name}'",
            f"$ServiceAccount = '{context.service_account}'",
            "gcloud services enable cloudtasks.googleapis.com --project $Project --quiet",
            "if ($LASTEXITCODE -ne 0) { throw 'Cloud Tasks API enablement failed' }",
            "gcloud iam service-accounts describe $ServiceAccount --project $Project --format='value(email)' | Out-Null",
            "if ($LASTEXITCODE -ne 0) { throw 'Phase 15BB service account is missing' }",
            "$ErrorActionPreference = 'Continue'",
            "$null = gcloud tasks queues describe $Queue --location $Region --project $Project --format=json 2>$null",
            "$QueueDescribeExit = $LASTEXITCODE",
            "$ErrorActionPreference = 'Stop'",
            "if ($QueueDescribeExit -ne 0) {",
            "  gcloud tasks queues create $Queue --location $Region --project $Project --max-attempts=1 --quiet",
            "  if ($LASTEXITCODE -ne 0) { throw 'Cloud Tasks queue creation failed' }",
            "}",
            "gcloud run jobs add-iam-policy-binding $JobName --region $Region --project $Project --member \"serviceAccount:$ServiceAccount\" --role roles/run.developer --quiet",
            "if ($LASTEXITCODE -ne 0) { throw 'Job-scoped override permission grant failed' }",
            "Write-Output 'Phase 15BB Cloud Tasks setup completed'",
            "",
        ]
    )
    return "\n".join(lines)


def _isolate_scheduler_script(context: Phase15BBTaskScriptContext) -> str:
    lines = _header("Phase 15BB operator-approved closing Scheduler isolation", context)
    lines.extend(
        [
            "$State = gcloud scheduler jobs describe $SchedulerJob --location $Region --project $Project --format='value(state)'",
            "if ($LASTEXITCODE -ne 0) { throw 'Closing Scheduler describe failed' }",
            "if ($State.Trim() -ne 'ENABLED') { throw \"Closing Scheduler must be ENABLED before isolation: $State\" }",
            "gcloud scheduler jobs pause $SchedulerJob --location $Region --project $Project --quiet",
            "if ($LASTEXITCODE -ne 0) { throw 'Closing Scheduler pause failed' }",
            "Write-Output 'Phase 15BB closing Scheduler isolated; other Schedulers were unchanged'",
            "",
        ]
    )
    return "\n".join(lines)


def _schedule_one_shot_script(context: Phase15BBTaskScriptContext) -> str:
    lines = _header("Phase 15BB operator-approved one-shot task scheduling", context)
    lines.extend(
        [
            f"$Queue = '{context.queue_name}'",
            f"$TaskId = '{context.task_id}'",
            f"$ServiceAccount = '{context.service_account}'",
            f"$ScheduleTime = [DateTimeOffset]::Parse('{context.date_kst}T16:20:00+09:00')",
            "$Now = [DateTimeOffset]::Now",
            "if ($ScheduleTime -le $Now) { throw 'Refusing to create a past or immediate Phase 15BB task' }",
            "$SchedulerState = gcloud scheduler jobs describe $SchedulerJob --location $Region --project $Project --format='value(state)'",
            "if ($LASTEXITCODE -ne 0) { throw 'Closing Scheduler describe failed' }",
            "if ($SchedulerState.Trim() -ne 'PAUSED') { throw 'Closing Scheduler must be PAUSED before one-shot task creation' }",
            "$BodyPath = Join-Path $PSScriptRoot 'cloud_run_override_request.json'",
            "if (-not (Test-Path -LiteralPath $BodyPath)) { throw 'Cloud Run override body is missing' }",
            "$ErrorActionPreference = 'Continue'",
            "$null = gcloud tasks describe $TaskId --queue $Queue --location $Region --project $Project --format=json 2>$null",
            "$TaskDescribeExit = $LASTEXITCODE",
            "$ErrorActionPreference = 'Stop'",
            "if ($TaskDescribeExit -eq 0) { throw 'Phase 15BB task already exists; overwrite is forbidden' }",
            "$Url = \"https://run.googleapis.com/v2/projects/$Project/locations/$Region/jobs/$JobName`:run\"",
            "gcloud tasks create-http-task $TaskId --queue=$Queue --location=$Region --project=$Project --url=$Url --method=POST --schedule-time=$($ScheduleTime.ToString('o')) --header=Content-Type:application/json --body-file=$BodyPath --oauth-service-account-email=$ServiceAccount --oauth-token-scope=https://www.googleapis.com/auth/cloud-platform --quiet",
            "if ($LASTEXITCODE -ne 0) { throw 'Phase 15BB one-shot task creation failed' }",
            "Write-Output \"Phase 15BB one-shot task scheduled: $TaskId at $ScheduleTime\"",
            "Write-Output 'No Cloud Run execution was started by this operator command.'",
            "",
        ]
    )
    return "\n".join(lines)


def _status_script(context: Phase15BBTaskScriptContext) -> str:
    lines = _header("Phase 15BB read-only task and runtime status", context)
    lines.extend(
        [
            f"$Queue = '{context.queue_name}'",
            f"$TaskId = '{context.task_id}'",
            "gcloud scheduler jobs describe $SchedulerJob --location $Region --project $Project --format='yaml(name,state,schedule,timeZone,lastAttemptTime)'",
            "if ($LASTEXITCODE -ne 0) { throw 'Closing Scheduler status lookup failed' }",
            "$ErrorActionPreference = 'Continue'",
            "gcloud tasks describe $TaskId --queue $Queue --location $Region --project $Project --format='yaml(name,scheduleTime,dispatchCount,responseCount,view)' 2>$null",
            "$TaskStatusExit = $LASTEXITCODE",
            "$ErrorActionPreference = 'Stop'",
            "if ($TaskStatusExit -ne 0) { Write-Output 'Task absent: it may not be registered or may have completed successfully.' }",
            "gcloud run jobs executions list --job $JobName --region $Region --project $Project --limit 5 --format='table(name.basename(),createTime,completionTime,succeededCount,failedCount)'",
            "if ($LASTEXITCODE -ne 0) { throw 'Closing execution status lookup failed' }",
            "Write-Output 'Phase 15BB status inspection completed'",
            "",
        ]
    )
    return "\n".join(lines)


def _cleanup_script(context: Phase15BBTaskScriptContext) -> str:
    lines = _header("Phase 15BB operator-approved runtime and IAM cleanup", context)
    lines.extend(
        [
            f"$ServiceAccount = '{context.service_account}'",
            f"$Queue = '{context.queue_name}'",
            f"$TaskId = '{context.task_id}'",
            "$CleanupErrors = @()",
            "try {",
            "  $ErrorActionPreference = 'Continue'",
            "  $null = gcloud tasks describe $TaskId --queue $Queue --location $Region --project $Project --format=json 2>$null",
            "  $TaskDescribeExit = $LASTEXITCODE",
            "  $ErrorActionPreference = 'Stop'",
            "  if ($TaskDescribeExit -eq 0) {",
            "    gcloud tasks delete $TaskId --queue $Queue --location $Region --project $Project --quiet",
            "    if ($LASTEXITCODE -ne 0) { throw 'Remaining one-shot task deletion failed' }",
            "  }",
            "} catch {",
            "  $ErrorActionPreference = 'Stop'",
            "  $CleanupErrors += $_.Exception.Message",
            "}",
            "try {",
            "  $SchedulerState = gcloud scheduler jobs describe $SchedulerJob --location $Region --project $Project --format='value(state)'",
            "  if ($LASTEXITCODE -ne 0) { throw 'Closing Scheduler describe failed' }",
            "  if ($SchedulerState.Trim() -eq 'PAUSED') {",
            "    gcloud scheduler jobs resume $SchedulerJob --location $Region --project $Project --quiet",
            "    if ($LASTEXITCODE -ne 0) { throw 'Closing Scheduler resume failed' }",
            "  }",
            "} catch {",
            "  $CleanupErrors += $_.Exception.Message",
            "}",
            "try {",
            "  $Policy = gcloud run jobs get-iam-policy $JobName --region $Region --project $Project --format=json | ConvertFrom-Json",
            "  if ($LASTEXITCODE -ne 0) { throw 'Closing Job IAM lookup failed' }",
            "  $Member = \"serviceAccount:$ServiceAccount\"",
            "  $HasBinding = $false",
            "  foreach ($Binding in $Policy.bindings) { if ($Binding.role -eq 'roles/run.developer' -and $Binding.members -contains $Member) { $HasBinding = $true } }",
            "  if ($HasBinding) {",
            "    gcloud run jobs remove-iam-policy-binding $JobName --region $Region --project $Project --member $Member --role roles/run.developer --quiet",
            "    if ($LASTEXITCODE -ne 0) { throw 'Phase 15BB IAM cleanup failed' }",
            "  }",
            "} catch {",
            "  $CleanupErrors += $_.Exception.Message",
            "}",
            "if ($CleanupErrors.Count -gt 0) { throw ('Phase 15BB cleanup failed: ' + ($CleanupErrors -join '; ')) }",
            "Write-Output 'Phase 15BB task removed, closing Scheduler resumed, and override permission removed'",
            "",
        ]
    )
    return "\n".join(lines)
