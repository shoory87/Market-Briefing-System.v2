[CmdletBinding()]
param(
    [switch]$ConfirmVerification
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$Project = 'marketsignalnote-v2'
$Region = 'asia-northeast3'
$Service = 'subscriber-core'
$SchedulerJob = 'scheduler-subscriber-freshness'
$SchedulerServiceAccount = "subscriber-scheduler@$Project.iam.gserviceaccount.com"
$FreshnessPrefix = 'subscriber_freshness_idempotency'
$IdempotencyKey = 'subscriber-freshness-20260818-0805-pilot-r1'
$StorageRole = 'roles/storage.objectUser'
$StorageConditionTitle = 'subscriberFreshnessPilot20260818'
$ExpectedRoute = '/core/ops/publication-freshness/scheduled'
$ReportPath = Join-Path $PSScriptRoot 'subscriber-freshness-pilot-verification-20260818.json'
$PollAttempts = 24
$PollSeconds = 10
$RequiredStableSamples = 3

# This gate intentionally precedes every gcloud invocation. The script is tied
# to the one approved pilot date and cannot be reused for a later window.
if (-not $ConfirmVerification) {
    Write-Error 'Verification was not confirmed; no cloud commands were run.'
    exit 2
}

$KoreaTimeZone = [System.TimeZoneInfo]::FindSystemTimeZoneById('Korea Standard Time')
$NowKst = [System.TimeZoneInfo]::ConvertTimeFromUtc([DateTime]::UtcNow, $KoreaTimeZone)
$WindowStart = [DateTime]::new(2026, 8, 18, 8, 5, 0, [DateTimeKind]::Unspecified)
$WindowEnd = [DateTime]::new(2026, 8, 18, 18, 0, 0, [DateTimeKind]::Unspecified)
if ($NowKst -lt $WindowStart -or $NowKst -ge $WindowEnd) {
    Write-Error 'Verification is outside the approved KST window; no cloud commands were run.'
    exit 3
}

function Invoke-GcloudCapture {
    param(
        [Parameter(Mandatory)]
        [string[]]$Arguments,
        [Parameter(Mandatory)]
        [string]$FailureCategory
    )

    try {
        $CapturedOutput = @(& gcloud @Arguments 2>&1)
        $ExitCode = $LASTEXITCODE
    }
    catch {
        throw "$FailureCategory failed"
    }

    if ($ExitCode -ne 0) {
        throw "$FailureCategory failed"
    }

    return (($CapturedOutput | ForEach-Object { [string]$_ }) -join [Environment]::NewLine)
}

function Invoke-GcloudJson {
    param(
        [Parameter(Mandatory)]
        [string[]]$Arguments,
        [Parameter(Mandatory)]
        [string]$FailureCategory
    )

    $RawJson = Invoke-GcloudCapture -Arguments ($Arguments + @(
        '--quiet',
        '--verbosity=error'
    )) -FailureCategory $FailureCategory
    try {
        return ($RawJson | ConvertFrom-Json -ErrorAction Stop)
    }
    catch {
        throw "$FailureCategory returned an invalid response"
    }
}

function Invoke-GcloudSilent {
    param(
        [Parameter(Mandatory)]
        [string[]]$Arguments,
        [Parameter(Mandatory)]
        [string]$FailureCategory
    )

    $null = Invoke-GcloudCapture -Arguments ($Arguments + @(
        '--quiet',
        '--verbosity=error',
        '--user-output-enabled=false'
    )) -FailureCategory $FailureCategory
}

function Get-ServiceEnvironment {
    param(
        [Parameter(Mandatory)]
        [object]$ServiceDescription
    )

    $Environment = @{}
    $Containers = @($ServiceDescription.spec.template.spec.containers)
    if ($Containers.Count -lt 1) {
        throw 'Core environment verification failed'
    }

    foreach ($Container in $Containers) {
        foreach ($Entry in @($Container.env)) {
            $Name = [string]$Entry.name
            if ([string]::IsNullOrWhiteSpace($Name)) {
                continue
            }
            if ($Environment.ContainsKey($Name)) {
                throw 'Core environment verification failed'
            }
            $ValueProperty = $Entry.PSObject.Properties['value']
            if ($null -eq $ValueProperty) {
                $Environment[$Name] = $null
            }
            else {
                $Environment[$Name] = [string]$ValueProperty.Value
            }
        }
    }
    return $Environment
}

function Get-PilotContext {
    $ServiceDescription = Invoke-GcloudJson -Arguments @(
        'run', 'services', 'describe', $Service,
        "--project=$Project",
        "--region=$Region",
        '--format=json'
    ) -FailureCategory 'Core service inspection'
    $Environment = Get-ServiceEnvironment -ServiceDescription $ServiceDescription

    $ArtifactBucket = [string]$Environment['SUBSCRIBER_ARTIFACT_BUCKET']
    if ($ArtifactBucket -notmatch '^[a-z0-9][a-z0-9._-]{1,61}[a-z0-9]$') {
        throw 'Core bucket verification failed'
    }

    $RuntimeServiceAccount = [string]$ServiceDescription.spec.template.spec.serviceAccountName
    if (
        [string]::IsNullOrWhiteSpace($RuntimeServiceAccount) -or
        -not $Environment.ContainsKey('SUBSCRIBER_CORE_SERVICE_ACCOUNT') -or
        [string]$Environment['SUBSCRIBER_CORE_SERVICE_ACCOUNT'] -cne $RuntimeServiceAccount
    ) {
        throw 'Core identity verification failed'
    }

    $ServiceUrl = [string]$ServiceDescription.status.url
    $Audience = [string]$Environment['SUBSCRIBER_CORE_AUDIENCE']
    if (
        [string]::IsNullOrWhiteSpace($ServiceUrl) -or
        [string]::IsNullOrWhiteSpace($Audience) -or
        $Audience -cne $ServiceUrl
    ) {
        throw 'Core audience verification failed'
    }

    return [pscustomobject]@{
        Environment = $Environment
        ArtifactBucket = $ArtifactBucket
        RuntimeServiceAccount = $RuntimeServiceAccount
        ServiceUrl = $ServiceUrl.TrimEnd('/')
        Audience = $Audience.TrimEnd('/')
    }
}

function Get-SchedulerJob {
    $Jobs = @(Invoke-GcloudJson -Arguments @(
        'scheduler', 'jobs', 'list',
        "--project=$Project",
        "--location=$Region",
        "--filter=name=$SchedulerJob",
        '--format=json'
    ) -FailureCategory 'Scheduler inspection')
    if ($Jobs.Count -ne 1) {
        throw 'Scheduler ownership verification failed'
    }
    return $Jobs[0]
}

function Get-PropertyCount {
    param(
        [Parameter(Mandatory)]
        [object]$Value
    )

    return @($Value.PSObject.Properties).Count
}

function Assert-SchedulerProfile {
    param(
        [Parameter(Mandatory)]
        [object]$Job,
        [Parameter(Mandatory)]
        [object]$PilotContext
    )

    $ExpectedResourceSuffix = "/locations/$Region/jobs/$SchedulerJob"
    $ExpectedTarget = "$($PilotContext.ServiceUrl)$ExpectedRoute"
    try {
        $BodyText = [System.Text.Encoding]::UTF8.GetString(
            [Convert]::FromBase64String([string]$Job.httpTarget.body)
        )
        $Body = $BodyText | ConvertFrom-Json -ErrorAction Stop
    }
    catch {
        throw 'Scheduler request verification failed'
    }

    $Headers = $Job.httpTarget.headers
    $ContentType = ''
    if ($null -ne $Headers) {
        $ContentTypeProperty = $Headers.PSObject.Properties['Content-Type']
        if ($null -ne $ContentTypeProperty) {
            $ContentType = [string]$ContentTypeProperty.Value
        }
    }
    if (
        -not ([string]$Job.name).EndsWith($ExpectedResourceSuffix, [System.StringComparison]::Ordinal) -or
        [string]$Job.state -cne 'ENABLED' -or
        [string]$Job.schedule -cne '5 8 * * 1-5' -or
        [string]$Job.timeZone -cne 'Asia/Seoul' -or
        [string]$Job.attemptDeadline -notin @('180s', '180.000s') -or
        [int]$Job.retryConfig.retryCount -ne 3 -or
        [string]$Job.httpTarget.httpMethod -cne 'POST' -or
        [string]$Job.httpTarget.uri -cne $ExpectedTarget -or
        [string]$Job.httpTarget.oidcToken.serviceAccountEmail -cne $SchedulerServiceAccount -or
        [string]$Job.httpTarget.oidcToken.audience -cne $PilotContext.Audience -or
        $ContentType -cne 'application/json' -or
        (Get-PropertyCount -Value $Body) -ne 2 -or
        [string]$Body.schedule_key -cne 'both' -or
        [string]$Body.idempotency_key -cne $IdempotencyKey
    ) {
        throw 'Scheduler profile verification failed'
    }
}

function Assert-CoreInvokerBinding {
    $Policy = Invoke-GcloudJson -Arguments @(
        'run', 'services', 'get-iam-policy', $Service,
        "--project=$Project",
        "--region=$Region",
        '--format=json'
    ) -FailureCategory 'Core IAM inspection'
    $Member = "serviceAccount:$SchedulerServiceAccount"
    $MemberBindings = @($Policy.bindings | Where-Object { $Member -in @($_.members) })
    $ExactBindings = @($MemberBindings | Where-Object {
        $_.role -eq 'roles/run.invoker' -and
        $null -eq $_.PSObject.Properties['condition']
    })
    if ($MemberBindings.Count -ne 1 -or $ExactBindings.Count -ne 1) {
        throw 'Core invoker verification failed'
    }
    return $ExactBindings.Count
}

function Assert-CoreEnvironment {
    param(
        [Parameter(Mandatory)]
        [object]$PilotContext
    )

    $Environment = $PilotContext.Environment
    if (
        -not $Environment.ContainsKey('SUBSCRIBER_SCHEDULER_SERVICE_ACCOUNT') -or
        -not $Environment.ContainsKey('SUBSCRIBER_FRESHNESS_IDEMPOTENCY_BUCKET') -or
        -not $Environment.ContainsKey('SUBSCRIBER_FRESHNESS_IDEMPOTENCY_PREFIX') -or
        [string]$Environment['SUBSCRIBER_SCHEDULER_SERVICE_ACCOUNT'] -cne $SchedulerServiceAccount -or
        [string]$Environment['SUBSCRIBER_FRESHNESS_IDEMPOTENCY_BUCKET'] -cne $PilotContext.ArtifactBucket -or
        [string]$Environment['SUBSCRIBER_FRESHNESS_IDEMPOTENCY_PREFIX'] -cne $FreshnessPrefix
    ) {
        throw 'Core environment verification failed'
    }
    return 3
}

function Assert-StorageBinding {
    param(
        [Parameter(Mandatory)]
        [object]$PilotContext
    )

    $Policy = Invoke-GcloudJson -Arguments @(
        'storage', 'buckets', 'get-iam-policy', "gs://$($PilotContext.ArtifactBucket)",
        "--project=$Project",
        '--format=json'
    ) -FailureCategory 'Storage IAM inspection'
    $Member = "serviceAccount:$($PilotContext.RuntimeServiceAccount)"
    $Expression = "resource.type == 'storage.googleapis.com/Object' && resource.name.startsWith('projects/_/buckets/$($PilotContext.ArtifactBucket)/objects/$FreshnessPrefix/')"
    $Candidates = @($Policy.bindings | Where-Object {
        $ConditionProperty = $_.PSObject.Properties['condition']
        $Title = if ($null -ne $ConditionProperty) { [string]$ConditionProperty.Value.title } else { '' }
        $CandidateExpression = if ($null -ne $ConditionProperty) { [string]$ConditionProperty.Value.expression } else { '' }
        $Title -ceq $StorageConditionTitle -or
        ($_.role -eq $StorageRole -and $Member -in @($_.members) -and $CandidateExpression -ceq $Expression)
    })
    $ExactBindings = @($Candidates | Where-Object {
        $ConditionProperty = $_.PSObject.Properties['condition']
        $_.role -eq $StorageRole -and
        @($_.members).Count -eq 1 -and
        $Member -in @($_.members) -and
        $null -ne $ConditionProperty -and
        [string]$ConditionProperty.Value.title -ceq $StorageConditionTitle -and
        [string]$ConditionProperty.Value.expression -ceq $Expression
    })
    if ($Candidates.Count -ne 1 -or $ExactBindings.Count -ne 1) {
        throw 'Storage IAM verification failed'
    }
    return $ExactBindings.Count
}

function Get-PrefixObjects {
    param(
        [Parameter(Mandatory)]
        [string]$ArtifactBucket
    )

    $Objects = @(Invoke-GcloudJson -Arguments @(
        'storage', 'ls',
        "gs://$ArtifactBucket/$FreshnessPrefix/**",
        '--json'
    ) -FailureCategory 'Freshness object inspection')
    return @($Objects | Where-Object {
        $Name = [string]$_.name
        $Name.StartsWith("$FreshnessPrefix/", [System.StringComparison]::Ordinal) -and
        $Name.EndsWith('.json', [System.StringComparison]::Ordinal)
    })
}

function Get-ObjectStabilityMarker {
    param(
        [Parameter(Mandatory)]
        [object]$StorageObject
    )

    $Generation = [string]$StorageObject.generation
    if ([string]::IsNullOrWhiteSpace($Generation)) {
        throw 'Freshness object metadata verification failed'
    }
    return $Generation
}

function Assert-StoredRecord {
    param(
        [Parameter(Mandatory)]
        [string]$RecordPath
    )

    $RawRecord = [System.IO.File]::ReadAllText($RecordPath, [System.Text.Encoding]::UTF8)
    if ($RawRecord.Contains($IdempotencyKey)) {
        throw 'Stored record redaction verification failed'
    }
    try {
        $Record = $RawRecord | ConvertFrom-Json -ErrorAction Stop
    }
    catch {
        throw 'Stored record verification failed'
    }
    if (
        [string]$Record.schema_version -cne 'subscriber_freshness_schedule_run.v1' -or
        [string]$Record.dispatch_status -cne 'completed' -or
        [string]$Record.schedule_key -cne 'both' -or
        [string]$Record.external_delivery -cne 'disabled' -or
        [bool]$Record.api_call_performed -ne $false -or
        [string]$Record.execution_key_digest -notmatch '^[0-9a-f]{64}$' -or
        $null -ne $Record.PSObject.Properties['idempotency_key']
    ) {
        throw 'Stored record verification failed'
    }
}

function Get-SchedulerAttemptMarker {
    param(
        [Parameter(Mandatory)]
        [object]$Job
    )

    $StatusProperty = $Job.PSObject.Properties['status']
    if ($null -eq $StatusProperty) {
        return ''
    }
    $AttemptProperty = $StatusProperty.Value.PSObject.Properties['lastAttemptTime']
    if ($null -eq $AttemptProperty) {
        return ''
    }
    return [string]$AttemptProperty.Value
}

function Get-SchedulerStatusCode {
    param(
        [Parameter(Mandatory)]
        [object]$Job
    )

    $StatusProperty = $Job.PSObject.Properties['status']
    if ($null -eq $StatusProperty) {
        return 0
    }
    $CodeProperty = $StatusProperty.Value.PSObject.Properties['code']
    if ($null -eq $CodeProperty) {
        return 0
    }
    return [int]$CodeProperty.Value
}

try {
    # URL, audience, bucket, and both service identities remain only in memory.
    $PilotContext = Get-PilotContext
    $Scheduler = Get-SchedulerJob
    Assert-SchedulerProfile -Job $Scheduler -PilotContext $PilotContext
    $CoreInvokerBindingCount = Assert-CoreInvokerBinding
    $CoreEnvironmentSettingCount = Assert-CoreEnvironment -PilotContext $PilotContext
    $StorageBindingCount = Assert-StorageBinding -PilotContext $PilotContext

    $ObjectsBefore = @(Get-PrefixObjects -ArtifactBucket $PilotContext.ArtifactBucket)
    if ($ObjectsBefore.Count -ne 1) {
        throw 'First scheduled run object verification failed'
    }
    $ObjectName = [string]$ObjectsBefore[0].name
    $ObjectMarkerBefore = Get-ObjectStabilityMarker -StorageObject $ObjectsBefore[0]

    # The redacted record is downloaded only to an OS temp file. Its content,
    # object name, bucket, digest, and temp path are never printed or reported.
    $TempRecordPath = [System.IO.Path]::GetTempFileName()
    Invoke-GcloudSilent -Arguments @(
        'storage', 'cp',
        "gs://$($PilotContext.ArtifactBucket)/$ObjectName",
        $TempRecordPath
    ) -FailureCategory 'Freshness record download'
    Assert-StoredRecord -RecordPath $TempRecordPath

    $AttemptMarkerBefore = Get-SchedulerAttemptMarker -Job $Scheduler

    # Exactly one manually triggered duplicate request is permitted. There is
    # no retry loop around this mutation and no rollback is performed here.
    Invoke-GcloudSilent -Arguments @(
        'scheduler', 'jobs', 'run', $SchedulerJob,
        "--project=$Project",
        "--location=$Region"
    ) -FailureCategory 'Duplicate Scheduler run'

    $SchedulerCompletionObserved = $false
    $StableSamples = 0
    $LastStableMarker = ''
    $ObjectsAfter = @()
    for ($Attempt = 1; $Attempt -le $PollAttempts; $Attempt++) {
        Start-Sleep -Seconds $PollSeconds
        $CurrentScheduler = Get-SchedulerJob
        Assert-SchedulerProfile -Job $CurrentScheduler -PilotContext $PilotContext
        $AttemptMarkerAfter = Get-SchedulerAttemptMarker -Job $CurrentScheduler
        $StatusCode = Get-SchedulerStatusCode -Job $CurrentScheduler
        if (
            -not [string]::IsNullOrWhiteSpace($AttemptMarkerAfter) -and
            $AttemptMarkerAfter -cne $AttemptMarkerBefore -and
            $StatusCode -eq 0
        ) {
            $SchedulerCompletionObserved = $true
        }

        $ObjectsAfter = @(Get-PrefixObjects -ArtifactBucket $PilotContext.ArtifactBucket)
        if ($ObjectsAfter.Count -ne 1) {
            throw 'Duplicate object stability verification failed'
        }
        $CurrentMarker = Get-ObjectStabilityMarker -StorageObject $ObjectsAfter[0]
        if ([string]$ObjectsAfter[0].name -cne $ObjectName -or $CurrentMarker -cne $ObjectMarkerBefore) {
            throw 'Duplicate object stability verification failed'
        }
        if ($CurrentMarker -ceq $LastStableMarker) {
            $StableSamples++
        }
        else {
            $LastStableMarker = $CurrentMarker
            $StableSamples = 1
        }

        if ($SchedulerCompletionObserved -and $StableSamples -ge $RequiredStableSamples) {
            break
        }
    }

    if (-not $SchedulerCompletionObserved -or $StableSamples -lt $RequiredStableSamples) {
        throw 'Duplicate Scheduler completion verification timed out'
    }

    $Report = [ordered]@{
        overall_status = 'PASS'
        scheduler_profile_status = 'PASS'
        core_invoker_status = 'PASS'
        core_environment_status = 'PASS'
        storage_binding_status = 'PASS'
        first_run_record_status = 'PASS'
        duplicate_run_status = 'PASS'
        scheduler_job_count = 1
        core_invoker_binding_count = $CoreInvokerBindingCount
        core_environment_setting_count = $CoreEnvironmentSettingCount
        storage_binding_count = $StorageBindingCount
        prefix_object_count_before = $ObjectsBefore.Count
        prefix_object_count_after = $ObjectsAfter.Count
        prefix_new_object_count = $ObjectsAfter.Count - $ObjectsBefore.Count
        scheduler_manual_run_count = 1
        object_stable_sample_count = $StableSamples
        pubsub_publish_count = 0
        telegram_api_call_count = 0
        external_delivery_call_count = 0
        deletion_count = 0
        rollback_action_count = 0
    }
    $Report | ConvertTo-Json -Depth 3 | Set-Content -LiteralPath $ReportPath -Encoding utf8
    Write-Output 'Subscriber freshness pilot verification PASS. Redacted report written.'
    exit 0
}
catch {
    Write-Error 'Subscriber freshness pilot verification failed; rollback was not attempted.'
    exit 1
}
