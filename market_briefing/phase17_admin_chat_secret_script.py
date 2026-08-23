from __future__ import annotations


def build_admin_chat_secret_registration(project_id: str) -> str:
    lines = [
        "param([switch]$ConfirmSecretRegistration)",
        "$ErrorActionPreference = 'Stop'",
        "Set-StrictMode -Version Latest",
        f"$ProjectId = '{project_id}'",
        "$SecretName = 'TELEGRAM_ADMIN_CHAT_ID'",
        (
            "if (-not $ConfirmSecretRegistration) "
            "{ throw 'Explicit Secret registration approval is required.' }"
        ),
        "$SecretInventory = @(gcloud.cmd secrets list --project $ProjectId "
        "--format='value(name)' 2>$null)",
        "if ($LASTEXITCODE -ne 0) {",
        "  throw 'Secret resource precheck failed.'",
        "}",
        (
            "$SecretExists = @($SecretInventory | Where-Object "
            "{ $_ -eq $SecretName }).Count -eq 1"
        ),
        "$SecretInventory = $null",
        "if ($SecretExists) {",
        (
            "  $EnabledVersions = @(gcloud.cmd secrets versions list "
            "$SecretName --project $ProjectId --filter='state=ENABLED' "
            "--format='value(name)' 2>$null)"
        ),
        "  if ($LASTEXITCODE -ne 0) {",
        "    throw 'Enabled Secret version precheck failed.'",
        "  }",
        "  if ($EnabledVersions.Count -gt 0) {",
        (
            "    throw 'TELEGRAM_ADMIN_CHAT_ID enabled version already exists; "
            "refusing to overwrite.'"
        ),
        "  }",
        "}",
        "if (-not $SecretExists) {",
        (
            "  gcloud.cmd secrets create $SecretName --project $ProjectId "
            "--replication-policy=automatic --quiet | Out-Null"
        ),
        "  if ($LASTEXITCODE -ne 0) { throw 'Secret resource creation failed.' }",
        "}",
        (
            "$SecureValue = Read-Host -AsSecureString "
            "'Enter private administrator Telegram numeric Chat ID'"
        ),
        "$Bstr = [IntPtr]::Zero",
        "$PlainText = $null",
        "$Process = $null",
        "try {",
        (
            "  $Bstr = "
            "[Runtime.InteropServices.Marshal]::SecureStringToBSTR($SecureValue)"
        ),
        (
            "  $PlainText = "
            "[Runtime.InteropServices.Marshal]::PtrToStringBSTR($Bstr)"
        ),
        "  if ($PlainText -notmatch '^-?[0-9]{5,20}$') {",
        "    throw 'Administrator Chat ID must be a numeric Telegram chat ID.'",
        "  }",
        "  $StartInfo = [System.Diagnostics.ProcessStartInfo]::new()",
        "  $StartInfo.FileName = $env:ComSpec",
        (
            "  $StartInfo.Arguments = "
            "\"/d /c gcloud.cmd secrets versions add TELEGRAM_ADMIN_CHAT_ID "
            "--project=$ProjectId --data-file=- --quiet\""
        ),
        "  $StartInfo.UseShellExecute = $false",
        "  $StartInfo.CreateNoWindow = $true",
        "  $StartInfo.RedirectStandardInput = $true",
        "  $StartInfo.RedirectStandardOutput = $true",
        "  $StartInfo.RedirectStandardError = $true",
        "  $Process = [System.Diagnostics.Process]::new()",
        "  $Process.StartInfo = $StartInfo",
        "  if (-not $Process.Start()) { throw 'Secret version process failed.' }",
        "  $Process.StandardInput.Write($PlainText)",
        "  $Process.StandardInput.Close()",
        "  $Process.StandardOutput.ReadToEnd() | Out-Null",
        "  $Process.StandardError.ReadToEnd() | Out-Null",
        "  $Process.WaitForExit()",
        "  if ($Process.ExitCode -ne 0) { throw 'Secret version creation failed.' }",
        "} finally {",
        "  $PlainText = $null",
        "  if ($null -ne $Process) { $Process.Dispose() }",
        "  if ($Bstr -ne [IntPtr]::Zero) {",
        "    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($Bstr)",
        "  }",
        "  $SecureValue.Dispose()",
        "}",
        "$EnabledVersions = @(gcloud.cmd secrets versions list $SecretName "
        "--project $ProjectId --filter='state=ENABLED' "
        "--format='value(name)' 2>$null)",
        "if ($LASTEXITCODE -ne 0 -or $EnabledVersions.Count -lt 1) {",
        "  throw 'Enabled Secret version verification failed.'",
        "}",
        "Write-Output 'enabled_secret_version_present: true'",
        "Write-Output 'secret_value_output: false'",
        "Write-Output 'project_file_storage: false'",
    ]
    return "\n".join(lines) + "\n"
