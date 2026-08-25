from __future__ import annotations

from pathlib import Path


def fake_gcloud_source(recorder: Path, state: Path, failure: Path) -> str:
    return f"""# /// script
# requires-python = \">=3.11\"
# ///
# --- How to run ---
# Invoked only by the generated PowerShell recovery artifact tests.
from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import NotRequired, TypedDict


class Condition(TypedDict):
    title: str
    expression: str


class Binding(TypedDict):
    role: str
    members: list[str]
    condition: NotRequired[Condition]


class BucketPolicy(TypedDict):
    version: int
    etag: str
    bindings: list[Binding]


RECORDER = Path({str(recorder)!r})
STATE = Path({str(state)!r})
FAILURE = Path({str(failure)!r})
HOOK = Path({str(failure.with_name("gcloud-post-mutation-hook.json"))!r})
BINDING_DRIFT = Path({str(failure.with_name("gcloud-binding-drift.json"))!r})
args = sys.argv[1:]
with RECORDER.open("a", encoding="utf-8") as stream:
    stream.write(json.dumps(args) + "\\n")
state = json.loads(STATE.read_text(encoding="utf-8"))


def option(name: str) -> str:
    prefix = name + "="
    for item in args:
        if item.startswith(prefix):
            return item[len(prefix):]
    return ""


def apply_hook() -> None:
    if not HOOK.exists():
        return
    hook = json.loads(HOOK.read_text(encoding="utf-8"))
    if args[:len(hook["trigger_prefix"])] != hook["trigger_prefix"]:
        return
    kind = hook["kind"]
    target = hook["target"]
    if kind == "storage_binding":
        for binding in state["bucket_bindings"]:
            if binding["condition"]["title"] == target:
                binding["condition"]["expression"] = "resource.name == 'foreign'"
    elif kind == "secret_binding":
        state["secret_bindings"][target][0]["role"] = "roles/secretmanager.secretVersionAdder"
    elif kind == "custom_role":
        state["roles"][target].append("storage.objects.delete")
    elif kind == "cloud_run_env":
        for item in state["env"]:
            if item["name"] == target:
                item["value"] = "foreign"
    elif kind == "cloud_run_secret":
        for item in state["env"]:
            if item["name"] == target:
                item["valueFrom"]["secretKeyRef"]["name"] = "DATABASE_PASSWORD"
    elif kind == "cloud_run_env_append":
        state["env"].append(json.loads(target))
    else:
        raise SystemExit(92)
    STATE.write_text(json.dumps(state), encoding="utf-8")
    HOOK.unlink()


def save() -> None:
    STATE.write_text(json.dumps(state), encoding="utf-8")
    apply_hook()


def bucket_policy() -> BucketPolicy:
    bindings = json.loads(json.dumps(state["bucket_bindings"]))
    version = 3
    if not BINDING_DRIFT.exists():
        return {{"version": version, "etag": "bucket-policy-etag", "bindings": bindings}}
    drift = json.loads(BINDING_DRIFT.read_text(encoding="utf-8"))
    role = f"projects/marketsignalnote-v2/roles/{{drift['role_id']}}"
    exact = next(binding for binding in bindings if binding["role"] == role)
    kind = drift["kind"]
    if kind == "broader_same_member":
        broader = json.loads(json.dumps(exact))
        broader["condition"] = {{
            "title": "broader-recovery-prefix",
            "expression": "resource.name.startsWith('projects/_/buckets/marketsignalnote-v2-briefing-artifacts/objects/')",
        }}
        bindings.append(broader)
    elif kind == "duplicate_exact":
        bindings.append(json.loads(json.dumps(exact)))
    elif kind == "additional_member":
        exact["members"].append("serviceAccount:foreign@marketsignalnote-v2.iam.gserviceaccount.com")
    elif kind == "unconditional":
        bindings.append({{"role": role, "members": list(exact["members"])}})
    elif kind == "wrong_condition":
        variant = drift["condition_variant"]
        if variant == "wrong_title":
            exact["condition"]["title"] = "foreign-title"
        elif variant == "missing_title":
            exact["condition"].pop("title")
        elif variant == "wrong_expression":
            exact["condition"]["expression"] = "resource.name == 'foreign'"
        elif variant == "wrong_prefix":
            exact["condition"]["expression"] = "resource.name.startsWith('projects/_/buckets/marketsignalnote-v2-briefing-artifacts/objects/foreign/')"
        elif variant == "wrong_version":
            version = 1
        else:
            raise SystemExit(93)
    else:
        raise SystemExit(94)
    return {{"version": version, "etag": "bucket-policy-etag", "bindings": bindings}}


if FAILURE.exists():
    prefix = json.loads(FAILURE.read_text(encoding="utf-8"))
    if args[:len(prefix)] == prefix:
        FAILURE.unlink()
        raise SystemExit(42)

if args[:3] == ["config", "get-value", "project"]:
    print("marketsignalnote-v2")
elif args[:2] == ["projects", "describe"]:
    print("123456789")
elif args[:4] == ["run", "services", "get-iam-policy", "market-briefing-dashboard"]:
    print(json.dumps({{
        "bindings": [{{
            "role": "roles/run.invoker",
            "members": ["serviceAccount:service-123456789@gcp-sa-iap.iam.gserviceaccount.com"],
        }}],
    }}))
elif args[:3] == ["run", "services", "describe"]:
    print(json.dumps({{
        "metadata": {{"name": "market-briefing-dashboard"}},
        "spec": {{"template": {{"spec": {{"containers": [{{"env": state["env"]}}]}}}}}},
    }}))
    apply_hook()
elif args[:4] == ["storage", "buckets", "get-iam-policy", "gs://marketsignalnote-v2-briefing-artifacts"]:
    print(json.dumps(bucket_policy()))
elif args[:3] == ["iam", "roles", "describe"]:
    role = state["roles"].get(args[3])
    if role is None:
        raise SystemExit(1)
    print(json.dumps({{"includedPermissions": role, "deleted": False}}))
elif args[:3] == ["iam", "roles", "list"]:
    role_id = option("--filter").rsplit("/", 1)[-1]
    role = state["roles"].get(role_id)
    listed = [] if role is None else [{{
        "name": f"projects/marketsignalnote-v2/roles/{{role_id}}",
        "includedPermissions": role,
        "etag": "custom-role-etag",
        "deleted": False,
    }}]
    print(json.dumps(listed))
elif args[:3] == ["iam", "roles", "create"]:
    state["roles"][args[3]] = option("--permissions").split(",")
    save()
elif args[:3] == ["iam", "roles", "delete"]:
    state["roles"].pop(args[3], None)
    save()
elif args[:3] == ["storage", "buckets", "add-iam-policy-binding"]:
    condition = option("--condition")
    fields = dict(item.split("=", 1) for item in condition.split(","))
    state["bucket_bindings"].append({{
        "role": option("--role"),
        "members": [option("--member")],
        "condition": {{"title": fields["title"], "expression": fields["expression"]}},
    }})
    save()
elif args[:2] == ["secrets", "describe"]:
    print(f"projects/marketsignalnote-v2/secrets/{{args[2]}}")
elif args[:2] == ["secrets", "get-iam-policy"]:
    print(json.dumps({{"etag": "secret-policy-etag", "bindings": state["secret_bindings"].get(args[2], [])}}))
elif args[:2] == ["secrets", "add-iam-policy-binding"]:
    state["secret_bindings"][args[2]] = [{{
        "role": "roles/secretmanager.secretAccessor",
        "members": [option("--member")],
    }}]
    save()
elif args[:3] == ["run", "services", "update"]:
    update_secrets = option("--update-secrets")
    if update_secrets:
        for spec in update_secrets.split(","):
            name, reference = spec.split("=", 1)
            secret, _ = reference.rsplit(":", 1)
            state["env"] = [item for item in state["env"] if item["name"] != name]
            state["env"].append({{
                "name": name,
                "valueFrom": {{"secretKeyRef": {{"name": secret}}}},
            }})
    update_env = option("--update-env-vars")
    if update_env:
        for spec in update_env.split(","):
            name, value = spec.split("=", 1)
            state["env"] = [item for item in state["env"] if item["name"] != name]
            state["env"].append({{"name": name, "value": value}})
    remove_secrets = option("--remove-secrets").split(",")
    remove_env = option("--remove-env-vars").split(",")
    removed = {{name for name in (*remove_secrets, *remove_env) if name}}
    if removed:
        state["env"] = [item for item in state["env"] if item["name"] not in removed]
    save()
elif args[:3] == ["storage", "buckets", "remove-iam-policy-binding"]:
    state["bucket_bindings"] = [
        binding for binding in state["bucket_bindings"]
        if binding["role"] != option("--role") or option("--member") not in binding["members"]
    ]
    save()
elif args[:2] == ["secrets", "remove-iam-policy-binding"]:
    state["secret_bindings"].pop(args[2], None)
    save()
else:
    raise SystemExit(91)
"""
