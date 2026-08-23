from __future__ import annotations


def secret_restore_lines() -> list[str]:
    return [
        "foreach ($Secret in @('TELEGRAM_BOT_TOKEN','TELEGRAM_ADMIN_CHAT_ID')) {",
        (
            "  $Probe = Invoke-SilentGcloud { gcloud secrets get-iam-policy "
            "$Secret --project $ProjectId --format=json }"
        ),
        "  $Policy = Convert-Policy $Probe 'secret_policy_lookup_failed'",
        (
            "  if ($null -ne $Policy -and (Test-IamBinding $Policy "
            "'roles/secretmanager.secretAccessor' "
            "\"serviceAccount:$RelayAccount\")) {"
        ),
        (
            "    $Remove = Invoke-SilentGcloud { gcloud secrets "
            "remove-iam-policy-binding $Secret --project $ProjectId "
            "--member=\"serviceAccount:$RelayAccount\" "
            "--role='roles/secretmanager.secretAccessor' --quiet }"
        ),
        (
            "    if ($Remove.ExitCode -ne 0) "
            "{ $Failures.Add('secret_binding_remove_failed') }"
        ),
        "  }",
        "}",
    ]


def bucket_restore_lines() -> list[str]:
    return [
        (
            "$BucketProbe = Invoke-SilentGcloud { gcloud storage buckets "
            "get-iam-policy \"gs://$BucketName\" --project $ProjectId "
            "--format=json }"
        ),
        "$BucketPolicy = Convert-Policy $BucketProbe 'bucket_policy_lookup_failed'",
        (
            "if ($null -ne $BucketPolicy -and (Test-IamBinding $BucketPolicy "
            "'roles/storage.objectUser' \"serviceAccount:$RelayAccount\" "
            "'AdminAlertIdempotencyPrefix')) {"
        ),
        (
            "  $Condition = \"expression=resource.name.startsWith("
            "'projects/_/buckets/$BucketName/objects/telegram_idempotency/"
            "admin_alert/'),title=AdminAlertIdempotencyPrefix,"
            "description=Phase17 admin alert delivery records only\""
        ),
        (
            "  $Remove = Invoke-SilentGcloud { gcloud storage buckets "
            "remove-iam-policy-binding \"gs://$BucketName\" "
            "--project $ProjectId --member=\"serviceAccount:$RelayAccount\" "
            "--role='roles/storage.objectUser' --condition=$Condition --quiet }"
        ),
        (
            "  if ($Remove.ExitCode -ne 0) "
            "{ $Failures.Add('bucket_binding_remove_failed') }"
        ),
        "}",
    ]


def run_restore_lines() -> list[str]:
    return [
        (
            "$RunExistsProbe = Invoke-SilentGcloud { gcloud run services "
            "list --region $Region --project $ProjectId "
            "--filter=\"metadata.name=$Service\" --format='value(metadata.name)' }"
        ),
        "if ($RunExistsProbe.ExitCode -ne 0) {",
        "  $Failures.Add('run_service_lookup_failed')",
        "} elseif (@($RunExistsProbe.Output).Count -eq 1) {",
        (
            "  $RunProbe = Invoke-SilentGcloud { gcloud run services "
            "get-iam-policy $Service --region $Region --project $ProjectId "
            "--format=json }"
        ),
        "  $RunPolicy = Convert-Policy $RunProbe 'run_policy_lookup_failed'",
        (
            "  if ($null -ne $RunPolicy -and (Test-IamBinding $RunPolicy "
            "'roles/run.invoker' \"serviceAccount:$PushAccount\")) {"
        ),
        (
            "    $Remove = Invoke-SilentGcloud { gcloud run services "
            "remove-iam-policy-binding $Service --region $Region "
            "--project $ProjectId --member=\"serviceAccount:$PushAccount\" "
            "--role='roles/run.invoker' --quiet }"
        ),
        (
            "    if ($Remove.ExitCode -ne 0) "
            "{ $Failures.Add('run_binding_remove_failed') }"
        ),
        "  }",
        "}",
    ]


def push_account_restore_lines() -> list[str]:
    return [
        (
            "$PushProbe = Invoke-SilentGcloud { gcloud iam service-accounts "
            "get-iam-policy $PushAccount --project $ProjectId --format=json }"
        ),
        "$PushPolicy = Convert-Policy $PushProbe 'push_policy_lookup_failed'",
        (
            "if ($null -ne $PushPolicy -and (Test-IamBinding $PushPolicy "
            "'roles/iam.serviceAccountTokenCreator' "
            "\"serviceAccount:$PubSubAgent\")) {"
        ),
        (
            "  $Remove = Invoke-SilentGcloud { gcloud iam service-accounts "
            "remove-iam-policy-binding $PushAccount --project $ProjectId "
            "--member=\"serviceAccount:$PubSubAgent\" "
            "--role='roles/iam.serviceAccountTokenCreator' "
            "--condition=None --quiet }"
        ),
        (
            "  if ($Remove.ExitCode -ne 0) "
            "{ $Failures.Add('token_binding_remove_failed') }"
        ),
        "}",
    ]


def topic_restore_lines() -> list[str]:
    return [
        (
            "$TopicExistsProbe = Invoke-SilentGcloud { gcloud pubsub topics "
            "list --project $ProjectId --filter=\"name:$Topic\" "
            "--format='value(name)' }"
        ),
        "if ($TopicExistsProbe.ExitCode -ne 0) {",
        "  $Failures.Add('topic_lookup_failed')",
        "} elseif (@($TopicExistsProbe.Output).Count -eq 1) {",
        (
            "  $TopicProbe = Invoke-SilentGcloud { gcloud pubsub topics "
            "get-iam-policy $Topic --project $ProjectId --format=json }"
        ),
        "  $TopicPolicy = Convert-Policy $TopicProbe 'topic_policy_lookup_failed'",
        (
            "  if ($null -ne $TopicPolicy -and (Test-IamBinding $TopicPolicy "
            "'roles/pubsub.publisher' \"serviceAccount:$MonitoringAgent\")) {"
        ),
        (
            "    $Remove = Invoke-SilentGcloud { gcloud pubsub topics "
            "remove-iam-policy-binding $Topic --project $ProjectId "
            "--member=\"serviceAccount:$MonitoringAgent\" "
            "--role='roles/pubsub.publisher' --quiet }"
        ),
        (
            "    if ($Remove.ExitCode -ne 0) "
            "{ $Failures.Add('publisher_binding_remove_failed') }"
        ),
        "  }",
        "}",
    ]
