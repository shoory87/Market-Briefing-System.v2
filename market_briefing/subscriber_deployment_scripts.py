"""Render non-executable review material for a separately approved rollout."""
from __future__ import annotations

import json

from .subscriber_deployment_plan import SubscriberDeploymentPlan


def render_review_manifest(plan: SubscriberDeploymentPlan) -> str:
    """Serialize the value-free plan; this function has no cloud SDK dependency."""

    return json.dumps(plan.model_dump(mode="json"), indent=2, sort_keys=True) + "\n"


def render_operator_bundle(plan: SubscriberDeploymentPlan) -> str:
    """Return Markdown review notes, never an executable shell script."""

    grants = "\n".join(
        f"- `{grant.service_account}` → `{grant.resource}`: {', '.join(grant.roles)}"
        for grant in plan.service_accounts
    )
    return f"""# Subscriber Web Phase 23 operator review bundle

**OPERATOR-RUN — APPROVAL-REQUIRED — NOT EXECUTABLE.**

No command in this document is executed by this package. A separately approved
operator must replace `IMAGE_DIGEST_REQUIRED`, review every planned IAM/DNS/load
balancer change, and use their controlled change process.

## Required immutable image inputs

- Web: `{plan.web_image}`
- Core: `{plan.core_image}`

## Proposed service identities

{grants}

## Review-only command shapes (comments, deliberately non-executable)

```text
# gcloud run deploy <service> --image <immutable-digest> --no-default-url
# gcloud run services add-iam-policy-binding <core-service> --member <approved-service-account>
# gcloud compute url-maps update <approved-map> --host-rule <approved-host>
```

Core has no `allUsers` invoker. Web has no Firestore, artifact-storage, audit,
or HMAC-secret grant. No Telegram, email, payment, or social integration is in
scope. Generated design-time counters remain zero.
"""


def render_readonly_probe(plan: SubscriberDeploymentPlan) -> str:
    """Render a guarded PowerShell probe that observes provider state only."""

    return f"""[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Project,
    [Parameter(Mandatory = $true)]
    [string]$Region,
    [string]$WebService = '{plan.web_service}',
    [string]$CoreService = '{plan.core_service}',
    [string]$CloudArmorPolicy = '',
    [string]$UrlMap = '',
    [string]$SslCertificate = '',
    [switch]$ConfirmReadOnly
)

$ErrorActionPreference = 'Stop'
if (-not $ConfirmReadOnly) {{
    throw 'Use -ConfirmReadOnly to run the observation-only provider probe.'
}}

function Invoke-ReadOnlyProbe {{
    param(
        [Parameter(Mandatory = $true)]
        [string]$Name,
        [Parameter(Mandatory = $true)]
        [string[]]$CommandArgs
    )
    $previousErrorActionPreference = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {{
        $output = @(& gcloud @CommandArgs 2>&1)
        $exitCode = $LASTEXITCODE
    }}
    finally {{
        $ErrorActionPreference = $previousErrorActionPreference
    }}
    [pscustomobject]@{{
        name = $Name
        exit_code = $exitCode
        observed_count = $output.Count
    }}
}}

$probes = @()
$probes += Invoke-ReadOnlyProbe 'project' @('config', 'get-value', 'project')
$probes += Invoke-ReadOnlyProbe 'web_service' @('run', 'services', 'describe', $WebService, '--project', $Project, '--region', $Region, '--format=json')
$probes += Invoke-ReadOnlyProbe 'core_service' @('run', 'services', 'describe', $CoreService, '--project', $Project, '--region', $Region, '--format=json')
$probes += Invoke-ReadOnlyProbe 'web_iam' @('run', 'services', 'get-iam-policy', $WebService, '--project', $Project, '--region', $Region, '--format=json')
$probes += Invoke-ReadOnlyProbe 'core_iam' @('run', 'services', 'get-iam-policy', $CoreService, '--project', $Project, '--region', $Region, '--format=json')
$probes += Invoke-ReadOnlyProbe 'iap' @('iap', 'settings', 'get', '--resource-type=iap_web', '--project', $Project, '--format=json')
if ($CloudArmorPolicy) {{
    $probes += Invoke-ReadOnlyProbe 'cloud_armor' @('compute', 'security-policies', 'describe', $CloudArmorPolicy, '--project', $Project, '--format=json')
}}
if ($UrlMap) {{
    $probes += Invoke-ReadOnlyProbe 'url_map' @('compute', 'url-maps', 'describe', $UrlMap, '--project', $Project, '--format=json')
}}
if ($SslCertificate) {{
    $probes += Invoke-ReadOnlyProbe 'ssl_certificate' @('compute', 'ssl-certificates', 'describe', $SslCertificate, '--project', $Project, '--format=json')
}}

$probes | ConvertTo-Json -Depth 4
"""
