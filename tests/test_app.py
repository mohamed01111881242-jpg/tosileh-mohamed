import unittest
from fastapi.testclient import TestClient
import app

class TestAutopilot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.init_db()
        cls.client = TestClient(app.app)

    def test_health(self):
        r = self.client.get("/api/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "ok")

    def test_audit_opportunity(self):
        r = self.client.post("/api/audit", json={
            "website":"https://example.com","has_ssl":False,
            "mobile_ready":False,"clear_cta":False,
            "contact_visible":False,"performance":40})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["opportunity_score"], 100)


    def test_stats_and_status_update(self):
        r = self.client.post("/api/leads", json={
            "company": "Test Company", "website": "https://example.com",
            "contact": "Test", "email": "test@example.com", "notes": "test"})
        self.assertEqual(r.status_code, 201)
        lead_id = r.json()["id"]
        r = self.client.patch(f"/api/leads/{lead_id}?status=qualified")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "qualified")
        stats = self.client.get("/api/stats").json()
        self.assertGreaterEqual(stats["total"], 1)
        self.assertGreaterEqual(stats["qualified"], 1)

    def test_invalid_status(self):
        r = self.client.patch("/api/leads/999999?status=unknown")
        self.assertEqual(r.status_code, 400)

    def test_invalid_performance(self):
        r = self.client.post("/api/audit", json={
            "website":"https://example.com","performance":101})
        self.assertEqual(r.status_code, 422)

if __name__ == "__main__":
    unittest.main()
