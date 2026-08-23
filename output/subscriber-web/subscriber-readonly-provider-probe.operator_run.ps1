[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Project,
    [Parameter(Mandatory = $true)]
    [string]$Region,
    [string]$WebService = 'subscriber-web',
    [string]$CoreService = 'subscriber-core',
    [string]$CloudArmorPolicy = '',
    [string]$UrlMap = '',
    [string]$SslCertificate = '',
    [switch]$ConfirmReadOnly
)

$ErrorActionPreference = 'Stop'
if (-not $ConfirmReadOnly) {
    throw 'Use -ConfirmReadOnly to run the observation-only provider probe.'
}

function Invoke-ReadOnlyProbe {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Name,
        [Parameter(Mandatory = $true)]
        [string[]]$CommandArgs
    )
    $previousErrorActionPreference = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $output = @(& gcloud @CommandArgs 2>&1)
        $exitCode = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $previousErrorActionPreference
    }
    [pscustomobject]@{
        name = $Name
        exit_code = $exitCode
        observed_count = $output.Count
    }
}

$probes = @()
$probes += Invoke-ReadOnlyProbe 'project' @('config', 'get-value', 'project')
$probes += Invoke-ReadOnlyProbe 'web_service' @('run', 'services', 'describe', $WebService, '--project', $Project, '--region', $Region, '--format=json')
$probes += Invoke-ReadOnlyProbe 'core_service' @('run', 'services', 'describe', $CoreService, '--project', $Project, '--region', $Region, '--format=json')
$probes += Invoke-ReadOnlyProbe 'web_iam' @('run', 'services', 'get-iam-policy', $WebService, '--project', $Project, '--region', $Region, '--format=json')
$probes += Invoke-ReadOnlyProbe 'core_iam' @('run', 'services', 'get-iam-policy', $CoreService, '--project', $Project, '--region', $Region, '--format=json')
$probes += Invoke-ReadOnlyProbe 'iap' @('iap', 'settings', 'get', '--resource-type=iap_web', '--project', $Project, '--format=json')
if ($CloudArmorPolicy) {
    $probes += Invoke-ReadOnlyProbe 'cloud_armor' @('compute', 'security-policies', 'describe', $CloudArmorPolicy, '--project', $Project, '--format=json')
}
if ($UrlMap) {
    $probes += Invoke-ReadOnlyProbe 'url_map' @('compute', 'url-maps', 'describe', $UrlMap, '--project', $Project, '--format=json')
}
if ($SslCertificate) {
    $probes += Invoke-ReadOnlyProbe 'ssl_certificate' @('compute', 'ssl-certificates', 'describe', $SslCertificate, '--project', $Project, '--format=json')
}

$probes | ConvertTo-Json -Depth 4
