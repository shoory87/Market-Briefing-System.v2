[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Project,
    [Parameter(Mandatory = $true)]
    [string]$SecretName,
    [Parameter(Mandatory = $true)]
    [string]$ServiceAccount
)

$ErrorActionPreference = 'Stop'
$temporaryPath = [System.IO.Path]::GetTempFileName()
try {
    gcloud secrets versions access latest --secret=$SecretName --project=$Project --impersonate-service-account=$ServiceAccount --out-file=$temporaryPath | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw "secret_access_failed:$SecretName"
    }
    $size = (Get-Item -LiteralPath $temporaryPath).Length
    if ($size -lt 32) {
        throw "secret_size_invalid:$SecretName"
    }
    Write-Output "PASS secret access: $SecretName ($size bytes)"
}
finally {
    Remove-Item -LiteralPath $temporaryPath -Force -ErrorAction SilentlyContinue
}
