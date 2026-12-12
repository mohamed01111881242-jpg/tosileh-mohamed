import unittest
from fastapi.testclient import TestClient
import app

class TestAutopilot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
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

    def test_invalid_performance(self):
        r = self.client.post("/api/audit", json={
            "website":"https://example.com","performance":101})
        self.assertEqual(r.status_code, 422)

if __name__ == "__main__":
    unittest.main()
