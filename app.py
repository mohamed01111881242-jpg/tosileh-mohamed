import os, sqlite3
from pathlib import Path
from datetime import datetime, timezone
from contextlib import contextmanager
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field, HttpUrl

DB = Path(os.getenv("DATABASE_PATH", "./data/autopilot.db"))
DB.parent.mkdir(parents=True, exist_ok=True)
app = FastAPI(title="AI Business Autopilot", version="0.1.0")

@contextmanager
def db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()

def init_db():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS leads (
          id INTEGER PRIMARY KEY AUTOINCREMENT, company TEXT NOT NULL,
          website TEXT NOT NULL, contact TEXT DEFAULT '', email TEXT DEFAULT '',
          notes TEXT DEFAULT '', status TEXT NOT NULL DEFAULT 'new',
          created_at TEXT NOT NULL)""")

@app.on_event("startup")
def startup():
    init_db()

class Lead(BaseModel):
    company: str = Field(min_length=2, max_length=120)
    website: HttpUrl
    contact: str = Field(default="", max_length=120)
    email: str = Field(default="", max_length=254)
    notes: str = Field(default="", max_length=2000)

class Audit(BaseModel):
    website: HttpUrl
    has_ssl: bool = True
    mobile_ready: bool = False
    clear_cta: bool = False
    contact_visible: bool = False
    performance: int = Field(default=50, ge=0, le=100)

@app.get("/api/health")
def health():
    return {"status":"ok","service":"ai-business-autopilot","version":"0.1.0"}

@app.get("/", response_class=HTMLResponse)
def home():
    return PAGE

@app.get("/api/leads")
def leads():
    with db() as c:
        return [dict(r) for r in c.execute("SELECT * FROM leads ORDER BY id DESC LIMIT 500")]

@app.post("/api/leads", status_code=201)
def add_lead(x: Lead):
    with db() as c:
        cur = c.execute("INSERT INTO leads(company,website,contact,email,notes,status,created_at) VALUES(?,?,?,?,?,'new',?)",
          (x.company,str(x.website),x.contact,x.email,x.notes,datetime.now(timezone.utc).isoformat()))
        return dict(c.execute("SELECT * FROM leads WHERE id=?",(cur.lastrowid,)).fetchone())

@app.patch("/api/leads/{lead_id}")
def change_status(lead_id: int, status: str):
    if status not in {"new","qualified","contacted","won","lost"}:
        raise HTTPException(400, "Invalid status")
    with db() as c:
        cur = c.execute("UPDATE leads SET status=? WHERE id=?",(status,lead_id))
        if not cur.rowcount:
            raise HTTPException(404, "Lead not found")
        return dict(c.execute("SELECT * FROM leads WHERE id=?",(lead_id,)).fetchone())

@app.post("/api/audit")
def audit(x: Audit):
    checks = [
      (not x.has_ssl,20,"تفعيل HTTPS لحماية الزوار وزيادة الثقة."),
      (not x.mobile_ready,25,"تحسين تجربة الهاتف والشاشات الصغيرة."),
      (not x.clear_cta,20,"إضافة زر واضح لاتخاذ الإجراء."),
      (not x.contact_visible,15,"إظهار بيانات التواصل بوضوح."),
      (x.performance < 70,20,"تحسين سرعة تحميل الصفحة والصور.")
    ]
    tips = [tip for failed,points,tip in checks if failed]
    score = min(100,sum(points for failed,points,tip in checks if failed))
    return {"website":str(x.website),"opportunity_score":score,
      "level":"مرتفعة" if score>=60 else "متوسطة" if score>=30 else "منخفضة",
      "recommendations":tips or ["المؤشرات المدخلة جيدة؛ راجع التحليلات وتجربة المستخدم."],
      "disclaimer":"تقييم أولي مبني على البيانات المدخلة، وليس فحصاً آلياً للموقع."}

PAGE = """<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>AI Business Autopilot</title>
<style>
body{margin:0;padding:22px;background:#0b1220;color:#e8edf5;font:16px Tahoma,Arial}
main{max-width:1000px;margin:auto}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:16px}
.card{background:#141f31;border:1px solid #30415a;border-radius:15px;padding:18px;margin:16px 0}
label{display:block;margin:10px 0 5px}input,textarea{width:100%;box-sizing:border-box;padding:10px;border-radius:8px;border:1px solid #40516b;background:#0d1727;color:white}
input[type=checkbox]{width:auto}button{margin-top:12px;padding:10px 16px;border:0;border-radius:8px;background:#4f8cff;color:white}
table{width:100%;border-collapse:collapse}td,th{text-align:right;padding:9px;border-bottom:1px solid #30415a}
small{color:#9eacc0}#result{white-space:pre-wrap;line-height:1.8}
</style></head><body><main><h1>AI Business Autopilot</h1>
<p>لوحة عربية لإدارة العملاء المحتملين وتقييم فرص تحسين المواقع.</p>
<div class="grid"><section class="card"><h2>إضافة عميل</h2><form id="lead">
<label>اسم الشركة</label><input name="company" required minlength="2">
<label>الموقع</label><input name="website" type="url" required placeholder="https://example.com">
<label>جهة التواصل</label><input name="contact"><label>البريد</label><input name="email" type="email">
<label>ملاحظات</label><textarea name="notes"></textarea><button>حفظ العميل</button></form></section>
<section class="card"><h2>تقييم فرصة</h2><form id="audit">
<label>الموقع</label><input name="website" type="url" required placeholder="https://example.com">
<label>درجة الأداء 0–100</label><input name="performance" type="number" min="0" max="100" value="50">
<label><input name="has_ssl" type="checkbox" checked> HTTPS</label>
<label><input name="mobile_ready" type="checkbox"> متوافق مع الهاتف</label>
<label><input name="clear_cta" type="checkbox"> زر إجراء واضح</label>
<label><input name="contact_visible" type="checkbox"> بيانات التواصل ظاهرة</label>
<button>حلّل الفرصة</button></form><p id="result"></p></section></div>
<section class="card"><h2>العملاء المحتملون</h2><button onclick="load()">تحديث</button>
<table><thead><tr><th>الشركة</th><th>الموقع</th><th>الحالة</th><th>التاريخ</th></tr></thead><tbody id="rows"></tbody></table>
<small>لا يرسل هذا الإصدار رسائل ولا ينفذ مدفوعات. التقييم يعتمد على البيانات التي تدخلها.</small></section></main>
<script>
const $=s=>document.querySelector(s);
function esc(s){return String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
async function load(){let r=await fetch('/api/leads'),a=await r.json();$('#rows').innerHTML=a.map(x=>'<tr><td>'+esc(x.company)+'</td><td>'+esc(x.website)+'</td><td>'+esc(x.status)+'</td><td>'+new Date(x.created_at).toLocaleDateString('ar-EG')+'</td></tr>').join('')||'<tr><td colspan="4">لا يوجد عملاء بعد</td></tr>'}
$('#lead').onsubmit=async e=>{e.preventDefault();let b=Object.fromEntries(new FormData(e.target));let r=await fetch('/api/leads',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)});if(!r.ok){alert('تعذر الحفظ');return}e.target.reset();load()}
$('#audit').onsubmit=async e=>{e.preventDefault();let f=new FormData(e.target),b={website:f.get('website'),performance:Number(f.get('performance'))};['has_ssl','mobile_ready','clear_cta','contact_visible'].forEach(k=>b[k]=f.has(k));let r=await fetch('/api/audit',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)}),d=await r.json();$('#result').textContent='فرصة التحسين: '+d.opportunity_score+'/100 — '+d.level+'\\n'+d.recommendations.join('\\n')+'\\n'+d.disclaimer}
fetch('/api/health').then(r=>r.json()).then(()=>document.title='AI Business Autopilot');load();
</script></body></html>"""
