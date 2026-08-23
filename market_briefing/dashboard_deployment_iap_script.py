from __future__ import annotations


def build_dashboard_iap_access_script(header_lines: list[str]) -> str:
    lines = [
        "param([switch]$ConfirmIapAccess)",
        *header_lines,
        "if (-not $ConfirmIapAccess) { throw 'Use -ConfirmIapAccess after approval' }",
        "$AdminEmail = $env:DASHBOARD_ADMIN_EMAIL",
        "if ([string]::IsNullOrWhiteSpace($AdminEmail)) {",
        "  throw 'Set DASHBOARD_ADMIN_EMAIL in this PowerShell session'",
        "}",
        "if ($AdminEmail -notmatch '^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$') {",
        "  throw 'DASHBOARD_ADMIN_EMAIL is not a valid email address'",
        "}",
        "$AdminMember = \"user:$AdminEmail\"",
        (
            "gcloud services enable cloudresourcemanager.googleapis.com "
            "--project $Project --quiet"
        ),
        (
            "if ($LASTEXITCODE -ne 0) { "
            "throw 'Cloud Resource Manager API enablement failed' }"
        ),
        "$PolicyReady = $false",
        "$ExistingAccessMembers = @()",
        "for ($Attempt = 1; $Attempt -le 6; $Attempt++) {",
        "  $PreviousErrorActionPreference = $ErrorActionPreference",
        "  $ErrorActionPreference = 'Continue'",
        (
            "  $PolicyOutput = @(gcloud iap web get-iam-policy "
            "--project $Project --region $Region --resource-type=cloud-run "
            "--service=$Service --flatten='bindings[].members' "
            "--filter='bindings.role=roles/iap.httpsResourceAccessor' "
            "--format='value(bindings.members)' --quiet 2>$null)"
        ),
        "  $PolicyExitCode = $LASTEXITCODE",
        "  $ErrorActionPreference = $PreviousErrorActionPreference",
        "  if ($PolicyExitCode -eq 0) {",
        "    $ExistingAccessMembers = $PolicyOutput",
        "    $PolicyReady = $true",
        "    break",
        "  }",
        "  if ($Attempt -lt 6) { Start-Sleep -Seconds 5 }",
        "}",
        "if (-not $PolicyReady) { throw 'Dashboard IAP policy precheck failed' }",
        (
            "$UnexpectedAccessMembers = @($ExistingAccessMembers | "
            "Where-Object { $_ -ne $AdminMember })"
        ),
        "if ($UnexpectedAccessMembers.Count -gt 0) {",
        "  throw 'Unexpected existing Dashboard IAP access member'",
        "}",
        "if ($ExistingAccessMembers -notcontains $AdminMember) {",
        (
            "  gcloud iap web add-iam-policy-binding --project $Project "
            "--region $Region --resource-type=cloud-run --service=$Service "
            "--member=$AdminMember --role=roles/iap.httpsResourceAccessor "
            "--quiet | Out-Null"
        ),
        (
            "  if ($LASTEXITCODE -ne 0) { "
            "throw 'Dashboard IAP user grant failed' }"
        ),
        "}",
        "$VerifiedAccessMembers = @()",
        "for ($Attempt = 1; $Attempt -le 6; $Attempt++) {",
        (
            "  $VerifiedAccessMembers = @(gcloud iap web get-iam-policy "
            "--project $Project --region $Region --resource-type=cloud-run "
            "--service=$Service --flatten='bindings[].members' "
            "--filter='bindings.role=roles/iap.httpsResourceAccessor' "
            "--format='value(bindings.members)' --quiet)"
        ),
        "  if ($LASTEXITCODE -ne 0) {",
        "    throw 'Dashboard IAP policy verification failed'",
        "  }",
        (
            "  if ($VerifiedAccessMembers.Count -eq 1 -and "
            "$VerifiedAccessMembers[0] -eq $AdminMember) {"
        ),
        "    break",
        "  }",
        "  if ($Attempt -lt 6) { Start-Sleep -Seconds 5 }",
        "}",
        (
            "if ($VerifiedAccessMembers.Count -ne 1 -or "
            "$VerifiedAccessMembers[0] -ne $AdminMember) {"
        ),
        "  throw 'Dashboard IAP access must contain exactly one approved admin'",
        "}",
        (
            "Write-Output "
            "'Dashboard IAP access granted to the runtime-supplied admin identity'"
        ),
        "",
    ]
    return "\n".join(lines)


def build_dashboard_iap_revoke_script(header_lines: list[str]) -> str:
    lines = [
        "param([switch]$ConfirmIapRevoke)",
        *header_lines,
        "if (-not $ConfirmIapRevoke) { throw 'Use -ConfirmIapRevoke after approval' }",
        "$AdminEmail = $env:DASHBOARD_ADMIN_EMAIL",
        "if ([string]::IsNullOrWhiteSpace($AdminEmail)) {",
        "  throw 'Set DASHBOARD_ADMIN_EMAIL in this PowerShell session'",
        "}",
        "if ($AdminEmail -notmatch '^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$') {",
        "  throw 'DASHBOARD_ADMIN_EMAIL is not a valid email address'",
        "}",
        "$AdminMember = \"user:$AdminEmail\"",
        (
            "$ExistingAccessMembers = @(gcloud iap web get-iam-policy "
            "--project $Project --region $Region --resource-type=cloud-run "
            "--service=$Service --flatten='bindings[].members' "
            "--filter='bindings.role=roles/iap.httpsResourceAccessor' "
            "--format='value(bindings.members)' --quiet)"
        ),
        (
            "if ($LASTEXITCODE -ne 0) { "
            "throw 'Dashboard IAP revoke precheck failed' }"
        ),
        (
            "$UnexpectedAccessMembers = @($ExistingAccessMembers | "
            "Where-Object { $_ -ne $AdminMember })"
        ),
        "if ($UnexpectedAccessMembers.Count -gt 0) {",
        "  throw 'Unexpected existing Dashboard IAP access member'",
        "}",
        "if ($ExistingAccessMembers -contains $AdminMember) {",
        (
            "  gcloud iap web remove-iam-policy-binding --project $Project "
            "--region $Region --resource-type=cloud-run --service=$Service "
            "--member=$AdminMember --role=roles/iap.httpsResourceAccessor "
            "--quiet | Out-Null"
        ),
        (
            "  if ($LASTEXITCODE -ne 0) { "
            "throw 'Dashboard IAP user revoke failed' }"
        ),
        "}",
        "$VerifiedAccessMembers = @()",
        "for ($Attempt = 1; $Attempt -le 6; $Attempt++) {",
        (
            "  $VerifiedAccessMembers = @(gcloud iap web get-iam-policy "
            "--project $Project --region $Region --resource-type=cloud-run "
            "--service=$Service --flatten='bindings[].members' "
            "--filter='bindings.role=roles/iap.httpsResourceAccessor' "
            "--format='value(bindings.members)' --quiet)"
        ),
        "  if ($LASTEXITCODE -ne 0) {",
        "    throw 'Dashboard IAP revoke verification failed'",
        "  }",
        "  if ($VerifiedAccessMembers.Count -eq 0) { break }",
        "  if ($Attempt -lt 6) { Start-Sleep -Seconds 5 }",
        "}",
        "if ($VerifiedAccessMembers.Count -ne 0) {",
        "  throw 'Dashboard IAP access revoke did not converge to zero members'",
        "}",
        "Write-Output 'Dashboard IAP administrator access revoked'",
        "",
    ]
    return "\n".join(lines)
