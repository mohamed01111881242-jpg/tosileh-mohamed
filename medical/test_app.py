import os, tempfile, unittest
from pathlib import Path
from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
import app

class TestMedicalBooking(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        app.DB=Path(cls.tmp.name)/"medical-test.db"
        app.ADMIN_TOKEN="test-secret"
        app.init_db()
        cls.client=TestClient(app.app)
        cls.headers={"X-Admin-Token":"test-secret"}

    def test_health_and_directory(self):
        self.assertEqual(self.client.get("/api/health").json()["status"],"ok")
        self.assertEqual(self.client.get("/api/doctors").json(),[])

    def test_doctor_slot_booking_and_admin_confirmation(self):
        d=self.client.post("/api/admin/doctors",headers=self.headers,json={
            "name":"د. سارة علي","specialty":"أسنان","governorate":"القاهرة",
            "area":"مدينة نصر","clinic_name":"عيادة الابتسامة","address":"شارع مثال، مدينة نصر",
            "price_egp":300,"phone":"01000000000"})
        self.assertEqual(d.status_code,201,d.text)
        doctor_id=d.json()["doctor_id"]
        starts=(datetime.now(timezone.utc)+timedelta(days=2)).replace(microsecond=0)
        s=self.client.post(f"/api/admin/doctors/{doctor_id}/slots",headers=self.headers,json={"starts_at":starts.isoformat()})
        self.assertEqual(s.status_code,201,s.text)
        slot_id=s.json()["slot_id"]
        self.assertEqual(len(self.client.get(f"/api/doctors/{doctor_id}/slots").json()),1)
        booking=self.client.post("/api/bookings",json={"slot_id":slot_id,"patient_name":"مريض تجريبي","patient_phone":"01012345678"})
        self.assertEqual(booking.status_code,201,booking.text)
        duplicate=self.client.post("/api/bookings",json={"slot_id":slot_id,"patient_name":"شخص آخر","patient_phone":"01012345678"})
        self.assertEqual(duplicate.status_code,409)
        self.assertEqual(len(self.client.get("/api/admin/bookings",headers=self.headers).json()),1)
        confirmed=self.client.patch(f"/api/admin/bookings/{booking.json()['booking_number']}",headers=self.headers,json={"status":"confirmed"})
        self.assertEqual(confirmed.json()["status"],"confirmed")

    def test_admin_is_protected(self):
        r=self.client.get("/api/admin/bookings")
        self.assertEqual(r.status_code,503)

if __name__=="__main__": unittest.main()
