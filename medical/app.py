import os, sqlite3, secrets
from pathlib import Path
from datetime import datetime, timezone
from contextlib import contextmanager
from fastapi import FastAPI, HTTPException, Header
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

DB = Path(os.getenv("MEDICAL_DATABASE_PATH", "./data/medical_bookings.db"))
DB.parent.mkdir(parents=True, exist_ok=True)
ADMIN_TOKEN = os.getenv("CLINIC_ADMIN_TOKEN", "")
app = FastAPI(title="Ehgez Doctor - Booking MVP", version="0.1.0")

@contextmanager
def db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    try:
        yield c
        c.commit()
    finally:
        c.close()

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS doctors(
          id INTEGER PRIMARY KEY, name TEXT NOT NULL, specialty TEXT NOT NULL,
          governorate TEXT NOT NULL, area TEXT NOT NULL, clinic_name TEXT NOT NULL,
          address TEXT NOT NULL, price_egp INTEGER NOT NULL CHECK(price_egp>=0),
          phone TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS slots(
          id INTEGER PRIMARY KEY, doctor_id INTEGER NOT NULL REFERENCES doctors(id),
          starts_at TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1,
          UNIQUE(doctor_id, starts_at)
        );
        CREATE TABLE IF NOT EXISTS bookings(
          id INTEGER PRIMARY KEY, slot_id INTEGER NOT NULL UNIQUE REFERENCES slots(id),
          patient_name TEXT NOT NULL, patient_phone TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'pending',
          created_at TEXT NOT NULL
        );
        """)

@app.on_event("startup")
def startup(): init_db()

def admin_guard(token):
    if not ADMIN_TOKEN:
        raise HTTPException(503, "إدارة العيادة غير مفعّلة: اضبط CLINIC_ADMIN_TOKEN")
    if not token or not secrets.compare_digest(token, ADMIN_TOKEN):
        raise HTTPException(401, "رمز الإدارة غير صحيح")

class DoctorIn(BaseModel):
    name: str = Field(min_length=3, max_length=100)
    specialty: str = Field(min_length=2, max_length=80)
    governorate: str = Field(min_length=2, max_length=60)
    area: str = Field(min_length=2, max_length=80)
    clinic_name: str = Field(min_length=2, max_length=120)
    address: str = Field(min_length=5, max_length=250)
    price_egp: int = Field(ge=0, le=100000)
    phone: str = Field(min_length=8, max_length=25)

class SlotIn(BaseModel):
    starts_at: datetime

class BookingIn(BaseModel):
    slot_id: int = Field(gt=0)
    patient_name: str = Field(min_length=2, max_length=100)
    patient_phone: str = Field(min_length=8, max_length=25)

class BookingStatus(BaseModel):
    status: str

@app.get("/api/health")
def health(): return {"status":"ok", "service":"ehgez-doctor", "version":"0.1.0"}

@app.get("/api/doctors")
def doctors(specialty: str|None=None, governorate: str|None=None, area: str|None=None):
    sql = "SELECT id,name,specialty,governorate,area,clinic_name,address,price_egp,phone FROM doctors WHERE active=1"
    args=[]
    for field, value in (("specialty", specialty), ("governorate", governorate), ("area", area)):
        if value:
            sql += f" AND {field}=?"; args.append(value)
    with db() as c:
        return [dict(r) for r in c.execute(sql+" ORDER BY id DESC", args)]

@app.get("/api/doctors/{doctor_id}/slots")
def doctor_slots(doctor_id:int):
    with db() as c:
        if not c.execute("SELECT id FROM doctors WHERE id=? AND active=1",(doctor_id,)).fetchone():
            raise HTTPException(404,"الطبيب غير موجود")
        rows=c.execute("""SELECT s.id,s.starts_at FROM slots s
          WHERE s.doctor_id=? AND s.active=1 AND s.starts_at>? AND NOT EXISTS
          (SELECT 1 FROM bookings b WHERE b.slot_id=s.id)
          ORDER BY s.starts_at""",(doctor_id,datetime.now(timezone.utc).isoformat())).fetchall()
        return [dict(r) for r in rows]

@app.post("/api/bookings", status_code=201)
def create_booking(x:BookingIn):
    with db() as c:
        slot=c.execute("""SELECT s.id FROM slots s JOIN doctors d ON d.id=s.doctor_id
          WHERE s.id=? AND s.active=1 AND d.active=1 AND s.starts_at>?""",
          (x.slot_id,datetime.now(timezone.utc).isoformat())).fetchone()
        if not slot: raise HTTPException(404,"الموعد غير متاح")
        try:
            cur=c.execute("INSERT INTO bookings(slot_id,patient_name,patient_phone,created_at) VALUES(?,?,?,?)",
              (x.slot_id,x.patient_name.strip(),x.patient_phone.strip(),datetime.now(timezone.utc).isoformat()))
        except sqlite3.IntegrityError:
            raise HTTPException(409,"تم حجز الموعد بالفعل، اختر موعداً آخر")
        return {"booking_number":cur.lastrowid,"status":"pending","message":"تم استلام طلب الحجز، والعيادة ستؤكد الموعد"}

@app.post("/api/admin/doctors",status_code=201)
def add_doctor(x:DoctorIn, x_admin_token: str|None=Header(default=None)):
    admin_guard(x_admin_token)
    with db() as c:
        cur=c.execute("""INSERT INTO doctors(name,specialty,governorate,area,clinic_name,address,price_egp,phone)
          VALUES(?,?,?,?,?,?,?,?)""",(x.name,x.specialty,x.governorate,x.area,x.clinic_name,x.address,x.price_egp,x.phone))
        return {"doctor_id":cur.lastrowid}

@app.post("/api/admin/doctors/{doctor_id}/slots",status_code=201)
def add_slot(doctor_id:int,x:SlotIn,x_admin_token: str|None=Header(default=None)):
    admin_guard(x_admin_token)
    if x.starts_at.tzinfo is None: raise HTTPException(422,"أرسل الموعد مع المنطقة الزمنية")
    starts=x.starts_at.astimezone(timezone.utc).isoformat()
    if x.starts_at <= datetime.now(timezone.utc): raise HTTPException(422,"الموعد يجب أن يكون في المستقبل")
    with db() as c:
        if not c.execute("SELECT id FROM doctors WHERE id=? AND active=1",(doctor_id,)).fetchone():
            raise HTTPException(404,"الطبيب غير موجود")
        try: cur=c.execute("INSERT INTO slots(doctor_id,starts_at) VALUES(?,?)",(doctor_id,starts))
        except sqlite3.IntegrityError: raise HTTPException(409,"الموعد مضاف بالفعل")
        return {"slot_id":cur.lastrowid,"starts_at":starts}

@app.get("/api/admin/bookings")
def list_bookings(x_admin_token: str|None=Header(default=None)):
    admin_guard(x_admin_token)
    with db() as c:
        rows=c.execute("""SELECT b.id AS booking_number,b.patient_name,b.patient_phone,b.status,
          s.starts_at,d.name AS doctor_name,d.clinic_name FROM bookings b
          JOIN slots s ON s.id=b.slot_id JOIN doctors d ON d.id=s.doctor_id
          ORDER BY s.starts_at""").fetchall()
        return [dict(r) for r in rows]

@app.patch("/api/admin/bookings/{booking_id}")
def update_booking(booking_id:int,x:BookingStatus,x_admin_token: str|None=Header(default=None)):
    admin_guard(x_admin_token)
    if x.status not in {"confirmed","cancelled"}: raise HTTPException(422,"الحالة confirmed أو cancelled فقط")
    with db() as c:
        cur=c.execute("UPDATE bookings SET status=? WHERE id=? AND status='pending'",(x.status,booking_id))
        if not cur.rowcount: raise HTTPException(404,"الحجز غير موجود أو تم تحديثه")
        return {"booking_number":booking_id,"status":x.status}

@app.get("/",response_class=HTMLResponse)
def home(): return PAGE

PAGE = """<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>احجز دكتورك</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f4f7fb;color:#17243a;font:16px Tahoma,Arial}header{background:#12345a;color:white;padding:24px max(18px,calc((100% - 1000px)/2))}main{max-width:1000px;margin:26px auto;padding:0 18px}.hero,.card{background:white;border:1px solid #dce5ef;border-radius:15px;padding:20px;margin-bottom:15px}.hero{background:#e6f0ff}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:14px}input,select{width:100%;padding:12px;margin:6px 0 12px;border:1px solid #bdcbdc;border-radius:8px;font:inherit}button{background:#1768c4;color:white;border:0;padding:11px 16px;border-radius:8px;cursor:pointer;font:inherit}.muted{color:#617187}.price{font-weight:bold;color:#1768c4}.notice{padding:12px;background:#edf6ff;border-radius:9px;margin:12px 0}
</style><header><h1>احجز دكتورك</h1><div>ابحث عن طبيب واحجز موعدك بسهولة</div></header><main><section class="hero"><h2>دور على الدكتور المناسب</h2><div class="grid"><label>التخصص<input id="specialty" placeholder="مثال: أسنان"></label><label>المحافظة<select id="gov"><option value="">كل المحافظات</option><option value="القاهرة">القاهرة</option><option value="القليوبية">القليوبية</option></select></label><label>المنطقة<select id="area"><option value="">كل المناطق</option><optgroup label="القاهرة"><option>الشروق</option><option>بدر</option><option>مصر الجديدة</option><option>مدينة نصر</option><option>عين شمس</option><option>التجمع الخامس</option><option>الرحاب</option><option>مدينتي</option><option>جسر السويس</option><option>النزهة</option><option>السلام</option></optgroup><optgroup label="القليوبية"><option>العبور</option><option>العبور الجديدة</option></optgroup></select></label></div><button onclick="loadDoctors()">ابحث عن أطباء</button></section><div id="message" class="notice">اختار التخصص أو المنطقة واضغط بحث لعرض الأطباء.</div><section id="doctors" class="grid"></section></main>
<script>
const areaGovernorate={'الشروق':'القاهرة','بدر':'القاهرة','مصر الجديدة':'القاهرة','مدينة نصر':'القاهرة','عين شمس':'القاهرة','التجمع الخامس':'القاهرة','الرحاب':'القاهرة','مدينتي':'القاهرة','جسر السويس':'القاهرة','النزهة':'القاهرة','السلام':'القاهرة','العبور':'القليوبية','العبور الجديدة':'القليوبية'};area.addEventListener('change',()=>{if(area.value)gov.value=areaGovernorate[area.value]||''});\nasync function loadDoctors(){const p=new URLSearchParams();if(specialty.value)p.set('specialty',specialty.value);if(gov.value)p.set('governorate',gov.value);if(area.value)p.set('area',area.value);const r=await fetch('/api/doctors?'+p);const ds=await r.json();doctors.innerHTML='';message.textContent=ds.length?'الأطباء المتاحون':'مفيش نتائج حالياً. جرّب تغيير البحث.';for(const d of ds){const el=document.createElement('article');el.className='card';el.innerHTML='<h3></h3><p class="muted"></p><p></p><p class="price"></p><button>عرض المواعيد</button><div class="slots"></div>';el.querySelector('h3').textContent=d.name;el.querySelectorAll('p')[0].textContent=d.specialty+' · '+d.governorate+' · '+d.area;el.querySelectorAll('p')[1].textContent=d.clinic_name+' — '+d.address;el.querySelectorAll('p')[2].textContent='الكشف: '+d.price_egp+' جنيه';el.querySelector('button').onclick=()=>loadSlots(d,el);doctors.append(el)}}
async function loadSlots(d,el){const r=await fetch('/api/doctors/'+d.id+'/slots');const ss=await r.json();const box=el.querySelector('.slots');box.innerHTML='';if(!ss.length){box.textContent='لا توجد مواعيد متاحة حالياً';return}for(const s of ss){const b=document.createElement('button');b.textContent=new Date(s.starts_at).toLocaleString('ar-EG');b.onclick=()=>book(s.id,d.name);box.append(b)}}
async function book(id,name){const n=prompt('اسم صاحب الحجز');if(!n)return;const phone=prompt('رقم الهاتف');if(!phone)return;const r=await fetch('/api/bookings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({slot_id:id,patient_name:n,patient_phone:phone})});const x=await r.json();alert(r.ok?'رقم طلب الحجز: '+x.booking_number+' — '+x.message:(x.detail||'تعذر الحجز'))}
loadDoctors();
</script></html>"""
