from __future__ import annotations


def runtime_identity_guard_lines() -> list[str]:
    return [
        "$RuntimeMember = \"serviceAccount:$RuntimeServiceAccountEmail\"",
        (
            "$RuntimeProjectRoles = @(gcloud projects get-iam-policy $Project "
            "--flatten='bindings[].members' "
            "--filter=\"bindings.members=$RuntimeMember\" "
            "--format='value(bindings.role)')"
        ),
        (
            "if ($LASTEXITCODE -ne 0) { "
            "throw 'Dashboard runtime project-role lookup failed' }"
        ),
        (
            "if ($RuntimeProjectRoles.Count -gt 0) { "
            "throw 'Unexpected project role on Dashboard runtime identity' }"
        ),
        (
            "$UserManagedKeys = @(gcloud iam service-accounts keys list "
            "--iam-account $RuntimeServiceAccountEmail --project $Project "
            "--managed-by=user --format='value(name)')"
        ),
        (
            "if ($LASTEXITCODE -ne 0) { "
            "throw 'Dashboard service account key lookup failed' }"
        ),
        (
            "if ($UserManagedKeys.Count -gt 0) { "
            "throw 'Dashboard service account has a user-managed key' }"
        ),
    ]
