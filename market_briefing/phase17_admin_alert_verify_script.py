from __future__ import annotations

from .phase17_admin_alert_scripts import AdminAlertScriptContext


def build_admin_alert_verify(context: AdminAlertScriptContext) -> str:
    """Build a read-only verifier that emits only sanitized contract results."""
    lines = [
        "$ErrorActionPreference = 'Stop'",
        *_silent_gcloud_helper(),
        *_variables(context),
        *_expected_contract(),
        *_resource_reads(),
        *_service_checks(),
        *_subscription_checks(),
        *_channel_and_policy_checks(),
        *_iam_checks(),
        *_report_lines(),
    ]
    return "\n".join(lines) + "\n"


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
        "function Convert-ProbeJson {",
        "  param($Probe, [string]$SafeError)",
        "  if ($Probe.ExitCode -ne 0) { throw $SafeError }",
        "  ($Probe.Output -join \"`n\") | ConvertFrom-Json",
        "}",
    ]


def _variables(context: AdminAlertScriptContext) -> list[str]:
    return [
        f"$ProjectId = '{context.project_id}'",
        f"$Region = '{context.region}'",
        f"$BucketName = '{context.bucket_name}'",
        f"$Service = '{context.service_name}'",
        f"$Topic = '{context.topic_name}'",
        f"$Subscription = '{context.subscription_name}'",
        "$OutputPath = Join-Path $PSScriptRoot 'phase17_admin_alert_verification.json'",
    ]


def _expected_contract() -> list[str]:
    return [
        "$RelayAccount = \"market-briefing-alert-relay@$ProjectId.iam.gserviceaccount.com\"",
        "$PushAccount = \"market-briefing-alert-push@$ProjectId.iam.gserviceaccount.com\"",
        "$ExpectedTopic = \"projects/$ProjectId/topics/$Topic\"",
        "$ExpectedSubscription = \"projects/$ProjectId/subscriptions/$Subscription\"",
        "$ExpectedCondition = \"resource.name.startsWith('projects/_/buckets/$BucketName/objects/telegram_idempotency/admin_alert/')\"",
        "$ExpectedSecretRefs = @('TELEGRAM_ADMIN_CHAT_ID=TELEGRAM_ADMIN_CHAT_ID','TELEGRAM_BOT_TOKEN=TELEGRAM_BOT_TOKEN')",
        "$ProjectProbe = Invoke-SilentGcloud { gcloud projects describe $ProjectId --format='value(projectNumber)' }",
        "$ProjectNumber = @($ProjectProbe.Output)[0]",
        "if ($ProjectProbe.ExitCode -ne 0 -or -not $ProjectNumber) { throw 'Cannot resolve project number.' }",
        "$MonitoringAgent = \"service-$ProjectNumber@gcp-sa-monitoring-notification.iam.gserviceaccount.com\"",
        "$PubSubAgent = \"service-$ProjectNumber@gcp-sa-pubsub.iam.gserviceaccount.com\"",
    ]


def _resource_reads() -> list[str]:
    return [
        "$ServiceProbe = Invoke-SilentGcloud { gcloud run services describe $Service --region $Region --project $ProjectId --format=json }",
        "$ServiceState = Convert-ProbeJson $ServiceProbe 'Cannot describe relay service.'",
        "$ServiceIamProbe = Invoke-SilentGcloud { gcloud run services get-iam-policy $Service --region $Region --project $ProjectId --format=json }",
        "$ServiceIam = Convert-ProbeJson $ServiceIamProbe 'Cannot read relay IAM.'",
        "$SubscriptionProbe = Invoke-SilentGcloud { gcloud pubsub subscriptions describe $Subscription --project $ProjectId --format=json }",
        "$SubscriptionState = Convert-ProbeJson $SubscriptionProbe 'Cannot describe push subscription.'",
        "$ChannelListProbe = Invoke-SilentGcloud { gcloud alpha monitoring channels list --project $ProjectId --filter=\"userLabels.phase='phase17' AND userLabels.route='admin-telegram'\" --format=json }",
        "$ParsedChannels = Convert-ProbeJson $ChannelListProbe 'Cannot list notification channels.'",
        "$Channels = @($ParsedChannels)",
        "$PoliciesProbe = Invoke-SilentGcloud { gcloud monitoring policies list --project $ProjectId --filter=\"userLabels.phase='phase17'\" --format=json }",
        "$ParsedPolicies = Convert-ProbeJson $PoliciesProbe 'Cannot list alert policies.'",
        "$Policies = @($ParsedPolicies)",
        "$TopicIamProbe = Invoke-SilentGcloud { gcloud pubsub topics get-iam-policy $Topic --project $ProjectId --format=json }",
        "$TopicIam = Convert-ProbeJson $TopicIamProbe 'Cannot read topic IAM.'",
        "$BucketIamProbe = Invoke-SilentGcloud { gcloud storage buckets get-iam-policy \"gs://$BucketName\" --project $ProjectId --format=json }",
        "$BucketIam = Convert-ProbeJson $BucketIamProbe 'Cannot read bucket IAM.'",
        "$PushIamProbe = Invoke-SilentGcloud { gcloud iam service-accounts get-iam-policy $PushAccount --project $ProjectId --format=json }",
        "$PushIam = Convert-ProbeJson $PushIamProbe 'Cannot read push account IAM.'",
        "$BotSecretIamProbe = Invoke-SilentGcloud { gcloud secrets get-iam-policy TELEGRAM_BOT_TOKEN --project $ProjectId --format=json }",
        "$BotSecretIam = Convert-ProbeJson $BotSecretIamProbe 'Cannot read bot secret IAM.'",
        "$AdminSecretIamProbe = Invoke-SilentGcloud { gcloud secrets get-iam-policy TELEGRAM_ADMIN_CHAT_ID --project $ProjectId --format=json }",
        "$AdminSecretIam = Convert-ProbeJson $AdminSecretIamProbe 'Cannot read admin chat secret IAM.'",
    ]


def _service_checks() -> list[str]:
    return [
        "$ServiceUri = $ServiceState.status.url",
        "$ExpectedPushEndpoint = \"$ServiceUri/pubsub/monitoring\"",
        "$PublicMembers = @($ServiceIam.bindings | ForEach-Object { $_.members } | Where-Object { $_ -in @('allUsers','allAuthenticatedUsers') })",
        "$InvokerMembers = @($ServiceIam.bindings | Where-Object { $_.role -eq 'roles/run.invoker' } | ForEach-Object { $_.members } | Sort-Object -Unique)",
        "$RunInvokerExactMatch = $InvokerMembers.Count -eq 1 -and $InvokerMembers[0] -eq \"serviceAccount:$PushAccount\"",
        "$RuntimeServiceAccountMatches = $ServiceState.spec.template.spec.serviceAccountName -eq $RelayAccount",
        "$ConcurrencyMatches = $ServiceState.spec.template.spec.containerConcurrency -eq 1",
        "$MaxInstancesMatches = $ServiceState.spec.template.metadata.annotations.'autoscaling.knative.dev/maxScale' -eq '1'",
        "$SecretRefs = @($ServiceState.spec.template.spec.containers[0].env | Where-Object { $_.valueFrom.secretKeyRef.name } | ForEach-Object { \"$($_.name)=$($_.valueFrom.secretKeyRef.name)\" } | Sort-Object -Unique)",
        "$SecretRefsExactMatch = $SecretRefs.Count -eq 2 -and @($ExpectedSecretRefs | Where-Object { $_ -notin $SecretRefs }).Count -eq 0",
    ]


def _subscription_checks() -> list[str]:
    return [
        "$SubscriptionNameMatches = $SubscriptionState.name -eq $ExpectedSubscription",
        "$SubscriptionTopicMatches = $SubscriptionState.topic -eq $ExpectedTopic",
        "$PushEndpointMatches = $SubscriptionState.pushConfig.pushEndpoint -eq $ExpectedPushEndpoint",
        "$PushOidcServiceAccountMatches = $SubscriptionState.pushConfig.oidcToken.serviceAccountEmail -eq $PushAccount",
        "$PushOidcAudienceMatches = $SubscriptionState.pushConfig.oidcToken.audience -eq $ServiceUri",
        "$SubscriptionNeverExpires = -not $SubscriptionState.expirationPolicy -or -not $SubscriptionState.expirationPolicy.ttl",
    ]


def _channel_and_policy_checks() -> list[str]:
    return [
        "$ChannelContractCount = @($Channels | Where-Object { $_.type -eq 'pubsub' -and $_.enabled -eq $true -and $_.labels.topic -eq $ExpectedTopic }).Count",
        "$ChannelTopicMatches = $Channels.Count -eq 1 -and $ChannelContractCount -eq 1",
        "$ChannelName = if ($Channels.Count -eq 1) { $Channels[0].name } else { '' }",
        "$PolicyDir = Join-Path $PSScriptRoot 'alert_policies.bound'",
        "$ExpectedPolicies = @(Get-ChildItem -LiteralPath $PolicyDir -Filter '*.json' | ForEach-Object { Get-Content -LiteralPath $_.FullName -Raw | ConvertFrom-Json })",
        "$EnabledCount = @($Policies | Where-Object { $_.enabled -eq $true }).Count",
        "$BoundCount = @($Policies | Where-Object { @($_.notificationChannels).Count -gt 0 }).Count",
        "$PolicyChannelExactMatchCount = 0",
        "foreach ($ExpectedPolicy in $ExpectedPolicies) {",
        "  $Matches = @($Policies | Where-Object { $_.displayName -eq $ExpectedPolicy.displayName })",
        "  if ($Matches.Count -eq 1) {",
        "    $Actual = $Matches[0]",
        "    $ExpectedFilter = $ExpectedPolicy.conditions[0].conditionThreshold.filter",
        "    $ActualFilter = $Actual.conditions[0].conditionThreshold.filter",
        "    if ($Actual.enabled -eq $true -and @($Actual.notificationChannels).Count -eq 1 -and $Actual.notificationChannels[0] -eq $ChannelName -and $ActualFilter -eq $ExpectedFilter) { $PolicyChannelExactMatchCount += 1 }",
        "  }",
        "}",
        "$PolicyContractMatches = $ExpectedPolicies.Count -eq 5 -and $Policies.Count -eq 5 -and $PolicyChannelExactMatchCount -eq 5",
    ]


def _iam_checks() -> list[str]:
    return [
        "$TopicPublisherBindingMatches = @($TopicIam.bindings | Where-Object { $_.role -eq 'roles/pubsub.publisher' -and \"serviceAccount:$MonitoringAgent\" -in @($_.members) }).Count -eq 1",
        "$PushTokenCreatorBindingMatches = @($PushIam.bindings | Where-Object { $_.role -eq 'roles/iam.serviceAccountTokenCreator' -and \"serviceAccount:$PubSubAgent\" -in @($_.members) }).Count -eq 1",
        "$GcsIdempotencyBindingMatches = @($BucketIam.bindings | Where-Object { $_.role -eq 'roles/storage.objectUser' -and \"serviceAccount:$RelayAccount\" -in @($_.members) -and $_.condition.title -eq 'AdminAlertIdempotencyPrefix' -and $_.condition.expression -eq $ExpectedCondition }).Count -eq 1",
        "$BotSecretAccessorBindingMatches = @($BotSecretIam.bindings | Where-Object { $_.role -eq 'roles/secretmanager.secretAccessor' -and \"serviceAccount:$RelayAccount\" -in @($_.members) }).Count -eq 1",
        "$AdminChatSecretAccessorBindingMatches = @($AdminSecretIam.bindings | Where-Object { $_.role -eq 'roles/secretmanager.secretAccessor' -and \"serviceAccount:$RelayAccount\" -in @($_.members) }).Count -eq 1",
    ]


def _report_lines() -> list[str]:
    return [
        "$AllChecksPass = $PublicMembers.Count -eq 0 -and $RunInvokerExactMatch -and $RuntimeServiceAccountMatches -and $ConcurrencyMatches -and $MaxInstancesMatches -and $SecretRefsExactMatch -and $SubscriptionNameMatches -and $SubscriptionTopicMatches -and $PushEndpointMatches -and $PushOidcServiceAccountMatches -and $PushOidcAudienceMatches -and $SubscriptionNeverExpires -and $ChannelTopicMatches -and $PolicyContractMatches -and $TopicPublisherBindingMatches -and $PushTokenCreatorBindingMatches -and $GcsIdempotencyBindingMatches -and $BotSecretAccessorBindingMatches -and $AdminChatSecretAccessorBindingMatches",
        "$Report = [ordered]@{",
        "  schema_version = 'phase17_admin_alert_verification.v2'",
        "  status = if ($AllChecksPass) { 'PASS' } else { 'NEEDS_REVIEW' }",
        "  service_name = $ServiceState.metadata.name",
        "  public_principal_count = $PublicMembers.Count",
        "  run_invoker_exact_match = $RunInvokerExactMatch",
        "  runtime_service_account_matches = $RuntimeServiceAccountMatches",
        "  concurrency_matches = $ConcurrencyMatches",
        "  max_instances_matches = $MaxInstancesMatches",
        "  secret_refs_exact_match = $SecretRefsExactMatch",
        "  push_subscription_present = [bool]$SubscriptionState.name",
        "  subscription_name_matches = $SubscriptionNameMatches",
        "  subscription_topic_matches = $SubscriptionTopicMatches",
        "  push_endpoint_matches = $PushEndpointMatches",
        "  push_oidc_service_account_matches = $PushOidcServiceAccountMatches",
        "  push_oidc_audience_matches = $PushOidcAudienceMatches",
        "  subscription_never_expires = $SubscriptionNeverExpires",
        "  notification_channel_count = $Channels.Count",
        "  channel_topic_matches = $ChannelTopicMatches",
        "  alert_policy_count = $Policies.Count",
        "  enabled_alert_policy_count = $EnabledCount",
        "  notification_channel_bound_count = $BoundCount",
        "  policy_channel_exact_match_count = $PolicyChannelExactMatchCount",
        "  topic_publisher_binding_matches = $TopicPublisherBindingMatches",
        "  push_token_creator_binding_matches = $PushTokenCreatorBindingMatches",
        "  gcs_idempotency_binding_matches = $GcsIdempotencyBindingMatches",
        "  bot_secret_accessor_binding_matches = $BotSecretAccessorBindingMatches",
        "  admin_chat_secret_accessor_binding_matches = $AdminChatSecretAccessorBindingMatches",
        "  raw_resource_payload_persisted = $false",
        "  secret_value_access_performed = $false",
        "  telegram_api_call_performed = $false",
        "}",
        "$Json = $Report | ConvertTo-Json -Depth 8",
        "[System.IO.File]::WriteAllText($OutputPath, $Json, [System.Text.UTF8Encoding]::new($false))",
        "Write-Host \"verification_report: $OutputPath\"",
        "Write-Host \"status: $($Report.status)\"",
        "if ($Report.status -ne 'PASS') { exit 2 }",
    ]
