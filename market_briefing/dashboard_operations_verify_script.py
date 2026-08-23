from __future__ import annotations


def build_operations_verify_script(header: list[str]) -> str:
    lines = [
        *header,
        (
            "$OutputPath = Join-Path $PSScriptRoot "
            "'dashboard_operations_verification.json'"
        ),
        (
            "$AuditExpression = "
            "\"resource.name.startsWith('projects/_/buckets/"
            "$ArtifactBucket/objects/dashboard_audit/')\""
        ),
        (
            "$ServiceJson = gcloud run services describe $Service --project "
            "$Project --region $Region --format=json | ConvertFrom-Json"
        ),
        "if ($LASTEXITCODE -ne 0) { throw 'Dashboard service lookup failed' }",
        "$PolicyJson = gcloud projects get-iam-policy $Project --format=json | ConvertFrom-Json",
        "if ($LASTEXITCODE -ne 0) { throw 'Project IAM lookup failed' }",
        (
            "$BucketIam = gcloud storage buckets get-iam-policy "
            "\"gs://$ArtifactBucket\" --project $Project --format=json | ConvertFrom-Json"
        ),
        "if ($LASTEXITCODE -ne 0) { throw 'Bucket IAM lookup failed' }",
        (
            "$ServicePolicy = gcloud run services get-iam-policy $Service "
            "--project $Project --region $Region --format=json | ConvertFrom-Json"
        ),
        "if ($LASTEXITCODE -ne 0) { throw 'Dashboard service IAM lookup failed' }",
        (
            "$ProjectNumber = gcloud projects describe $Project "
            "--format='value(projectNumber)'"
        ),
        "if ($LASTEXITCODE -ne 0) { throw 'Project number lookup failed' }",
        (
            "$JobsJson = gcloud run jobs list --project $Project --region "
            "$Region --format=json | ConvertFrom-Json"
        ),
        "if ($LASTEXITCODE -ne 0) { throw 'Cloud Run Job inventory failed' }",
        "$Core = @('morning-intraday-briefing','afternoon-briefing','closing-briefing')",
        "$NonCoreLiveCount = 0",
        "foreach ($Job in @($JobsJson)) {",
        "  $ShortName = [string]$Job.metadata.name -replace '^market-briefing-', ''",
        "  $Env = @{}",
        "  foreach ($Item in @($Job.spec.template.spec.template.spec.containers[0].env)) {",
        "    $ValueProperty = $Item.PSObject.Properties['value']",
        "    if ($null -ne $ValueProperty) {",
        "      $Env[[string]$Item.name] = [string]$ValueProperty.Value",
        "    }",
        "  }",
        (
            "  if ($Env['TELEGRAM_MODE'] -eq 'live' -and "
            "$Core -notcontains $ShortName) { $NonCoreLiveCount += 1 }"
        ),
        "}",
        "$EnvItems = @($ServiceJson.spec.template.spec.containers[0].env)",
        "$OperationsEnabled = @($EnvItems | Where-Object {",
        "  $OperationValue = $_.PSObject.Properties['value']",
        (
            "  $_.name -eq 'DASHBOARD_OPERATIONS_ENABLED' "
            "-and $null -ne $OperationValue "
            "-and [string]$OperationValue.Value -eq 'true'"
        ),
        "}).Count -eq 1",
        (
            "$ServiceMaxScale = [string]$ServiceJson.metadata."
            "annotations.'run.googleapis.com/maxScale'"
        ),
        (
            "$RevisionMaxScale = [string]$ServiceJson.spec.template.metadata."
            "annotations.'autoscaling.knative.dev/maxScale'"
        ),
        (
            "$MaxScale = if ($ServiceMaxScale) "
            "{ $ServiceMaxScale } else { $RevisionMaxScale }"
        ),
        "$RoleBound = @($PolicyJson.bindings | Where-Object {",
        (
            "  $_.role -eq $OperatorRoleName -and $_.members "
            "-contains \"serviceAccount:$RuntimeServiceAccountEmail\""
        ),
        "}).Count -eq 1",
        "$AuditCreateOnly = @($BucketIam.bindings | Where-Object {",
        "  $ConditionProperty = $_.PSObject.Properties['condition']",
        (
            "  $ConditionTitle = if ($null -ne $ConditionProperty) "
            "{ [string]$ConditionProperty.Value.title } else { '' }"
        ),
        (
            "  $ConditionExpression = if ($null -ne $ConditionProperty) "
            "{ [string]$ConditionProperty.Value.expression } else { '' }"
        ),
        (
            "  $_.role -eq 'roles/storage.objectCreator' -and $_.members "
            "-contains \"serviceAccount:$RuntimeServiceAccountEmail\" -and "
            "$ConditionTitle -eq 'dashboard-audit-create-only' -and "
            "$ConditionExpression -eq $AuditExpression"
        ),
        "}).Count -ge 1",
        (
            "$PublicMembers = @($ServicePolicy.bindings | ForEach-Object { "
            "$_.members } | Where-Object { "
            "$_ -in @('allUsers', 'allAuthenticatedUsers') })"
        ),
        (
            "$IapMember = "
            "\"serviceAccount:service-$ProjectNumber@gcp-sa-iap.iam.gserviceaccount.com\""
        ),
        "$InvokerMembers = @($ServicePolicy.bindings | Where-Object {",
        (
            "  $_.role -eq 'roles/run.invoker' } | ForEach-Object { "
            "$_.members } | Sort-Object -Unique)"
        ),
        (
            "$IapOnlyInvoker = ($InvokerMembers.Count -eq 1 -and "
            "$InvokerMembers -contains $IapMember)"
        ),
        "$Status = if ($OperationsEnabled -and $MaxScale -eq '1' -and ",
        (
            "  $RoleBound -and $AuditCreateOnly -and "
            "$PublicMembers.Count -eq 0 -and $IapOnlyInvoker -and "
            "@($JobsJson).Count -eq 9 -and $NonCoreLiveCount -eq 0) "
            "{ 'PASS' } else { 'FAIL' }"
        ),
        "$Report = [ordered]@{",
        "  schema_version = 'dashboard_operations_verification.v1'",
        "  status = $Status",
        "  gcp_mutation_performed = $false",
        "  telegram_api_execution = $false",
        "  operations_enabled = $OperationsEnabled",
        "  max_instance_one = ($MaxScale -eq '1')",
        "  custom_role_bound = $RoleBound",
        "  audit_create_only = $AuditCreateOnly",
        "  public_principal_count = $PublicMembers.Count",
        "  iap_only_invoker = $IapOnlyInvoker",
        "  cloud_run_job_count = @($JobsJson).Count",
        "  non_core_live_count = $NonCoreLiveCount",
        "  raw_resource_payload_persisted = $false",
        "  secret_value_access_performed = $false",
        "}",
        "$Json = $Report | ConvertTo-Json -Depth 5",
        (
            "[System.IO.File]::WriteAllText($OutputPath, $Json, "
            "[System.Text.UTF8Encoding]::new($false))"
        ),
        "Write-Host \"verification_report: $OutputPath\"",
        "Write-Host \"status: $Status\"",
        "if ($Status -ne 'PASS') { throw 'Dashboard operations verification failed' }",
        "",
    ]
    return "\n".join(lines)
