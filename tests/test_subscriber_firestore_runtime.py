import unittest

from market_briefing.subscriber_firestore import FirestoreSubscriberStateStore


class FirestoreRuntimeAdapterTests(unittest.TestCase):
    def test_transaction_document_get_unwraps_google_generator(self) -> None:
        snapshot = object()

        class Transaction:
            def get(self, _reference):
                return iter((snapshot,))

        self.assertIs(FirestoreSubscriberStateStore._get(Transaction(), object()), snapshot)

    def test_transaction_document_get_keeps_fake_snapshot(self) -> None:
        snapshot = object()

        class Transaction:
            def get(self, _reference):
                return snapshot

        self.assertIs(FirestoreSubscriberStateStore._get(Transaction(), object()), snapshot)


if __name__ == "__main__":
    unittest.main()
