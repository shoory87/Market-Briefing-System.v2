from __future__ import annotations

from dataclasses import dataclass

from .phase17_admin_alert_safety_restore_script import (
    wrap_deploy_with_safety_restore,
)


@dataclass(frozen=True, slots=True)
class AdminAlertScriptContext:
    project_id: str
    region: str
    image_uri: str
    bucket_name: str
    service_name: str
    topic_name: str
    subscription_name: str


def build_admin_alert_precheck(context: AdminAlertScriptContext) -> str:
    return _script(
        [
            "$ErrorActionPreference = 'Stop'",
            *_silent_gcloud_helper(),
            *_variables(context),
            "Write-Host '=== Phase 17A read-only precheck ==='",
            "$ProjectProbe = Invoke-SilentGcloud { gcloud projects describe $ProjectId --format='value(projectId)' }",
            "if ($ProjectProbe.ExitCode -ne 0) { throw 'Project precheck failed.' }",
            "foreach ($Secret in @('TELEGRAM_BOT_TOKEN','TELEGRAM_ADMIN_CHAT_ID')) {",
            "  $SecretProbe = Invoke-SilentGcloud { gcloud secrets versions list $Secret --project $ProjectId --filter='state=ENABLED' --format='value(name)' }",
            "  if ($SecretProbe.ExitCode -ne 0 -or @($SecretProbe.Output).Count -lt 1) { throw \"Enabled secret version missing: $Secret\" }",
            "}",
            "$ServiceProbe = Invoke-SilentGcloud { gcloud run services list --region $Region --project $ProjectId --filter=\"metadata.name=$Service\" --format='value(metadata.name)' }",
            "$TopicProbe = Invoke-SilentGcloud { gcloud pubsub topics list --project $ProjectId --filter=\"name:$Topic\" --format='value(name)' }",
            "$SubscriptionProbe = Invoke-SilentGcloud { gcloud pubsub subscriptions list --project $ProjectId --filter=\"name:$Subscription\" --format='value(name)' }",
            "$PolicyProbe = Invoke-SilentGcloud { gcloud monitoring policies list --project $ProjectId --filter=\"userLabels.phase='phase17'\" --format='value(name)' }",
            "if ($ServiceProbe.ExitCode -ne 0 -or $TopicProbe.ExitCode -ne 0 -or $SubscriptionProbe.ExitCode -ne 0 -or $PolicyProbe.ExitCode -ne 0) { throw 'Resource precheck failed.' }",
            "Write-Host \"existing_phase17_alert_policy_count: $(@($PolicyProbe.Output).Count)\"",
            "Write-Host 'secret values were not accessed or printed.'",
        ]
    )


def build_admin_alert_build(context: AdminAlertScriptContext) -> str:
    return _script(
        [
            "param([switch]$ConfirmBuild)",
            "$ErrorActionPreference = 'Stop'",
            *_silent_gcloud_helper(),
            *_variables(context),
            "if (-not $ConfirmBuild) { throw 'Explicit -ConfirmBuild approval is required.' }",
            "$BuildProbe = Invoke-SilentGcloud { gcloud builds submit . --project $ProjectId --tag $Image }",
            "if ($BuildProbe.ExitCode -ne 0) { throw 'Cloud Build failed.' }",
            "Write-Host \"built_image: $Image\"",
        ]
    )


def build_admin_alert_deploy(context: AdminAlertScriptContext) -> str:
    return wrap_deploy_with_safety_restore(
        _script(
        [
            "param([switch]$ConfirmIamAndSecretBindings)",
            "$ErrorActionPreference = 'Stop'",
            *_silent_gcloud_helper(),
            *_variables(context),
            "if (-not $ConfirmIamAndSecretBindings) { throw 'Explicit IAM and Secret binding approval is required.' }",
            "$RelayAccountId = 'market-briefing-alert-relay'",
            "$PushAccountId = 'market-briefing-alert-push'",
            "$RelayAccount = \"$RelayAccountId@$ProjectId.iam.gserviceaccount.com\"",
            "$PushAccount = \"$PushAccountId@$ProjectId.iam.gserviceaccount.com\"",
            "$ProjectProbe = Invoke-SilentGcloud { gcloud projects describe $ProjectId --format='value(projectNumber)' }",
            "$ProjectNumber = @($ProjectProbe.Output)[0]",
            "if ($ProjectProbe.ExitCode -ne 0 -or -not $ProjectNumber) { throw 'Cannot resolve project number.' }",
            "$MonitoringAgent = \"service-$ProjectNumber@gcp-sa-monitoring-notification.iam.gserviceaccount.com\"",
            "$PubSubAgent = \"service-$ProjectNumber@gcp-sa-pubsub.iam.gserviceaccount.com\"",
            "foreach ($Secret in @('TELEGRAM_BOT_TOKEN','TELEGRAM_ADMIN_CHAT_ID')) {",
            "  $SecretProbe = Invoke-SilentGcloud { gcloud secrets versions list $Secret --project $ProjectId --filter='state=ENABLED' --format='value(name)' }",
            "  if ($SecretProbe.ExitCode -ne 0 -or @($SecretProbe.Output).Count -lt 1) { throw \"Enabled secret version missing: $Secret\" }",
            "}",
            "$ApiProbe = Invoke-SilentGcloud { gcloud services enable run.googleapis.com pubsub.googleapis.com monitoring.googleapis.com secretmanager.googleapis.com iamcredentials.googleapis.com --project $ProjectId }",
            "if ($ApiProbe.ExitCode -ne 0) { throw 'Required API enablement failed.' }",
            *_service_account_lines(),
            "$MutationStarted = $true",
            *_secret_binding_lines(),
            *_storage_binding_lines(),
            *_topic_lines(),
            *_service_deploy_lines(),
            *_channel_lines(),
            *_monitoring_publisher_lines(),
            *_subscription_lines(),
            *_policy_lines(),
            "Write-Host 'Phase 17A resources configured. No Telegram message was sent.'",
        ]
        )
    )


def _variables(context: AdminAlertScriptContext) -> list[str]:
    return [
        f"$ProjectId = '{context.project_id}'",
        f"$Region = '{context.region}'",
        f"$Image = '{context.image_uri}'",
        f"$BucketName = '{context.bucket_name}'",
        f"$Service = '{context.service_name}'",
        f"$Topic = '{context.topic_name}'",
        f"$Subscription = '{context.subscription_name}'",
    ]


def _silent_gcloud_helper() -> list[str]:
    return [
        "function Invoke-SilentGcloud {",
        "  param([scriptblock]$Command)",
        "  $PreviousPreference = $ErrorActionPreference",
        "  $ErrorActionPreference = 'SilentlyContinue'",
        "  try {",
        "    $CommandOutput = @(& $Command 2>$null)",
        "    $CommandExitCode = $LASTEXITCODE",
        "  } finally {",
        "    $ErrorActionPreference = $PreviousPreference",
        "  }",
        "  [pscustomobject]@{ Output = $CommandOutput; ExitCode = $CommandExitCode }",
        "}",
    ]


def _service_account_lines() -> list[str]:
    return [
        "foreach ($Spec in @(@($RelayAccountId,'Admin alert relay runtime'),@($PushAccountId,'Admin alert PubSub push'))) {",
        "  $AccountProbe = Invoke-SilentGcloud { gcloud iam service-accounts list --project $ProjectId --filter=\"email:$($Spec[0])@$ProjectId.iam.gserviceaccount.com\" --format='value(email)' }",
        "  if ($AccountProbe.ExitCode -ne 0) { throw 'Service account precheck failed.' }",
        "  if (@($AccountProbe.Output).Count -eq 0) {",
        "    $CreateProbe = Invoke-SilentGcloud { gcloud iam service-accounts create $Spec[0] --project $ProjectId --display-name=\"$($Spec[1])\" }",
        "    if ($CreateProbe.ExitCode -ne 0) { throw 'Service account creation failed.' }",
        "  }",
        "}",
    ]


def _secret_binding_lines() -> list[str]:
    return [
        "foreach ($Secret in @('TELEGRAM_BOT_TOKEN','TELEGRAM_ADMIN_CHAT_ID')) {",
        "  $BindingProbe = Invoke-SilentGcloud { gcloud secrets add-iam-policy-binding $Secret --project $ProjectId --member=\"serviceAccount:$RelayAccount\" --role='roles/secretmanager.secretAccessor' }",
        "  if ($BindingProbe.ExitCode -ne 0) { throw \"Secret accessor binding failed: $Secret\" }",
        "}",
    ]


def _storage_binding_lines() -> list[str]:
    return [
        "$Condition = \"expression=resource.name.startsWith('projects/_/buckets/$BucketName/objects/telegram_idempotency/admin_alert/'),title=AdminAlertIdempotencyPrefix,description=Phase17 admin alert delivery records only\"",
        "$StorageProbe = Invoke-SilentGcloud { gcloud storage buckets add-iam-policy-binding \"gs://$BucketName\" --project $ProjectId --member=\"serviceAccount:$RelayAccount\" --role='roles/storage.objectUser' --condition=$Condition }",
        "if ($StorageProbe.ExitCode -ne 0) { throw 'GCS idempotency IAM binding failed.' }",
    ]


def _topic_lines() -> list[str]:
    return [
        "$TopicProbe = Invoke-SilentGcloud { gcloud pubsub topics list --project $ProjectId --filter=\"name:$Topic\" --format='value(name)' }",
        "if ($TopicProbe.ExitCode -ne 0) { throw 'PubSub topic precheck failed.' }",
        "if (@($TopicProbe.Output).Count -eq 0) {",
        "  $CreateTopicProbe = Invoke-SilentGcloud { gcloud pubsub topics create $Topic --project $ProjectId }",
        "  if ($CreateTopicProbe.ExitCode -ne 0) { throw 'PubSub topic creation failed.' }",
        "}",
    ]


def _service_deploy_lines() -> list[str]:
    return [
        "$DeployProbe = Invoke-SilentGcloud { gcloud run deploy $Service --project $ProjectId --region $Region --image $Image --platform managed --no-allow-unauthenticated --ingress=all --service-account=$RelayAccount --command=python --args=\"-m,uvicorn,market_briefing.admin_alert_app:create_default_admin_alert_app,--factory,--host,0.0.0.0,--port,8080\" --port=8080 --cpu=1 --memory=256Mi --min-instances=0 --max-instances=1 --concurrency=1 --timeout=30 --set-env-vars=\"ADMIN_ALERT_IDEMPOTENCY_GCS_BUCKET=$BucketName,ADMIN_ALERT_IDEMPOTENCY_GCS_PREFIX=telegram_idempotency/admin_alert,ADMIN_ALERT_TIMEOUT_SECONDS=10\" --set-secrets=\"TELEGRAM_BOT_TOKEN=TELEGRAM_BOT_TOKEN:latest,TELEGRAM_ADMIN_CHAT_ID=TELEGRAM_ADMIN_CHAT_ID:latest\" --quiet }",
        "if ($DeployProbe.ExitCode -ne 0) { throw 'Private Cloud Run relay deployment failed.' }",
        "$ServiceProbe = Invoke-SilentGcloud { gcloud run services describe $Service --region $Region --project $ProjectId --format='value(status.url)' }",
        "$ServiceUri = @($ServiceProbe.Output)[0]",
        "if ($ServiceProbe.ExitCode -ne 0 -or -not $ServiceUri) { throw 'Cannot resolve relay URL.' }",
        "$InvokerProbe = Invoke-SilentGcloud { gcloud run services add-iam-policy-binding $Service --region $Region --project $ProjectId --member=\"serviceAccount:$PushAccount\" --role='roles/run.invoker' }",
        "if ($InvokerProbe.ExitCode -ne 0) { throw 'Cloud Run invoker binding failed.' }",
        "$TokenProbe = Invoke-SilentGcloud { gcloud iam service-accounts add-iam-policy-binding $PushAccount --project $ProjectId --member=\"serviceAccount:$PubSubAgent\" --role='roles/iam.serviceAccountTokenCreator' --condition=None }",
        "if ($TokenProbe.ExitCode -ne 0) { throw 'PubSub token creator binding failed.' }",
    ]


def _subscription_lines() -> list[str]:
    return [
        "$ExpectedSubscription = \"projects/$ProjectId/subscriptions/$Subscription\"",
        "$ExpectedTopic = \"projects/$ProjectId/topics/$Topic\"",
        "$ExpectedPushEndpoint = \"$ServiceUri/pubsub/monitoring\"",
        "$SubscriptionProbe = Invoke-SilentGcloud { gcloud pubsub subscriptions list --project $ProjectId --filter=\"name=$ExpectedSubscription\" --format='value(name)' }",
        "if ($SubscriptionProbe.ExitCode -ne 0) { throw 'Push subscription precheck failed.' }",
        "if (@($SubscriptionProbe.Output).Count -eq 0) {",
        "  $CreateSubscriptionProbe = Invoke-SilentGcloud { gcloud pubsub subscriptions create $Subscription --project $ProjectId --topic=$Topic --push-endpoint=$ExpectedPushEndpoint --push-auth-service-account=$PushAccount --push-auth-token-audience=$ServiceUri --ack-deadline=30 --min-retry-delay=10s --max-retry-delay=600s --expiration-period=never }",
        "  if ($CreateSubscriptionProbe.ExitCode -ne 0) { throw 'Authenticated push subscription creation failed.' }",
        "}",
        "$DescribeSubscriptionProbe = Invoke-SilentGcloud { gcloud pubsub subscriptions describe $Subscription --project $ProjectId --format=json }",
        "if ($DescribeSubscriptionProbe.ExitCode -ne 0) { throw 'Push subscription describe failed.' }",
        "$SubscriptionState = ($DescribeSubscriptionProbe.Output -join \"`n\") | ConvertFrom-Json",
        "$SubscriptionMatches = $SubscriptionState.topic -eq $ExpectedTopic -and $SubscriptionState.pushConfig.pushEndpoint -eq $ExpectedPushEndpoint -and $SubscriptionState.pushConfig.oidcToken.serviceAccountEmail -eq $PushAccount -and $SubscriptionState.pushConfig.oidcToken.audience -eq $ServiceUri -and (-not $SubscriptionState.expirationPolicy -or -not $SubscriptionState.expirationPolicy.ttl)",
        "if (-not $SubscriptionMatches) { throw 'subscription_contract_mismatch' }",
    ]


def _channel_lines() -> list[str]:
    return [
        "$ChannelPath = Join-Path $PSScriptRoot 'notification_channel.pubsub.json'",
        "$ChannelListProbe = Invoke-SilentGcloud { gcloud alpha monitoring channels list --project $ProjectId --filter=\"userLabels.phase='phase17' AND userLabels.route='admin-telegram'\" --format='value(name)' }",
        "if ($ChannelListProbe.ExitCode -ne 0) { throw 'Notification channel precheck failed.' }",
        "$ChannelNames = @($ChannelListProbe.Output)",
        "if ($ChannelNames.Count -gt 1) { throw 'notification_channel_contract_mismatch' }",
        "if ($ChannelNames.Count -eq 0) {",
        "  $CreateChannelProbe = Invoke-SilentGcloud { gcloud alpha monitoring channels create --project $ProjectId --channel-content-from-file=$ChannelPath --format='value(name)' }",
        "  if ($CreateChannelProbe.ExitCode -ne 0 -or @($CreateChannelProbe.Output).Count -ne 1) { throw 'Notification channel creation failed.' }",
        "  $Channel = @($CreateChannelProbe.Output)[0]",
        "} else { $Channel = $ChannelNames[0] }",
        "$DescribeChannelProbe = Invoke-SilentGcloud { gcloud alpha monitoring channels describe $Channel --project $ProjectId --format=json }",
        "if ($DescribeChannelProbe.ExitCode -ne 0) { throw 'Notification channel describe failed.' }",
        "$ChannelState = ($DescribeChannelProbe.Output -join \"`n\") | ConvertFrom-Json",
        "$ExpectedTopic = \"projects/$ProjectId/topics/$Topic\"",
        "if ($ChannelState.type -ne 'pubsub' -or $ChannelState.enabled -ne $true -or $ChannelState.labels.topic -ne $ExpectedTopic) { throw 'notification_channel_contract_mismatch' }",
    ]


def _monitoring_publisher_lines() -> list[str]:
    return [
        "$MonitoringIamProbe = Invoke-SilentGcloud { gcloud projects get-iam-policy $ProjectId --format=json }",
        "if ($MonitoringIamProbe.ExitCode -ne 0) { throw 'Monitoring service agent IAM precheck failed.' }",
        "$MonitoringIam = ($MonitoringIamProbe.Output -join \"`n\") | ConvertFrom-Json",
        "$MonitoringAgentReady = @($MonitoringIam.bindings | Where-Object { $_.role -eq 'roles/monitoring.notificationServiceAgent' -and \"serviceAccount:$MonitoringAgent\" -in @($_.members) }).Count -eq 1",
        "if (-not $MonitoringAgentReady) { throw 'Monitoring service agent is not ready; rerun after propagation.' }",
        "$PublisherProbe = Invoke-SilentGcloud { gcloud pubsub topics add-iam-policy-binding $Topic --project $ProjectId --member=\"serviceAccount:$MonitoringAgent\" --role='roles/pubsub.publisher' }",
        "if ($PublisherProbe.ExitCode -ne 0) { throw 'Monitoring publisher binding failed.' }",
    ]


def _policy_lines() -> list[str]:
    return [
        "$PolicyDir = Join-Path $PSScriptRoot 'alert_policies.bound'",
        "foreach ($Config in Get-ChildItem -LiteralPath $PolicyDir -Filter '*.json') {",
        "  $Policy = Get-Content -LiteralPath $Config.FullName -Raw | ConvertFrom-Json",
        "  $ExistingProbe = Invoke-SilentGcloud { gcloud monitoring policies list --project $ProjectId --filter=\"userLabels.phase='phase17'\" --format=json }",
        "  if ($ExistingProbe.ExitCode -ne 0) { throw 'Alert policy precheck failed.' }",
        "  $ParsedExisting = (($ExistingProbe.Output -join \"`n\") | ConvertFrom-Json)",
        "  $ExistingPolicies = @($ParsedExisting | Where-Object { $null -ne $_ -and $_.displayName -eq $Policy.displayName })",
        "  if ($ExistingPolicies.Count -gt 1) { throw 'alert_policy_contract_mismatch' }",
        "  $Policy.notificationChannels = @($Channel)",
        "  $Temp = [System.IO.Path]::GetTempFileName()",
        "  try {",
        "      [System.IO.File]::WriteAllText($Temp, ($Policy | ConvertTo-Json -Depth 20), [System.Text.UTF8Encoding]::new($false))",
        "    if ($ExistingPolicies.Count -eq 1) {",
        "      $ExistingPolicy = $ExistingPolicies[0]",
        "      $UpdatePolicyProbe = Invoke-SilentGcloud { gcloud monitoring policies update $ExistingPolicy.name --project $ProjectId --policy-from-file=$Temp --quiet }",
        "      if ($UpdatePolicyProbe.ExitCode -ne 0) { throw \"Alert policy update failed: $($Policy.displayName)\" }",
        "    } else {",
        "      $CreatePolicyProbe = Invoke-SilentGcloud { gcloud monitoring policies create --project $ProjectId --policy-from-file=$Temp }",
        "      if ($CreatePolicyProbe.ExitCode -ne 0) { throw \"Alert policy creation failed: $($Policy.displayName)\" }",
        "    }",
        "  } finally { Remove-Item -LiteralPath $Temp -Force -ErrorAction SilentlyContinue }",
        "}",
    ]


def _script(lines: list[str]) -> str:
    return "\n".join(lines) + "\n"
