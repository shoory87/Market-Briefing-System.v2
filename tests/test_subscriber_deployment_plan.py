"""Read-only Phase 23 subscriber deployment-plan contract tests."""
from __future__ import annotations

import unittest
from pathlib import Path
from fnmatch import fnmatch

from pydantic import ValidationError

from market_briefing.subscriber_deployment_plan import (
    SubscriberDeploymentPlan,
    build_subscriber_deployment_plan,
)
from market_briefing.subscriber_deployment_scripts import render_operator_bundle, render_readonly_probe


class SubscriberDeploymentPlanTests(unittest.TestCase):
    def test_default_plan_separates_services_and_preserves_zero_mutation_boundary(self):
        plan = build_subscriber_deployment_plan()
        self.assertNotEqual(plan.web_service, plan.core_service)
        self.assertNotEqual(plan.web_runtime_service_account, plan.core_runtime_service_account)
        self.assertEqual(plan.public_hosts, ("briefings.example.com", "app.briefings.example.com"))
        self.assertTrue(plan.default_url_disabled)
        self.assertEqual(
            (plan.gcp_mutation_count, plan.external_publication_count, plan.telegram_api_call_count),
            (0, 0, 0),
        )

    def test_plan_accepts_valid_custom_host_pair(self):
        plan = build_subscriber_deployment_plan(
            public_host="briefings.marketsignalnote.com",
            app_host="app.briefings.marketsignalnote.com",
        )

        self.assertEqual(
            plan.public_hosts,
            ("briefings.marketsignalnote.com", "app.briefings.marketsignalnote.com"),
        )

    def test_plan_rejects_invalid_or_unrelated_custom_hosts(self):
        for hosts in (
            ("https://briefings.marketsignalnote.com", "app.briefings.marketsignalnote.com"),
            ("briefings.marketsignalnote.com", "app.other.example"),
            ("briefings_marketsignalnote.com", "app.briefings_marketsignalnote.com"),
        ):
            with self.subTest(hosts=hosts), self.assertRaises(ValidationError):
                build_subscriber_deployment_plan(public_host=hosts[0], app_host=hosts[1])

    def test_plan_rejects_public_core_and_dashboard_direct_data_grants(self):
        plan = build_subscriber_deployment_plan()
        public_core = plan.model_dump()
        public_core["service_accounts"] += (
            {"service_account": "allUsers", "resource": plan.core_service, "roles": ("roles/run.invoker",)},
        )
        with self.assertRaises(ValidationError):
            SubscriberDeploymentPlan.model_validate(public_core)
        dashboard_data = plan.model_dump()
        dashboard_data["service_accounts"] += (
            {"service_account": "dashboard-runtime", "resource": "subscriber-state", "roles": ("roles/datastore.user",)},
        )
        with self.assertRaises(ValidationError):
            SubscriberDeploymentPlan.model_validate(dashboard_data)

    def test_plan_rejects_every_non_allowlisted_iam_combination(self):
        plan = build_subscriber_deployment_plan()
        rejected = (
            {"service_account": "subscriber-core-runtime", "resource": plan.core_service, "roles": ("roles/run.invoker",)},
            {"service_account": "subscriber-core-runtime", "resource": "subscriber-state", "roles": ("roles/owner",)},
            {"service_account": "subscriber-web-runtime", "resource": "subscriber-session-hmac-current", "roles": ("roles/secretmanager.secretAccessor",)},
            {"service_account": "dashboard-runtime", "resource": "subscriber-state", "roles": ("roles/datastore.user",)},
        )
        for grant in rejected:
            with self.subTest(grant=grant), self.assertRaises(ValidationError):
                SubscriberDeploymentPlan.model_validate({**plan.model_dump(), "service_accounts": plan.service_accounts + (grant,)})

    def test_default_plan_has_exact_iam_allowlist_including_core_hmac_access(self):
        plan = build_subscriber_deployment_plan()
        actual = {(item.service_account, item.resource, item.roles) for item in plan.service_accounts}
        expected = {
            ("subscriber-web-runtime", "subscriber-core", ("roles/run.invoker",)),
            ("dashboard-runtime", "subscriber-core", ("roles/run.invoker",)),
            ("subscriber-core-runtime", "subscriber-state", ("roles/datastore.user",)),
            ("subscriber-core-runtime", "publication-artifacts", ("roles/storage.objectViewer",)),
            ("subscriber-core-runtime", "subscriber-audit", ("roles/storage.objectCreator",)),
            *{("subscriber-core-runtime", secret, ("roles/secretmanager.secretAccessor",)) for secret in plan.secret_names},
        }
        self.assertEqual(actual, expected)

    def test_plan_rejects_unsafe_hosts_secrets_counters_and_mutable_images(self):
        plan = build_subscriber_deployment_plan()
        for change in (
            {"public_hosts": ("briefings.example.com", "briefings.example.com")},
            {"default_url_disabled": False},
            {"secret_names": ("telegram-bot-token",)},
            {"gcp_mutation_count": 1},
            {"web_image": "registry.example/subscriber-web:latest"},
            {"core_runtime_service_account": plan.web_runtime_service_account},
        ):
            with self.subTest(change=change), self.assertRaises(ValidationError):
                SubscriberDeploymentPlan.model_validate({**plan.model_dump(), **change})

    def test_operator_bundle_is_review_only_and_contains_no_executable_gcloud_command(self):
        bundle = render_operator_bundle(build_subscriber_deployment_plan())
        self.assertIn("OPERATOR-RUN", bundle)
        self.assertIn("APPROVAL-REQUIRED", bundle)
        self.assertIn("gcloud", bundle)
        self.assertTrue(all(line.lstrip().startswith("#") for line in bundle.splitlines() if "gcloud" in line.lower()))

    def test_readonly_probe_contract_has_only_guarded_observation_commands(self):
        probe = render_readonly_probe(build_subscriber_deployment_plan())
        for command in (
            "@('run', 'services', 'describe'",
            "@('run', 'services', 'get-iam-policy'",
            "@('compute', 'security-policies', 'describe'",
            "@('compute', 'url-maps', 'describe'",
            "@('compute', 'ssl-certificates', 'describe'",
            "@('iap', 'settings', 'get'",
        ):
            self.assertIn(command, probe)
        self.assertIn("[switch]$ConfirmReadOnly", probe)
        self.assertIn("if (-not $ConfirmReadOnly)", probe)
        for mutation in (
            "gcloud run deploy",
            "add-iam-policy-binding",
            "remove-iam-policy-binding",
            "secrets versions add",
            "gcloud compute url-maps update",
            "gcloud compute security-policies create",
            "gcloud dns record-sets transaction",
            "gcloud storage buckets update",
        ):
            self.assertNotIn(mutation, probe)

    def test_package_data_includes_subscriber_templates_and_static_assets(self):
        pyproject = (Path(__file__).parents[1] / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('"subscriber_templates/*.html"', pyproject)
        self.assertIn('"subscriber_static/*.css"', pyproject)
        self.assertIn('"subscriber_static/*.js"', pyproject)
        self.assertIn('"subscriber_static/*.svg"', pyproject)
        patterns = {line.strip().strip(",").strip('"') for line in pyproject.splitlines() if "subscriber_" in line}
        package_root = Path(__file__).parents[1] / "market_briefing"
        files = [path.relative_to(package_root).as_posix() for directory in ("subscriber_templates", "subscriber_static") for path in (package_root / directory).iterdir() if path.is_file()]
        self.assertTrue(files)
        self.assertTrue(all(any(fnmatch(path, pattern) for pattern in patterns) for path in files), files)


if __name__ == "__main__":
    unittest.main()
