[CmdletBinding()]
param(
    [switch]$ConfirmRollback
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$Project = 'marketsignalnote-v2'
$Region = 'asia-northeast3'
$Service = 'subscriber-core'
$SchedulerJob = 'scheduler-subscriber-freshness'
$FreshnessPrefix = 'subscriber_freshness_idempotency'
$SchedulerServiceAccountId = 'subscriber-scheduler'
$SchedulerServiceAccount = "$SchedulerServiceAccountId@$Project.iam.gserviceaccount.com"
$StorageRole = 'roles/storage.objectUser'
$StorageConditionTitle = 'subscriberFreshnessPilot20260818'
$StorageConditionDescription = 'Subscriber freshness pilot 2026-08-18 prefix only'
$SchedulerServiceAccountDisplayName = 'Subscriber freshness scheduler pilot 2026-08-18'
$PilotEnvironmentNames = @(
    'SUBSCRIBER_SCHEDULER_SERVICE_ACCOUNT',
    'SUBSCRIBER_FRESHNESS_IDEMPOTENCY_BUCKET',
    'SUBSCRIBER_FRESHNESS_IDEMPOTENCY_PREFIX'
)

# The dedicated service account is removed only after the pilot-owned Scheduler,
# service-level binding, prefix binding, and Core configuration are removed and
# the account has no project-level or own-policy binding.

if (-not $ConfirmRollback) {
    Write-Error 'Rollback was not confirmed; no cloud commands were run.'
    exit 2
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

    $RawJson = Invoke-GcloudCapture -Arguments $Arguments -FailureCategory $FailureCategory
    try {
        return ($RawJson | ConvertFrom-Json -ErrorAction Stop)
    }
    catch {
        throw "$FailureCategory returned an invalid response"
    }
}

function Invoke-GcloudMutation {
    param(
        [Parameter(Mandatory)]
        [string[]]$Arguments,
        [Parameter(Mandatory)]
        [string]$FailureCategory
    )

    $null = Invoke-GcloudCapture -Arguments ($Arguments + @(
        '--quiet',
        '--verbosity=error'
    )) -FailureCategory $FailureCategory
}

function Get-CoreService {
    return Invoke-GcloudJson -Arguments @(
        'run', 'services', 'describe', $Service,
        "--project=$Project",
        "--region=$Region",
        '--format=json'
    ) -FailureCategory 'Core service inspection'
}

function Get-ServiceEnvironment {
    param(
        [Parameter(Mandatory)]
        [object]$ServiceDescription
    )

    $Environment = @{}
    $Containers = @($ServiceDescription.spec.template.spec.containers)
    if ($Containers.Count -lt 1) {
        throw 'Core service environment precondition failed'
    }

    foreach ($Container in $Containers) {
        foreach ($Entry in @($Container.env)) {
            $Name = [string]$Entry.name
            if ([string]::IsNullOrWhiteSpace($Name)) {
                continue
            }
            if ($Environment.ContainsKey($Name)) {
                throw 'Core service environment precondition failed'
            }
            $ValueProperty = $Entry.PSObject.Properties['value']
            if ($null -ne $ValueProperty) {
                $Environment[$Name] = [string]$ValueProperty.Value
            }
            else {
                $Environment[$Name] = $null
            }
        }
    }
    return $Environment
}

function Get-PilotContext {
    $ServiceDescription = Get-CoreService
    $Environment = Get-ServiceEnvironment -ServiceDescription $ServiceDescription

    if (-not $Environment.ContainsKey('SUBSCRIBER_ARTIFACT_BUCKET')) {
        throw 'Artifact storage precondition failed'
    }
    $ArtifactBucket = [string]$Environment['SUBSCRIBER_ARTIFACT_BUCKET']
    if ($ArtifactBucket -notmatch '^[a-z0-9][a-z0-9._-]{1,61}[a-z0-9]$') {
        throw 'Artifact storage precondition failed'
    }

    $RuntimeServiceAccount = [string]$ServiceDescription.spec.template.spec.serviceAccountName
    if ([string]::IsNullOrWhiteSpace($RuntimeServiceAccount)) {
        throw 'Core runtime identity precondition failed'
    }
    if (
        -not $Environment.ContainsKey('SUBSCRIBER_CORE_SERVICE_ACCOUNT') -or
        [string]$Environment['SUBSCRIBER_CORE_SERVICE_ACCOUNT'] -cne $RuntimeServiceAccount
    ) {
        throw 'Core runtime identity precondition failed'
    }

    $ServiceUrl = [string]$ServiceDescription.status.url
    if ([string]::IsNullOrWhiteSpace($ServiceUrl)) {
        throw 'Core endpoint precondition failed'
    }
    if (
        -not $Environment.ContainsKey('SUBSCRIBER_CORE_AUDIENCE') -or
        [string]$Environment['SUBSCRIBER_CORE_AUDIENCE'] -cne $ServiceUrl
    ) {
        throw 'Core endpoint precondition failed'
    }

    return [pscustomobject]@{
        Service = $ServiceDescription
        Environment = $Environment
        ArtifactBucket = $ArtifactBucket
        RuntimeServiceAccount = $RuntimeServiceAccount
        ServiceUrl = $ServiceUrl.TrimEnd('/')
    }
}

function Get-PilotSchedulerJobs {
    # `gcloud scheduler jobs list --filter=...` can return an empty body when
    # there is no match, which is not valid JSON. List the scoped region and
    # apply the exact resource-name match locally so absence stays a valid
    # zero-item outcome.
    $Jobs = @(Invoke-GcloudJson -Arguments @(
        'scheduler', 'jobs', 'list',
        "--project=$Project",
        "--location=$Region",
        '--format=json'
    ) -FailureCategory 'Scheduler inspection')
    $ExpectedResourceSuffix = "/locations/$Region/jobs/$SchedulerJob"
    return @($Jobs | Where-Object {
        [string]$_.name.EndsWith($ExpectedResourceSuffix, [System.StringComparison]::Ordinal)
    })
}

function Assert-PilotSchedulerJob {
    param(
        [Parameter(Mandatory)]
        [object]$Job,
        [Parameter(Mandatory)]
        [string]$ExpectedServiceUrl
    )

    $ExpectedTarget = "$ExpectedServiceUrl/core/ops/publication-freshness/scheduled"
    $ExpectedResourceSuffix = "/locations/$Region/jobs/$SchedulerJob"
    $Name = [string]$Job.name
    $Deadline = [string]$Job.attemptDeadline
    $RetryCount = [int]$Job.retryConfig.retryCount

    if (
        -not $Name.EndsWith($ExpectedResourceSuffix, [System.StringComparison]::Ordinal) -or
        [string]$Job.schedule -cne '5 8 * * 1-5' -or
        [string]$Job.timeZone -cne 'Asia/Seoul' -or
        ($Deadline -notin @('180s', '180.000s')) -or
        $RetryCount -ne 3 -or
        [string]$Job.httpTarget.httpMethod -cne 'POST' -or
        [string]$Job.httpTarget.uri -cne $ExpectedTarget -or
        [string]$Job.httpTarget.oidcToken.serviceAccountEmail -cne $SchedulerServiceAccount -or
        [string]$Job.httpTarget.oidcToken.audience -cne $ExpectedServiceUrl
    ) {
        throw 'Scheduler ownership precondition failed'
    }
}

function Get-CoreIamPolicy {
    return Invoke-GcloudJson -Arguments @(
        'run', 'services', 'get-iam-policy', $Service,
        "--project=$Project",
        "--region=$Region",
        '--format=json'
    ) -FailureCategory 'Core IAM inspection'
}

function Get-BucketIamPolicy {
    param(
        [Parameter(Mandatory)]
        [string]$ArtifactBucket
    )

    return Invoke-GcloudJson -Arguments @(
        'storage', 'buckets', 'get-iam-policy', "gs://$ArtifactBucket",
        "--project=$Project",
        '--format=json'
    ) -FailureCategory 'Storage IAM inspection'
}

function Get-PilotPrefixObjects {
    param(
        [Parameter(Mandatory)]
        [string]$ArtifactBucket
    )

    $Output = Invoke-GcloudCapture -Arguments @(
        'storage', 'ls', '--recursive',
        "gs://$ArtifactBucket/$FreshnessPrefix"
    ) -FailureCategory 'Pilot storage prefix inspection'
    return @($Output | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
}

try {
    # Resolve the bucket and runtime identity from the live Core service only.
    # These values remain in process memory and are never written or printed.
    $PilotContext = Get-PilotContext

    $SchedulerJobs = @(Get-PilotSchedulerJobs)
    if ($SchedulerJobs.Count -gt 1) {
        throw 'Scheduler ownership precondition failed'
    }
    if ($SchedulerJobs.Count -eq 1) {
        Assert-PilotSchedulerJob -Job $SchedulerJobs[0] -ExpectedServiceUrl $PilotContext.ServiceUrl

        # Re-read immediately before deletion so a changed or replaced job is
        # never deleted under a stale ownership decision.
        $SchedulerJobs = @(Get-PilotSchedulerJobs)
        if ($SchedulerJobs.Count -ne 1) {
            throw 'Scheduler ownership precondition failed'
        }
        Assert-PilotSchedulerJob -Job $SchedulerJobs[0] -ExpectedServiceUrl $PilotContext.ServiceUrl
        Invoke-GcloudMutation -Arguments @(
            'scheduler', 'jobs', 'delete', $SchedulerJob,
            "--project=$Project",
            "--location=$Region"
        ) -FailureCategory 'Scheduler rollback'
        Write-Output 'Pilot Scheduler job removed.'
    }
    else {
        Write-Output 'Pilot Scheduler job was already absent.'
    }

    $CoreMember = "serviceAccount:$SchedulerServiceAccount"
    $CorePolicy = Get-CoreIamPolicy
    $CoreBindings = @($CorePolicy.bindings | Where-Object {
        $_.role -eq 'roles/run.invoker' -and $CoreMember -in @($_.members)
    })
    if ($CoreBindings.Count -gt 0) {
        $ExactCoreBindings = @($CoreBindings | Where-Object {
            $null -eq $_.PSObject.Properties['condition']
        })
        if ($CoreBindings.Count -ne 1 -or $ExactCoreBindings.Count -ne 1) {
            throw 'Core invoker ownership precondition failed'
        }

        $CorePolicy = Get-CoreIamPolicy
        $CoreBindings = @($CorePolicy.bindings | Where-Object {
            $_.role -eq 'roles/run.invoker' -and $CoreMember -in @($_.members)
        })
        $ExactCoreBindings = @($CoreBindings | Where-Object {
            $null -eq $_.PSObject.Properties['condition']
        })
        if ($CoreBindings.Count -ne 1 -or $ExactCoreBindings.Count -ne 1) {
            throw 'Core invoker ownership precondition failed'
        }
        Invoke-GcloudMutation -Arguments @(
            'run', 'services', 'remove-iam-policy-binding', $Service,
            "--project=$Project",
            "--region=$Region",
            "--member=$CoreMember",
            '--role=roles/run.invoker',
            '--condition=None'
        ) -FailureCategory 'Core invoker rollback'
        Write-Output 'Pilot Core invoker binding removed.'
    }
    else {
        Write-Output 'Pilot Core invoker binding was already absent.'
    }

    # Refresh the Core-derived bucket and runtime identity immediately before
    # inspecting and mutating its one prefix-scoped conditional binding.
    $PilotContext = Get-PilotContext
    $StorageMember = "serviceAccount:$($PilotContext.RuntimeServiceAccount)"
    $StorageExpression = "resource.type == 'storage.googleapis.com/Object' && resource.name.startsWith('projects/_/buckets/$($PilotContext.ArtifactBucket)/objects/$FreshnessPrefix/')"
    $BucketPolicy = Get-BucketIamPolicy -ArtifactBucket $PilotContext.ArtifactBucket
    $StorageCandidates = @($BucketPolicy.bindings | Where-Object {
        $Condition = $_.PSObject.Properties['condition']
        $Title = if ($null -ne $Condition) { [string]$Condition.Value.title } else { '' }
        $Expression = if ($null -ne $Condition) { [string]$Condition.Value.expression } else { '' }
        $Title -ceq $StorageConditionTitle -or (
            $_.role -eq $StorageRole -and
            $StorageMember -in @($_.members) -and
            $Expression -ceq $StorageExpression
        )
    })
    if ($StorageCandidates.Count -gt 0) {
        $ExactStorageBindings = @($StorageCandidates | Where-Object {
            $Condition = $_.PSObject.Properties['condition']
            $Description = if ($null -ne $Condition) { [string]$Condition.Value.description } else { '' }
            $_.role -eq $StorageRole -and
            $StorageMember -in @($_.members) -and
            $null -ne $Condition -and
            [string]$Condition.Value.title -ceq $StorageConditionTitle -and
            [string]$Condition.Value.expression -ceq $StorageExpression -and
            $Description -ceq $StorageConditionDescription
        })
        if ($StorageCandidates.Count -ne 1 -or $ExactStorageBindings.Count -ne 1) {
            throw 'Storage IAM ownership precondition failed'
        }

        $PilotContext = Get-PilotContext
        $StorageMember = "serviceAccount:$($PilotContext.RuntimeServiceAccount)"
        $StorageExpression = "resource.type == 'storage.googleapis.com/Object' && resource.name.startsWith('projects/_/buckets/$($PilotContext.ArtifactBucket)/objects/$FreshnessPrefix/')"
        $BucketPolicy = Get-BucketIamPolicy -ArtifactBucket $PilotContext.ArtifactBucket
        $ExactStorageBindings = @($BucketPolicy.bindings | Where-Object {
            $Condition = $_.PSObject.Properties['condition']
            $Description = if ($null -ne $Condition) { [string]$Condition.Value.description } else { '' }
            $_.role -eq $StorageRole -and
            $StorageMember -in @($_.members) -and
            $null -ne $Condition -and
            [string]$Condition.Value.title -ceq $StorageConditionTitle -and
            [string]$Condition.Value.expression -ceq $StorageExpression -and
            $Description -ceq $StorageConditionDescription
        })
        if ($ExactStorageBindings.Count -ne 1) {
            throw 'Storage IAM ownership precondition failed'
        }

        # The exact prefix is the pilot-owned idempotency namespace. Remove
        # its contents before withdrawing the Core runtime access needed by it.
        $PilotPrefixObjects = @(Get-PilotPrefixObjects -ArtifactBucket $PilotContext.ArtifactBucket)
        if ($PilotPrefixObjects.Count -gt 0) {
            Invoke-GcloudMutation -Arguments @(
                'storage', 'rm', '--recursive',
                "gs://$($PilotContext.ArtifactBucket)/$FreshnessPrefix"
            ) -FailureCategory 'Pilot storage prefix rollback'
            $RemainingPilotPrefixObjects = @(Get-PilotPrefixObjects -ArtifactBucket $PilotContext.ArtifactBucket)
            if ($RemainingPilotPrefixObjects.Count -ne 0) {
                throw 'Pilot storage prefix rollback verification failed'
            }
            Write-Output 'Pilot storage prefix objects removed.'
        }

        $StorageCondition = "title=$StorageConditionTitle,description=$StorageConditionDescription,expression=$StorageExpression"
        Invoke-GcloudMutation -Arguments @(
            'storage', 'buckets', 'remove-iam-policy-binding', "gs://$($PilotContext.ArtifactBucket)",
            "--project=$Project",
            "--member=$StorageMember",
            "--role=$StorageRole",
            "--condition=$StorageCondition"
        ) -FailureCategory 'Storage IAM rollback'
        Write-Output 'Pilot storage prefix binding removed.'
    }
    else {
        Write-Output 'Pilot storage prefix binding was already absent.'
    }

    # Only remove the three settings as a unit when all three still exactly
    # identify this pilot. Partial or changed settings fail closed.
    $PilotContext = Get-PilotContext
    $PresentPilotEnvironmentNames = @($PilotEnvironmentNames | Where-Object {
        $PilotContext.Environment.ContainsKey($_)
    })
    if ($PresentPilotEnvironmentNames.Count -gt 0) {
        if (
            $PresentPilotEnvironmentNames.Count -ne $PilotEnvironmentNames.Count -or
            [string]$PilotContext.Environment['SUBSCRIBER_SCHEDULER_SERVICE_ACCOUNT'] -cne $SchedulerServiceAccount -or
            [string]$PilotContext.Environment['SUBSCRIBER_FRESHNESS_IDEMPOTENCY_BUCKET'] -cne $PilotContext.ArtifactBucket -or
            [string]$PilotContext.Environment['SUBSCRIBER_FRESHNESS_IDEMPOTENCY_PREFIX'] -cne $FreshnessPrefix
        ) {
            throw 'Pilot environment ownership precondition failed'
        }

        $PilotContext = Get-PilotContext
        if (
            -not $PilotContext.Environment.ContainsKey('SUBSCRIBER_SCHEDULER_SERVICE_ACCOUNT') -or
            -not $PilotContext.Environment.ContainsKey('SUBSCRIBER_FRESHNESS_IDEMPOTENCY_BUCKET') -or
            -not $PilotContext.Environment.ContainsKey('SUBSCRIBER_FRESHNESS_IDEMPOTENCY_PREFIX') -or
            [string]$PilotContext.Environment['SUBSCRIBER_SCHEDULER_SERVICE_ACCOUNT'] -cne $SchedulerServiceAccount -or
            [string]$PilotContext.Environment['SUBSCRIBER_FRESHNESS_IDEMPOTENCY_BUCKET'] -cne $PilotContext.ArtifactBucket -or
            [string]$PilotContext.Environment['SUBSCRIBER_FRESHNESS_IDEMPOTENCY_PREFIX'] -cne $FreshnessPrefix
        ) {
            throw 'Pilot environment ownership precondition failed'
        }
        Invoke-GcloudMutation -Arguments @(
            'run', 'services', 'update', $Service,
            "--project=$Project",
            "--region=$Region",
            "--remove-env-vars=$($PilotEnvironmentNames -join ',')"
        ) -FailureCategory 'Pilot environment rollback'
        Write-Output 'Pilot Core environment settings removed.'
    }
    else {
        Write-Output 'Pilot Core environment settings were already absent.'
    }

    $SchedulerServiceAccountMetadata = Invoke-GcloudJson -Arguments @(
        'iam', 'service-accounts', 'describe', $SchedulerServiceAccount,
        "--project=$Project",
        '--format=json'
    ) -FailureCategory 'Scheduler identity inspection'
    if ([string]$SchedulerServiceAccountMetadata.displayName -cne $SchedulerServiceAccountDisplayName) {
        throw 'Scheduler identity ownership precondition failed'
    }

    $SchedulerMember = "serviceAccount:$SchedulerServiceAccount"
    $ProjectPolicy = Invoke-GcloudJson -Arguments @(
        'projects', 'get-iam-policy', $Project,
        '--format=json'
    ) -FailureCategory 'Project IAM inspection'
    if (@($ProjectPolicy.bindings | Where-Object { $SchedulerMember -in @($_.members) }).Count -ne 0) {
        throw 'Scheduler identity ownership precondition failed'
    }

    $SchedulerIdentityPolicy = Invoke-GcloudJson -Arguments @(
        'iam', 'service-accounts', 'get-iam-policy', $SchedulerServiceAccount,
        "--project=$Project",
        '--format=json'
    ) -FailureCategory 'Scheduler identity policy inspection'
    $SchedulerIdentityPolicyBindings = $SchedulerIdentityPolicy.PSObject.Properties['bindings']
    if (
        $null -ne $SchedulerIdentityPolicyBindings -and
        @($SchedulerIdentityPolicyBindings.Value).Count -ne 0
    ) {
        throw 'Scheduler identity ownership precondition failed'
    }

    Invoke-GcloudMutation -Arguments @(
        'iam', 'service-accounts', 'delete', $SchedulerServiceAccount,
        "--project=$Project"
    ) -FailureCategory 'Scheduler identity rollback'
    Write-Output 'Pilot Scheduler service account removed.'
    Write-Output 'Rollback completed.'
}
catch {
    Write-Error 'Rollback stopped because a guarded precondition or mutation failed.'
    exit 1
}
