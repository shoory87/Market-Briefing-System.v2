from __future__ import annotations


def build_admin_chat_discovery_registration(project_id: str) -> str:
    lines = [
        "param([switch]$ConfirmTelegramLookupAndSecretRegistration)",
        "$ErrorActionPreference = 'Stop'",
        "Set-StrictMode -Version Latest",
        f"$ProjectId = '{project_id}'",
        "$BotTokenSecret = 'TELEGRAM_BOT_TOKEN'",
        "$AdminChatSecret = 'TELEGRAM_ADMIN_CHAT_ID'",
        (
            "if (-not $ConfirmTelegramLookupAndSecretRegistration) "
            "{ throw 'Explicit Telegram lookup and Secret registration "
            "approval is required.' }"
        ),
        "$SecretInventory = @(gcloud.cmd secrets list --project $ProjectId "
        "--format='value(name)' 2>$null)",
        "if ($LASTEXITCODE -ne 0) {",
        "  throw 'Admin Chat Secret resource precheck failed.'",
        "}",
        (
            "$AdminChatSecretExists = @($SecretInventory | Where-Object "
            "{ $_ -eq $AdminChatSecret }).Count -eq 1"
        ),
        "$SecretInventory = $null",
        "if ($AdminChatSecretExists) {",
        (
            "  $ExistingVersions = @(gcloud.cmd secrets versions list "
            "$AdminChatSecret --project $ProjectId "
            "--filter='state=ENABLED' --format='value(name)' 2>$null)"
        ),
        "  if ($LASTEXITCODE -ne 0) {",
        "    throw 'Admin Chat Secret version precheck failed.'",
        "  }",
        "  if ($ExistingVersions.Count -gt 0) {",
        (
            "    throw 'TELEGRAM_ADMIN_CHAT_ID enabled version already exists; "
            "refusing to overwrite.'"
        ),
        "  }",
        "}",
        "$BotTokenLines = @(gcloud.cmd secrets versions access latest "
        "--secret=TELEGRAM_BOT_TOKEN --project $ProjectId 2>$null)",
        "if ($LASTEXITCODE -ne 0 -or $BotTokenLines.Count -lt 1) {",
        "  throw 'Bot Token Secret access failed.'",
        "}",
        "$BotToken = ($BotTokenLines -join '').Trim()",
        "$BotTokenLines = $null",
        "if ($BotToken -notmatch '^[0-9]{8,12}:[A-Za-z0-9_-]{30,80}$') {",
        "  $BotToken = $null",
        "  throw 'Bot Token contract validation failed.'",
        "}",
        "$IdentityPayload = $null",
        "$IdentityResponse = $null",
        "$BotUsername = $null",
        "$IdentityUri = $null",
        "$UpdatesUri = $null",
        "$Payload = $null",
        "$Response = $null",
        "$Updates = @()",
        "$PrivateMessages = @()",
        "$ChatId = $null",
        "$SecureChatId = $null",
        "$Bstr = [IntPtr]::Zero",
        "$PlainChatId = $null",
        "$Process = $null",
        "$Client = $null",
        "$Handler = $null",
        "try {",
        "  Add-Type -AssemblyName System.Net.Http",
        "  $Handler = [System.Net.Http.HttpClientHandler]::new()",
        "  $Client = [System.Net.Http.HttpClient]::new($Handler)",
        "  $Client.Timeout = [TimeSpan]::FromSeconds(15)",
        (
            "  $IdentityUri = "
            "\"https://api.telegram.org/bot$BotToken/getMe\""
        ),
        (
            "  $UpdatesUri = "
            "\"https://api.telegram.org/bot$BotToken/getUpdates"
            "?offset=-100&limit=100&timeout=0\""
        ),
        "  $BotToken = $null",
        "  try {",
        (
            "    $IdentityPayload = "
            "$Client.GetStringAsync($IdentityUri).GetAwaiter().GetResult()"
        ),
        "  } catch {",
        "    throw 'Telegram getMe request failed.'",
        "  }",
        "  $IdentityResponse = $IdentityPayload | ConvertFrom-Json",
        "  $IdentityPayload = $null",
        (
            "  if ($IdentityResponse.ok -ne $true) "
            "{ throw 'Telegram bot identity response was not OK.' }"
        ),
        "  $BotUsername = [string]$IdentityResponse.result.username",
        "  $IdentityResponse = $null",
        "  if ($BotUsername -notmatch '^[A-Za-z0-9_]{5,32}$') {",
        "    throw 'Configured Telegram bot has no valid public username.'",
        "  }",
        "  Write-Host \"Configured bot: @$BotUsername\"",
        "  Write-Host \"Open this exact private chat: https://t.me/$BotUsername\"",
        (
            "  $Marker = 'admin-alert-setup-' + "
            "[Guid]::NewGuid().ToString('N').Substring(0, 12)"
        ),
        "  Write-Host 'Send this exact marker to that bot private chat:'",
        "  Write-Host $Marker",
        "  [void](Read-Host 'After sending the marker, press Enter')",
        (
            "  Write-Warning 'This one-time lookup reads the latest 100 "
            "updates and confirms older pending updates.'"
        ),
        "  try {",
        (
            "    $Payload = "
            "$Client.GetStringAsync($UpdatesUri).GetAwaiter().GetResult()"
        ),
        "  } catch {",
        "    throw 'Telegram getUpdates request failed.'",
        "  }",
        "  $Response = $Payload | ConvertFrom-Json",
        "  $Payload = $null",
        "  if ($Response.ok -ne $true) { throw 'Telegram response was not OK.' }",
        "  $Updates = @($Response.result)",
        "  $PrivateMessages = @($Updates | ForEach-Object {",
        "    if ($null -ne $_.message -and",
        "        $_.message.chat.type -eq 'private') { $_.message }",
        "  })",
        "  $Matches = @($PrivateMessages | Where-Object {",
        "    $_.text -eq $Marker",
        "  })",
        (
            "  $ChatIds = @($Matches | ForEach-Object "
            "{ [string]$_.chat.id } | Sort-Object -Unique)"
        ),
        "  $Matches = $null",
        "  $Response = $null",
        "  if ($ChatIds.Count -ne 1) {",
        (
            "    throw \"Fresh private marker was not found uniquely "
            "(updates=$($Updates.Count), "
            "private_messages=$($PrivateMessages.Count), "
            "matching_chats=$($ChatIds.Count)).\""
        ),
        "  }",
        "  $ChatId = $ChatIds[0]",
        "  $ChatIds = $null",
        "  if ($ChatId -notmatch '^-?[0-9]{5,20}$') {",
        "    throw 'Discovered Telegram Chat ID was not numeric.'",
        "  }",
        (
            "  $SecureChatId = ConvertTo-SecureString $ChatId "
            "-AsPlainText -Force"
        ),
        "  $ChatId = $null",
        (
            "  $Bstr = "
            "[Runtime.InteropServices.Marshal]::SecureStringToBSTR($SecureChatId)"
        ),
        (
            "  $PlainChatId = "
            "[Runtime.InteropServices.Marshal]::PtrToStringBSTR($Bstr)"
        ),
        "  if (-not $AdminChatSecretExists) {",
        (
            "    gcloud.cmd secrets create $AdminChatSecret "
            "--project $ProjectId "
            "--replication-policy=automatic --quiet | Out-Null"
        ),
        (
            "    if ($LASTEXITCODE -ne 0) "
            "{ throw 'Admin Chat Secret resource creation failed.' }"
        ),
        "  }",
        "  $StartInfo = [System.Diagnostics.ProcessStartInfo]::new()",
        "  $StartInfo.FileName = $env:ComSpec",
        (
            "  $StartInfo.Arguments = "
            "\"/d /c gcloud.cmd secrets versions add "
            "TELEGRAM_ADMIN_CHAT_ID --project=$ProjectId "
            "--data-file=- --quiet\""
        ),
        "  $StartInfo.UseShellExecute = $false",
        "  $StartInfo.CreateNoWindow = $true",
        "  $StartInfo.RedirectStandardInput = $true",
        "  $StartInfo.RedirectStandardOutput = $true",
        "  $StartInfo.RedirectStandardError = $true",
        "  $Process = [System.Diagnostics.Process]::new()",
        "  $Process.StartInfo = $StartInfo",
        "  if (-not $Process.Start()) { throw 'Secret version process failed.' }",
        "  $Process.StandardInput.Write($PlainChatId)",
        "  $Process.StandardInput.Close()",
        "  $Process.StandardOutput.ReadToEnd() | Out-Null",
        "  $Process.StandardError.ReadToEnd() | Out-Null",
        "  $Process.WaitForExit()",
        (
            "  if ($Process.ExitCode -ne 0) "
            "{ throw 'Admin Chat Secret version creation failed.' }"
        ),
        "} finally {",
        "  $BotToken = $null",
        "  $IdentityPayload = $null",
        "  $IdentityResponse = $null",
        "  $BotUsername = $null",
        "  $IdentityUri = $null",
        "  $UpdatesUri = $null",
        "  $Payload = $null",
        "  $Response = $null",
        "  $Updates = @()",
        "  $PrivateMessages = @()",
        "  $Marker = $null",
        "  $ChatId = $null",
        "  $PlainChatId = $null",
        "  if ($null -ne $Process) { $Process.Dispose() }",
        "  if ($Bstr -ne [IntPtr]::Zero) {",
        "    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($Bstr)",
        "  }",
        "  if ($null -ne $SecureChatId) { $SecureChatId.Dispose() }",
        "  if ($null -ne $Client) { $Client.Dispose() }",
        "  if ($null -ne $Handler) { $Handler.Dispose() }",
        "}",
        "$EnabledVersions = @(gcloud.cmd secrets versions list $AdminChatSecret "
        "--project $ProjectId --filter='state=ENABLED' "
        "--format='value(name)' 2>$null)",
        "if ($LASTEXITCODE -ne 0 -or $EnabledVersions.Count -lt 1) {",
        "  throw 'Admin Chat Secret verification failed.'",
        "}",
        "Write-Output 'telegram_lookup_performed: true'",
        "Write-Output 'admin_chat_secret_registered: true'",
        "Write-Output 'secret_value_output: false'",
        "Write-Output 'raw_telegram_response_persisted: false'",
    ]
    return "\n".join(lines) + "\n"
