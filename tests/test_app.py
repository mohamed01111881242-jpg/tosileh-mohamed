import os, tempfile, unittest
from fastapi.testclient import TestClient
import app

class TestTaallam(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        app.DB=__import__("pathlib").Path(cls.tmp.name)/"test.db"
        app.init_db()
        cls.client=TestClient(app.app)

    def token(self, role, email):
        r=self.client.post("/api/register",json={"name":"Test User","email":email,"password":"password123","role":role})
        self.assertEqual(r.status_code,201,r.text)
        return r.json()["token"]

    def test_health_and_empty_catalog(self):
        self.assertEqual(self.client.get("/api/health").json()["status"],"ok")
        self.assertEqual(self.client.get("/api/courses").json(),[])

    def test_teacher_create_lesson_publish_and_student_enroll(self):
        teacher=self.token("teacher","teacher@example.com")
        h={"Authorization":"Bearer "+teacher}
        c=self.client.post("/api/courses",headers=h,json={"title":"تعلم بايثون","description":"كورس تمهيدي لتعلم البرمجة بلغة بايثون","category":"برمجة","price":0})
        self.assertEqual(c.status_code,201,c.text)
        cid=c.json()["id"]
        l=self.client.post(f"/api/courses/{cid}/lessons",headers=h,json={"title":"مقدمة","content_url":"https://example.com/lesson","position":1})
        self.assertEqual(l.status_code,201,l.text)
        self.assertEqual(self.client.post(f"/api/courses/{cid}/publish",headers=h).status_code,200)
        self.assertEqual(len(self.client.get("/api/courses").json()),1)
        student=self.token("student","student@example.com")
        sh={"Authorization":"Bearer "+student}
        self.assertEqual(self.client.post(f"/api/courses/{cid}/enroll",headers=sh).status_code,201)
        self.assertEqual(len(self.client.get("/api/my-learning",headers=sh).json()),1)
        self.assertEqual(self.client.post(f"/api/lessons/{l.json()['id']}/complete",headers=sh).json()["completed"],True)

    def test_role_protection_and_duplicate_email(self):
        student=self.token("student","role@example.com")
        h={"Authorization":"Bearer "+student}
        r=self.client.post("/api/courses",headers=h,json={"title":"كورس اختبار","description":"وصف مناسب لهذا الكورس","category":"عام","price":0})
        self.assertEqual(r.status_code,403)
        dup=self.client.post("/api/register",json={"name":"Duplicate","email":"role@example.com","password":"password123","role":"student"})
        self.assertEqual(dup.status_code,409)

    def test_invalid_role(self):
        r=self.client.post("/api/register",json={"name":"Bad Role","email":"bad@example.com","password":"password123","role":"admin"})
        self.assertEqual(r.status_code,400)

if __name__=="__main__": unittest.main()
