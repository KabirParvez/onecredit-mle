import unittest
from unittest.mock import patch

import psycopg
from fastapi.testclient import TestClient

from app.api import app
from app.database import connect


client = TestClient(app)


class TestAPI(unittest.TestCase):

    def test_health(self):
        response = client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_company_profile(self):
        response = client.get("/companies/SYN-001550")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["registration_number"],
            "SYN-001550",
        )

    def test_normalization(self):
        response = client.get("/companies/syn-001550")
        self.assertEqual(response.status_code, 200)

    def test_recommendations(self):
        response = client.get(
            "/companies/SYN-001550/similar?limit=5"
        )

        self.assertEqual(response.status_code, 200)

        data = response.json()
        results = data["recommendations"]

        self.assertEqual(data["count"], 5)
        self.assertEqual(len(results), 5)

        registrations = [
            item["registration_number"]
            for item in results
        ]

        self.assertNotIn("SYN-001550", registrations)
        self.assertEqual(len(set(registrations)), 5)

        scores = [
            item["similarity_score"]
            for item in results
        ]

        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_unknown_company(self):
        response = client.get("/companies/SYN-999999/similar")
        self.assertEqual(response.status_code, 404)

    def test_invalid_registration(self):
        response = client.get("/companies/wrong-id")
        self.assertEqual(response.status_code, 422)

    def test_invalid_limit(self):
        response = client.get(
            "/companies/SYN-001550/similar?limit=100"
        )
        self.assertEqual(response.status_code, 422)

    def test_inactive_company(self):
        with connect() as conn:
            inactive = conn.execute(
                """
                SELECT registration_number
                FROM companies
                WHERE NOT is_active
                LIMIT 1
                """
            ).fetchone()

        self.assertIsNotNone(inactive)

        registration = inactive["registration_number"]

        response = client.get(
            f"/companies/{registration}/similar"
        )

        self.assertEqual(response.status_code, 410)

    def test_database_unavailable(self):
        with patch(
            "app.api.connect",
            side_effect=psycopg.OperationalError(
                "Simulated connection failure"
            ),
        ):
            response = client.get("/health")

        self.assertEqual(response.status_code, 503)


if __name__ == "__main__":
    unittest.main()