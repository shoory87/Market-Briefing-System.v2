[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Project,
    [Parameter(Mandatory = $true)]
    [string]$SecretName
)

$ErrorActionPreference = 'Stop'
$temporaryPath = [System.IO.Path]::GetTempFileName()
try {
    $bytes = New-Object byte[] 32
    $generator = New-Object System.Security.Cryptography.RNGCryptoServiceProvider
    try {
        $generator.GetBytes($bytes)
    }
    finally {
        $generator.Dispose()
    }
    [System.IO.File]::WriteAllBytes($temporaryPath, $bytes)
    gcloud secrets versions add $SecretName --project $Project --data-file=$temporaryPath | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw "secret_version_add_failed:$SecretName"
    }
    Write-Output "PASS secret version added: $SecretName"
}
finally {
    Remove-Item -LiteralPath $temporaryPath -Force -ErrorAction SilentlyContinue
}
