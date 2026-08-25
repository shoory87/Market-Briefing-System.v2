from __future__ import annotations

import unittest

from tests.dashboard_telegram_recovery_route_support import (
    CASE_ID,
    IAP_HEADERS,
    PREFIX,
    RECONCILE_TOKEN,
    VALID_TOKEN,
    RouteHarness,
)


class DashboardTelegramRecoveryRawPathTests(unittest.TestCase):
    def test_encoded_collection_suffixes_use_safe_recovery_headers(self) -> None:
        # Given
        harness = RouteHarness()
        paths = tuple(PREFIX + suffix for suffix in ("%5C", "%5c", "%252f", "%255c"))
        expected_headers = (
            ("cache-control", "no-store"),
            (
                "content-security-policy",
                "default-src 'none'; frame-ancestors 'none'",
            ),
            ("referrer-policy", "no-referrer"),
            ("x-content-type-options", "nosniff"),
            ("x-frame-options", "DENY"),
        )

        # When
        responses = tuple(
            harness.client.get(path, follow_redirects=False) for path in paths
        )

        # Then
        self.assertTrue(all(item.status_code == 400 for item in responses))
        for response in responses:
            self.assertNotIn("location", response.headers)
            for name, value in expected_headers:
                self.assertEqual(response.headers[name], value)
        self._assert_no_dispatch(harness)

    def test_unrelated_encoded_404_does_not_gain_recovery_headers(self) -> None:
        # Given
        harness = RouteHarness()

        # When
        response = harness.client.get("/unrelated%5C", follow_redirects=False)

        # Then
        self.assertEqual(response.status_code, 404)
        self.assertNotIn("cache-control", response.headers)
        self.assertNotIn("content-security-policy", response.headers)
        self.assertNotIn("location", response.headers)
        self._assert_no_dispatch(harness)

    def test_encoded_octets_across_all_get_routes_fail_before_dispatch(self) -> None:
        # Given
        harness = RouteHarness()
        paths = (
            PREFIX + "%2F",
            PREFIX + "/%73tatus",
            PREFIX + "/case%2Eexact",
        )

        # When
        responses = tuple(
            harness.client.get(
                path,
                headers=IAP_HEADERS,
                follow_redirects=False,
            )
            for path in paths
        )

        # Then
        self.assertEqual(tuple(item.status_code for item in responses), (400, 400, 400))
        self.assertTrue(all("location" not in item.headers for item in responses))
        self._assert_no_dispatch(harness)

    def test_encoded_octets_across_all_post_routes_fail_before_body_or_dispatch(
        self,
    ) -> None:
        # Given
        harness = RouteHarness()
        headers = harness.authorize()
        harness.reader.list_calls = 0
        harness.verifier.calls.clear()
        requests = (
            (
                PREFIX + f"/{CASE_ID}/%72equest",
                "{}",
            ),
            (
                PREFIX + f"/{CASE_ID}%2Fconfirm",
                '{"confirmation_token":"' + VALID_TOKEN + '"}',
            ),
            (
                PREFIX + f"/{CASE_ID}/reconciliation%2Fpreview",
                "{}",
            ),
            (
                PREFIX + f"/{CASE_ID}/reconciliation/%63onfirm",
                '{"confirmation_token":"'
                + RECONCILE_TOKEN
                + '","telegram_message_id":202}',
            ),
        )

        # When
        responses = tuple(
            harness.client.post(
                path,
                content=body,
                headers=headers,
                follow_redirects=False,
            )
            for path, body in requests
        )

        # Then
        self.assertEqual(
            tuple(item.status_code for item in responses),
            (400, 400, 400, 400),
        )
        self.assertTrue(all("location" not in item.headers for item in responses))
        self._assert_no_dispatch(harness)

    def test_encoded_separator_traversal_and_control_families_fail_closed(self) -> None:
        # Given
        harness = RouteHarness()
        encoded_values = (
            "%2f",
            "%2F",
            "%5c",
            "%5C",
            "%252f",
            "%252F",
            "%255c",
            "%255C",
            "%2e%2e",
            "%00",
            "%e2%88%95",
            "%E2%81%84",
        )

        # When
        responses = tuple(
            harness.client.get(
                PREFIX + "/case" + encoded,
                headers=IAP_HEADERS,
                follow_redirects=False,
            )
            for encoded in encoded_values
        )

        # Then
        self.assertTrue(all(item.status_code == 400 for item in responses))
        self.assertTrue(all("location" not in item.headers for item in responses))
        self._assert_no_dispatch(harness)

    def test_percent_encoded_query_remains_canonical_query_rejection(self) -> None:
        # Given
        harness = RouteHarness()

        # When
        response = harness.client.get(
            PREFIX + "?filter=%2F%5C%252f%00",
            headers=IAP_HEADERS,
            follow_redirects=False,
        )

        # Then
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.text, '{"error":"ambiguous_request"}')
        self.assertNotIn("location", response.headers)
        self.assertEqual(
            harness.verifier.calls,
            [("signed-test-assertion", "test-audience")],
        )
        self.assertEqual(harness.reader.list_calls, 0)
        self.assertEqual(harness.coordinator.telegram_calls, 0)

    def _assert_no_dispatch(self, harness: RouteHarness) -> None:
        self.assertEqual(harness.verifier.calls, [])
        self.assertEqual(harness.reader.list_calls, 0)
        self.assertEqual(harness.reader.read_calls, [])
        self.assertEqual(harness.preview.calls, [])
        self.assertEqual(harness.coordinator.requests, [])
        self.assertEqual(harness.coordinator.telegram_calls, 0)
        self.assertEqual(harness.reconciliation_preview.requests, [])
        self.assertEqual(harness.reconciliation.requests, [])
