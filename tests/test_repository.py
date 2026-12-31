import json
import unittest

from app.database import connect
from app.embeddings import CompanyEmbedding
from app.repository import process_message


class FakeEmbedder:
    def embed_company(self, data):
        return CompanyEmbedding(
            vector=(0.1,) * 384,
            source="description",
            model_name="test-model",
        )


class FailingEmbedder:
    def embed_company(self, data):
        raise RuntimeError("Simulated model failure")


def make_event(
    timestamp,
    name="Test Cafe",
    registration="SYN-999996",
    event_type="company-upserted",
):
    event = {
        "type": event_type,
        "registrationNumber": registration,
        "updatedAt": timestamp,
    }

    if event_type == "company-upserted":
        event["data"] = {
            "companyName": name,
            "natureOfBusiness": "Operating a cafe",
            "industry": "Food & Beverage",
            "state": "Selangor",
        }

    return json.dumps(event).encode()


class TestRepository(unittest.TestCase):

    def test_message_lifecycle(self):
        embedder = FakeEmbedder()

        with connect() as conn:
            with conn.transaction(force_rollback=True):

                first = make_event("2026-08-14T09:00:00Z")

                self.assertEqual(
                    process_message(
                        conn, "test-msg-1", first, embedder
                    ),
                    "applied",
                )

                self.assertEqual(
                    process_message(
                        conn, "test-msg-1", first, embedder
                    ),
                    "duplicate",
                )

                newer = make_event(
                    "2026-08-14T10:00:00Z",
                    name="Updated Cafe",
                )

                self.assertEqual(
                    process_message(
                        conn, "test-msg-2", newer, embedder
                    ),
                    "applied",
                )

                self.assertEqual(
                    process_message(
                        conn, "test-msg-3", first, embedder
                    ),
                    "stale",
                )

                company = conn.execute(
                    """
                    SELECT company_name FROM companies
                    WHERE registration_number = %s
                    """,
                    ("SYN-999996",),
                ).fetchone()

                self.assertEqual(
                    company["company_name"], "Updated Cafe"
                )

                self.assertEqual(
                    process_message(
                        conn, "test-msg-4", b"{invalid", embedder
                    ),
                    "rejected",
                )

                rejected = conn.execute(
                    """
                    SELECT rejection_reason
                    FROM rejected_events
                    WHERE message_id = %s
                    """,
                    ("test-msg-4",),
                ).fetchone()

                self.assertEqual(
                    rejected["rejection_reason"], "Malformed JSON"
                )

                struck_off = make_event(
                    "2026-08-14T11:00:00Z",
                    event_type="company-struck-off",
                )

                self.assertEqual(
                    process_message(
                        conn, "test-msg-5", struck_off, embedder
                    ),
                    "applied",
                )

                self.assertEqual(
                    process_message(
                        conn, "test-msg-6", newer, embedder
                    ),
                    "stale",
                )

                company = conn.execute(
                    """
                    SELECT is_active, embedding FROM companies
                    WHERE registration_number = %s
                    """,
                    ("SYN-999996",),
                ).fetchone()

                self.assertFalse(company["is_active"])
                self.assertIsNone(company["embedding"])

    def test_failed_processing_rolls_back(self):
        payload = make_event(
            "2026-08-14T09:00:00Z"
        )

        with connect() as conn:
            with conn.transaction(force_rollback=True):

                with self.assertRaises(RuntimeError):
                    process_message(
                        conn,
                        "test-failed-msg",
                        payload,
                        FailingEmbedder(),
                    )

                processed = conn.execute(
                    """
                    SELECT message_id FROM processed_events
                    WHERE message_id = %s
                    """,
                    ("test-failed-msg",),
                ).fetchone()

                self.assertIsNone(processed)

                self.assertEqual(
                    process_message(
                        conn,
                        "test-failed-msg",
                        payload,
                        FakeEmbedder(),
                    ),
                    "applied",
                )


if __name__ == "__main__":
    unittest.main()