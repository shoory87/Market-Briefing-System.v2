$ErrorActionPreference = 'Stop'

$scriptPath = Join-Path $PSScriptRoot '..\output\subscriber-web\subscriber-freshness-pilot-rollback-20260818.ps1'
$coreServiceAccount = 'subscriber-core@example-project.iam.gserviceaccount.com'
$schedulerServiceAccount = 'subscriber-scheduler@marketsignalnote-v2.iam.gserviceaccount.com'
$bucket = 'subscriber-artifact-example'
$coreUrl = 'https://subscriber-core.example.run.app'
$prefix = 'subscriber_freshness_idempotency'
$conditionExpression = "resource.type == 'storage.googleapis.com/Object' && resource.name.startsWith('projects/_/buckets/$bucket/objects/$prefix/')"
$commandLog = Join-Path $env:TEMP 'subscriber-pilot-rollback-contract-command-log.txt'
$global:prefixObjectsPresent = $true
Remove-Item $commandLog -ErrorAction SilentlyContinue

function global:gcloud {
    param(
        [Parameter(ValueFromRemainingArguments = $true)]
        [string[]]$CommandArguments
    )

    $command = $CommandArguments -join ' '
    Add-Content -LiteralPath $commandLog -Value $command
    $global:LASTEXITCODE = 0
    if ($command -match '^run services describe') {
        [pscustomobject]@{
            spec = [pscustomobject]@{
                template = [pscustomobject]@{
                    spec = [pscustomobject]@{
                        serviceAccountName = $coreServiceAccount
                        containers = @([pscustomobject]@{
                            env = @(
                                [pscustomobject]@{ name = 'SUBSCRIBER_ARTIFACT_BUCKET'; value = $bucket },
                                [pscustomobject]@{ name = 'SUBSCRIBER_CORE_SERVICE_ACCOUNT'; value = $coreServiceAccount },
                                [pscustomobject]@{ name = 'SUBSCRIBER_CORE_AUDIENCE'; value = $coreUrl },
                                [pscustomobject]@{ name = 'SUBSCRIBER_SCHEDULER_SERVICE_ACCOUNT'; value = $schedulerServiceAccount },
                                [pscustomobject]@{ name = 'SUBSCRIBER_FRESHNESS_IDEMPOTENCY_BUCKET'; value = $bucket },
                                [pscustomobject]@{ name = 'SUBSCRIBER_FRESHNESS_IDEMPOTENCY_PREFIX'; value = $prefix }
                            )
                        })
                    }
                }
            }
            status = [pscustomobject]@{ url = $coreUrl }
        } | ConvertTo-Json -Depth 8
        return
    }
    if ($command -match '^scheduler jobs list') {
        # The real filtered CLI call can return an empty body for no matches.
        if ($command -match '--filter=name=') {
            return
        }
        '[]'
        return
    }
    if ($command -match '^storage ls --recursive') {
        if ($global:prefixObjectsPresent) {
            "gs://$bucket/$prefix/pilot-record.json"
        }
        return
    }
    if ($command -match '^storage rm --recursive') {
        $global:prefixObjectsPresent = $false
        return
    }
    if ($command -match '^run services get-iam-policy') {
        '{"bindings":[]}'
        return
    }
    if ($command -match '^iam service-accounts describe subscriber-scheduler') {
        '{"displayName":"Subscriber freshness scheduler pilot 2026-08-18"}'
        return
    }
    if ($command -match '^projects get-iam-policy') {
        '{"bindings":[]}'
        return
    }
    if ($command -match '^iam service-accounts get-iam-policy') {
        # GCP omits the bindings property altogether when the policy is empty.
        '{"etag":"empty-policy"}'
        return
    }
    if ($command -match '^storage buckets get-iam-policy') {
        [pscustomobject]@{
            bindings = @([pscustomobject]@{
                role = 'roles/storage.objectUser'
                members = @("serviceAccount:$coreServiceAccount")
                condition = [pscustomobject]@{
                    title = 'subscriberFreshnessPilot20260818'
                    description = 'Subscriber freshness pilot 2026-08-18 prefix only'
                    expression = $conditionExpression
                }
            })
        } | ConvertTo-Json -Depth 8
        return
    }
    if (
        $command -match '^storage buckets remove-iam-policy-binding' -or
        $command -match '^run services update' -or
        $command -match '^iam service-accounts delete subscriber-scheduler'
    ) {
        return
    }

    throw "Unexpected fake gcloud command: $command"
}

& $scriptPath -ConfirmRollback
if ($LASTEXITCODE -ne 0) {
    throw "Rollback rejected the exact pilot condition with its arm-time description (exit $LASTEXITCODE)."
}

$commands = Get-Content -LiteralPath $commandLog -Raw
if ($commands -notmatch '(?m)^iam service-accounts delete subscriber-scheduler') {
    throw 'Rollback did not delete the verified dedicated scheduler service account.'
}
if ($commands -notmatch '(?m)^storage rm --recursive gs://subscriber-artifact-example/subscriber_freshness_idempotency') {
    throw 'Rollback did not delete the verified pilot idempotency prefix objects.'
}
if ($commands -notmatch 'description=Subscriber freshness pilot 2026-08-18 prefix only') {
    throw 'Rollback did not match the complete pilot Storage IAM condition.'
}

Remove-Item Function:\global:gcloud
Remove-Variable -Name prefixObjectsPresent -Scope Global
