from __future__ import annotations


def iap_access_guard_lines() -> list[str]:
    return [
        "$AdminEmail = $env:DASHBOARD_ADMIN_EMAIL",
        (
            "if ([string]::IsNullOrWhiteSpace($AdminEmail)) { "
            "throw 'DASHBOARD_ADMIN_EMAIL is required for verification' }"
        ),
        "$ExpectedAdminMember = \"user:$AdminEmail\"",
        (
            "$IapPolicy = gcloud iap web get-iam-policy --project $Project "
            "--region $Region --resource-type=cloud-run --service=$Service "
            "--format=json | ConvertFrom-Json"
        ),
        "if ($LASTEXITCODE -ne 0) { throw 'Dashboard IAP policy lookup failed' }",
        (
            "$IapAccessMembers = @($IapPolicy.bindings | Where-Object { "
            "$_.role -eq 'roles/iap.httpsResourceAccessor' } | "
            "ForEach-Object { $_.members } | Sort-Object -Unique)"
        ),
        (
            "if ($IapAccessMembers.Count -ne 1 -or "
            "$IapAccessMembers -notcontains $ExpectedAdminMember) { "
            "throw 'IAP access must be limited to the approved admin' }"
        ),
        (
            "$ProjectInfo = gcloud projects describe $Project "
            "--format=json | ConvertFrom-Json"
        ),
        (
            "if ($LASTEXITCODE -ne 0) { "
            "throw 'active administrator organization check failed' }"
        ),
        "$ParentProperty = $ProjectInfo.PSObject.Properties['parent']",
        "$AdminDomain = ($AdminEmail -split '@')[-1]",
        "$AdminIsExternal = $true",
        (
            "if ($null -ne $ParentProperty -and "
            "[string]$ParentProperty.Value.type -eq 'organization') {"
        ),
        (
            "  $Organization = gcloud organizations describe "
            "$ParentProperty.Value.id --format=json | ConvertFrom-Json"
        ),
        (
            "  if ($LASTEXITCODE -ne 0) { "
            "throw 'active administrator organization check failed' }"
        ),
        (
            "  $OrganizationDomainProperty = "
            "$Organization.PSObject.Properties['displayName']"
        ),
        (
            "  if ($null -eq $OrganizationDomainProperty) { "
            "throw 'active administrator organization check failed' }"
        ),
        (
            "  $AdminIsExternal = -not $AdminDomain.Equals("
            "[string]$OrganizationDomainProperty.Value, "
            "[System.StringComparison]::OrdinalIgnoreCase)"
        ),
        "}",
        "$CustomOauthClientConfigured = $false",
        "if ($AdminIsExternal) {",
        (
            "  $ProjectIapSettings = gcloud iap settings get --project $Project "
            "--resource-type=iap_web --format=json | ConvertFrom-Json"
        ),
        (
            "  if ($LASTEXITCODE -ne 0) { "
            "throw 'Project IAP settings lookup failed' }"
        ),
        (
            "  $ServiceIapSettings = gcloud iap settings get --project $Project "
            "--region $Region --resource-type=cloud-run --service=$Service "
            "--format=json | ConvertFrom-Json"
        ),
        (
            "  if ($LASTEXITCODE -ne 0) { "
            "throw 'Service IAP settings lookup failed' }"
        ),
        "  foreach ($Settings in @($ProjectIapSettings, $ServiceIapSettings)) {",
        (
            "    $AccessProperty = "
            "$Settings.PSObject.Properties['accessSettings']"
        ),
        "    if ($null -eq $AccessProperty) { continue }",
        (
            "    $OauthProperty = "
            "$AccessProperty.Value.PSObject.Properties['oauthSettings']"
        ),
        "    if ($null -eq $OauthProperty) { continue }",
        (
            "    $ClientIdProperty = "
            "$OauthProperty.Value.PSObject.Properties['clientId']"
        ),
        (
            "    if ($null -ne $ClientIdProperty -and "
            "-not [string]::IsNullOrWhiteSpace([string]$ClientIdProperty.Value)) {"
        ),
        "      $CustomOauthClientConfigured = $true",
        "      break",
        "    }",
        "  }",
        "  if (-not $CustomOauthClientConfigured) {",
        "    $BlockedReport = [ordered]@{",
        "      schema_version = 'dashboard_deployment_report.v1'",
        "      phase = 'phase16_dashboard_read_only_deployment'",
        "      status = 'NEEDS_REVIEW'",
        "      verified_at_utc = (Get-Date).ToUniversalTime().ToString('o')",
        "      verification_started_at_utc = $VerificationStartedAt",
        "      project_id = $Project",
        "      region = $Region",
        "      service_name = $Service",
        "      iap_enabled = $true",
        "      single_admin_iap_access = $true",
        "      custom_oauth_required = $true",
        "      custom_oauth_configured = $false",
        "      blocker = 'external_admin_custom_oauth_required'",
        "      oauth_client_secret_stored = $false",
        "      gcp_mutation_performed = $false",
        "      telegram_api_execution = $false",
        "    }",
        "    $BlockedJson = $BlockedReport | ConvertTo-Json -Depth 4",
        (
            "    [System.IO.File]::WriteAllText("
            "$ReportPath, $BlockedJson, "
            "[System.Text.UTF8Encoding]::new($false))"
        ),
        "    throw 'External IAP administrator requires custom OAuth'",
        "  }",
        "}",
    ]
