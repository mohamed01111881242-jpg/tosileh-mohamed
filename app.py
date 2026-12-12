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

@app.get("/api/stats")
def stats():
    with db() as c:
        total = c.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
        rows = c.execute("SELECT status, COUNT(*) AS n FROM leads GROUP BY status").fetchall()
        counts = {r["status"]: r["n"] for r in rows}
        return {"total": total, "new": counts.get("new", 0),
                "qualified": counts.get("qualified", 0),
                "contacted": counts.get("contacted", 0),
                "won": counts.get("won", 0), "lost": counts.get("lost", 0)}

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
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#0b1220">
<title>AI Business Autopilot</title>
<style>
:root{color-scheme:dark}*{box-sizing:border-box}body{margin:0;padding:20px;background:#0b1220;color:#e8edf5;font:15px Tahoma,Arial}
main{max-width:1100px;margin:auto}.top{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
h1{margin:8px 0;font-size:27px}.muted,small{color:#9eacc0}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:13px;margin:18px 0}
.card,.stat{background:#141f31;border:1px solid #30415a;border-radius:15px;padding:17px}.stat strong{display:block;font-size:27px;margin-top:8px}
.forms{display:grid;grid-template-columns:repeat(auto-fit,minmax(290px,1fr));gap:14px}.forms .card{margin:0}
label{display:block;margin:10px 0 5px}input,textarea,select{width:100%;padding:11px;border-radius:8px;border:1px solid #40516b;background:#0d1727;color:white}
input[type=checkbox]{width:auto;accent-color:#4f8cff}button{cursor:pointer;margin-top:12px;padding:10px 15px;border:0;border-radius:8px;background:#4f8cff;color:white;font-weight:bold}
button.secondary{background:#263750}button:disabled{opacity:.6;cursor:wait}
.table-wrap{overflow-x:auto}table{width:100%;border-collapse:collapse;min-width:580px}td,th{text-align:right;padding:10px;border-bottom:1px solid #30415a}
td select{min-width:120px;padding:7px}.status{font-size:12px;color:#9eacc0}#result{white-space:pre-wrap;line-height:1.9}
.notice{margin-top:14px;padding:12px;border-radius:10px;background:#0d1727;color:#aebbd0;font-size:13px}
@media(max-width:520px){body{padding:13px}.card{padding:14px}h1{font-size:22px}}
</style></head><body><main>
<header class="top"><div><h1>AI Business Autopilot</h1><p class="muted">لوحة عربية لإدارة العملاء وفرص تحسين المواقع</p></div><button class="secondary" onclick="refreshAll()">↻ تحديث البيانات</button></header>
<section class="grid">
<div class="stat"><span class="muted">إجمالي العملاء</span><strong id="total">0</strong></div>
<div class="stat"><span class="muted">عملاء جدد</span><strong id="new">0</strong></div>
<div class="stat"><span class="muted">تم التواصل</span><strong id="contacted">0</strong></div>
<div class="stat"><span class="muted">صفقات ناجحة</span><strong id="won">0</strong></div>
</section>
<div class="forms">
<section class="card"><h2>إضافة عميل محتمل</h2><form id="lead">
<label>اسم الشركة</label><input name="company" required minlength="2" maxlength="120" placeholder="مثال: شركة النور">
<label>الموقع الإلكتروني</label><input name="website" type="url" required placeholder="https://example.com">
<label>جهة التواصل</label><input name="contact" maxlength="120">
<label>البريد الإلكتروني</label><input name="email" type="email" maxlength="254">
<label>ملاحظات</label><textarea name="notes" maxlength="2000" rows="3"></textarea>
<button id="saveLead">حفظ العميل</button></form></section>
<section class="card"><h2>تقييم فرصة تحسين موقع</h2><form id="audit">
<label>رابط الموقع</label><input name="website" type="url" required placeholder="https://example.com">
<label>درجة الأداء (0–100)</label><input name="performance" type="number" min="0" max="100" value="50">
<label><input name="has_ssl" type="checkbox" checked> الموقع يستخدم HTTPS</label>
<label><input name="mobile_ready" type="checkbox"> متوافق مع الهاتف</label>
<label><input name="clear_cta" type="checkbox"> يحتوي على زر إجراء واضح</label>
<label><input name="contact_visible" type="checkbox"> بيانات التواصل ظاهرة</label>
<button>حلّل الفرصة</button></form><div id="result" class="notice" hidden></div></section>
</div>
<section class="card"><h2>قائمة العملاء</h2><div class="table-wrap"><table><thead><tr><th>الشركة</th><th>الموقع</th><th>الحالة (يمكن تعديلها)</th><th>تاريخ الإضافة</th></tr></thead><tbody id="rows"><tr><td colspan="4">جارٍ التحميل...</td></tr></tbody></table></div>
<div class="notice">تنبيه: التقييم الحالي يعتمد على البيانات التي تدخلها يدويًا. لا يرسل النظام رسائل تلقائية ولا ينفذ مدفوعات.</div></section>
</main>
<script>
const $=s=>document.querySelector(s);
const statuses={new:'جديد',qualified:'مؤهل',contacted:'تم التواصل',won:'تمت الصفقة',lost:'مغلق'};
function esc(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
async function api(url,options){const r=await fetch(url,options);if(!r.ok){let d={};try{d=await r.json()}catch{}throw new Error(d.detail||'حدث خطأ أثناء الاتصال بالخادم')}return r.json()}
async function loadStats(){const s=await api('/api/stats');['total','new','contacted','won'].forEach(k=>$('#'+k).textContent=s[k]??0)}
async function loadLeads(){const a=await api('/api/leads');$('#rows').innerHTML=a.map(x=>'<tr><td>'+esc(x.company)+'</td><td><a href="'+esc(x.website)+'" target="_blank" rel="noopener noreferrer">'+esc(x.website)+'</a></td><td><select aria-label="حالة العميل" onchange="changeStatus('+x.id+',this.value)">'+Object.entries(statuses).map(([k,v])=>'<option value="'+k+'" '+(x.status===k?'selected':'')+'>'+v+'</option>').join('')+'</select></td><td>'+new Date(x.created_at).toLocaleDateString('ar-EG')+'</td></tr>').join('')||'<tr><td colspan="4">لا يوجد عملاء بعد. أضف أول عميل من النموذج بالأعلى.</td></tr>'}
async function refreshAll(){try{await Promise.all([loadStats(),loadLeads()])}catch(e){alert(e.message)}}
async function changeStatus(id,status){try{await api('/api/leads/'+id+'?status='+encodeURIComponent(status),{method:'PATCH'});await loadStats()}catch(e){alert(e.message);await loadLeads()}}
$('#lead').onsubmit=async e=>{e.preventDefault();const b=$('#saveLead');b.disabled=true;try{const data=Object.fromEntries(new FormData(e.target));await api('/api/leads',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});e.target.reset();await refreshAll();alert('تم حفظ العميل بنجاح')}catch(err){alert(err.message)}finally{b.disabled=false}}
$('#audit').onsubmit=async e=>{e.preventDefault();const f=new FormData(e.target),b={website:f.get('website'),performance:Number(f.get('performance'))};['has_ssl','mobile_ready','clear_cta','contact_visible'].forEach(k=>b[k]=f.has(k));try{const d=await api('/api/audit',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)});$('#result').hidden=false;$('#result').textContent='فرصة التحسين: '+d.opportunity_score+'/100 — '+d.level+'\n\n'+d.recommendations.map((v,i)=>(i+1)+'. '+v).join('\n')+'\n\n'+d.disclaimer}catch(err){alert(err.message)}}
refreshAll();
</script></body></html>"""
