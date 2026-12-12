import os, sqlite3, hashlib, hmac, base64, json, secrets
from pathlib import Path
from datetime import datetime, timezone, timedelta
from contextlib import contextmanager
from fastapi import FastAPI, HTTPException, Depends
from fastapi.responses import HTMLResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field, EmailStr

DB = Path(os.getenv("DATABASE_PATH", "./data/taallam.db"))
DB.parent.mkdir(parents=True, exist_ok=True)
SECRET = os.getenv("APP_SECRET", "development-only-change-this-secret")
app = FastAPI(title="Taallam Learning Platform", version="0.1.0")
bearer = HTTPBearer(auto_error=False)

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
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL, password TEXT NOT NULL, role TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS courses(id INTEGER PRIMARY KEY, teacher_id INTEGER NOT NULL, title TEXT NOT NULL, description TEXT NOT NULL, category TEXT NOT NULL, price INTEGER NOT NULL DEFAULT 0, published INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, FOREIGN KEY(teacher_id) REFERENCES users(id));
        CREATE TABLE IF NOT EXISTS lessons(id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL, title TEXT NOT NULL, content_url TEXT NOT NULL DEFAULT '', position INTEGER NOT NULL DEFAULT 1, FOREIGN KEY(course_id) REFERENCES courses(id));
        CREATE TABLE IF NOT EXISTS enrollments(id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL, course_id INTEGER NOT NULL, created_at TEXT NOT NULL, UNIQUE(student_id,course_id));
        CREATE TABLE IF NOT EXISTS progress(id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL, lesson_id INTEGER NOT NULL, completed_at TEXT NOT NULL, UNIQUE(student_id,lesson_id));
        """)

@app.on_event("startup")
def startup(): init_db()

def now(): return datetime.now(timezone.utc).isoformat()
def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 180000).hex()
    return salt + "$" + digest

def verify_password(password, stored):
    try:
        salt, digest = stored.split("$",1)
        return hmac.compare_digest(hash_password(password,salt).split("$",1)[1],digest)
    except ValueError: return False

def make_token(user):
    payload = base64.urlsafe_b64encode(json.dumps({"id":user["id"],"exp":int((datetime.now(timezone.utc)+timedelta(days=7)).timestamp())}).encode()).decode().rstrip("=")
    sig = hmac.new(SECRET.encode(),payload.encode(),hashlib.sha256).hexdigest()
    return payload+"."+sig

def current_user(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    if not creds: raise HTTPException(401,"سجل الدخول أولاً")
    try:
        payload,sig=creds.credentials.split(".",1)
        expected=hmac.new(SECRET.encode(),payload.encode(),hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig,expected): raise ValueError()
        data=json.loads(base64.urlsafe_b64decode(payload+"="*(-len(payload)%4)))
        if data["exp"] < int(datetime.now(timezone.utc).timestamp()): raise ValueError()
        with db() as c: user=c.execute("SELECT id,name,email,role FROM users WHERE id=?",(data["id"],)).fetchone()
        if not user: raise ValueError()
        return dict(user)
    except Exception: raise HTTPException(401,"جلسة غير صالحة، سجل الدخول مجدداً")

def require_role(role):
    def check(user=Depends(current_user)):
        if user["role"] != role: raise HTTPException(403,"ليس لديك صلاحية لهذا الإجراء")
        return user
    return check

class Register(BaseModel):
    name: str = Field(min_length=2,max_length=80)
    email: str = Field(min_length=5,max_length=254)
    password: str = Field(min_length=8,max_length=128)
    role: str = "student"
class Login(BaseModel):
    email: str
    password: str
class CourseIn(BaseModel):
    title: str = Field(min_length=3,max_length=140)
    description: str = Field(min_length=10,max_length=3000)
    category: str = Field(min_length=2,max_length=60)
    price: int = Field(default=0,ge=0,le=100000)
class LessonIn(BaseModel):
    title: str = Field(min_length=2,max_length=140)
    content_url: str = Field(default="",max_length=500)
    position: int = Field(default=1,ge=1)

@app.get("/api/health")
def health(): return {"status":"ok","service":"taallam","version":"0.1.0"}

@app.post("/api/register",status_code=201)
def register(x:Register):
    if x.role not in {"student","teacher"}: raise HTTPException(400,"الدور يجب أن يكون student أو teacher")
    if "@" not in x.email: raise HTTPException(422,"البريد الإلكتروني غير صحيح")
    with db() as c:
        try:
            cur=c.execute("INSERT INTO users(name,email,password,role,created_at) VALUES(?,?,?,?,?)",(x.name.strip(),x.email.lower().strip(),hash_password(x.password),x.role,now()))
        except sqlite3.IntegrityError: raise HTTPException(409,"البريد الإلكتروني مسجل بالفعل")
        user={"id":cur.lastrowid,"name":x.name,"email":x.email.lower(),"role":x.role}
        return {"token":make_token(user),"user":user}

@app.post("/api/login")
def login(x:Login):
    with db() as c: user=c.execute("SELECT * FROM users WHERE email=?",(x.email.lower().strip(),)).fetchone()
    if not user or not verify_password(x.password,user["password"]): raise HTTPException(401,"البريد أو كلمة المرور غير صحيحة")
    u={"id":user["id"],"name":user["name"],"email":user["email"],"role":user["role"]}
    return {"token":make_token(u),"user":u}

@app.get("/api/me")
def me(user=Depends(current_user)): return user

@app.get("/api/courses")
def courses(category:str|None=None):
    with db() as c:
        sql="SELECT courses.*,users.name AS teacher_name,(SELECT COUNT(*) FROM lessons WHERE lessons.course_id=courses.id) AS lessons_count FROM courses JOIN users ON users.id=courses.teacher_id WHERE published=1"
        args=[]
        if category: sql+=" AND category=?"; args.append(category)
        return [dict(r) for r in c.execute(sql+" ORDER BY courses.id DESC",args)]

@app.post("/api/courses",status_code=201)
def create_course(x:CourseIn,user=Depends(require_role("teacher"))):
    with db() as c:
        cur=c.execute("INSERT INTO courses(teacher_id,title,description,category,price,published,created_at) VALUES(?,?,?,?,?,0,?)",(user["id"],x.title,x.description,x.category,x.price,now()))
        return dict(c.execute("SELECT * FROM courses WHERE id=?",(cur.lastrowid,)).fetchone())

@app.post("/api/courses/{course_id}/publish")
def publish(course_id:int,user=Depends(require_role("teacher"))):
    with db() as c:
        cur=c.execute("UPDATE courses SET published=1 WHERE id=? AND teacher_id=?",(course_id,user["id"]))
        if not cur.rowcount: raise HTTPException(404,"الكورس غير موجود أو لا تملكه")
        return {"published":True,"course_id":course_id}

@app.post("/api/courses/{course_id}/lessons",status_code=201)
def add_lesson(course_id:int,x:LessonIn,user=Depends(require_role("teacher"))):
    with db() as c:
        course=c.execute("SELECT id FROM courses WHERE id=? AND teacher_id=?",(course_id,user["id"])).fetchone()
        if not course: raise HTTPException(404,"الكورس غير موجود أو لا تملكه")
        cur=c.execute("INSERT INTO lessons(course_id,title,content_url,position) VALUES(?,?,?,?)",(course_id,x.title,x.content_url,x.position))
        return dict(c.execute("SELECT * FROM lessons WHERE id=?",(cur.lastrowid,)).fetchone())

@app.get("/api/courses/{course_id}")
def course_detail(course_id:int):
    with db() as c:
        course=c.execute("SELECT courses.*,users.name AS teacher_name FROM courses JOIN users ON users.id=courses.teacher_id WHERE courses.id=? AND published=1",(course_id,)).fetchone()
        if not course: raise HTTPException(404,"الكورس غير موجود")
        result=dict(course)
        result["lessons"]=[dict(r) for r in c.execute("SELECT id,title,position FROM lessons WHERE course_id=? ORDER BY position,id",(course_id,))]
        return result

@app.post("/api/courses/{course_id}/enroll",status_code=201)
def enroll(course_id:int,user=Depends(require_role("student"))):
    with db() as c:
        if not c.execute("SELECT id FROM courses WHERE id=? AND published=1",(course_id,)).fetchone(): raise HTTPException(404,"الكورس غير متاح")
        try: c.execute("INSERT INTO enrollments(student_id,course_id,created_at) VALUES(?,?,?)",(user["id"],course_id,now()))
        except sqlite3.IntegrityError: raise HTTPException(409,"أنت مسجل بالفعل في هذا الكورس")
        return {"enrolled":True,"course_id":course_id}

@app.get("/api/my-learning")
def my_learning(user=Depends(require_role("student"))):
    with db() as c:
        rows=c.execute("""SELECT courses.id,courses.title,courses.category,courses.price,users.name AS teacher_name,
        (SELECT COUNT(*) FROM lessons WHERE course_id=courses.id) AS total_lessons,
        (SELECT COUNT(*) FROM progress JOIN lessons ON lessons.id=progress.lesson_id WHERE lessons.course_id=courses.id AND progress.student_id=?) AS completed_lessons
        FROM enrollments JOIN courses ON courses.id=enrollments.course_id JOIN users ON users.id=courses.teacher_id WHERE enrollments.student_id=? ORDER BY enrollments.id DESC""",(user["id"],user["id"])).fetchall()
        return [dict(r) for r in rows]

@app.post("/api/lessons/{lesson_id}/complete")
def complete_lesson(lesson_id:int,user=Depends(require_role("student"))):
    with db() as c:
        lesson=c.execute("SELECT lessons.id,lessons.course_id FROM lessons JOIN enrollments ON enrollments.course_id=lessons.course_id WHERE lessons.id=? AND enrollments.student_id=?",(lesson_id,user["id"])).fetchone()
        if not lesson: raise HTTPException(404,"الدرس غير موجود في كورساتك")
        c.execute("INSERT OR IGNORE INTO progress(student_id,lesson_id,completed_at) VALUES(?,?,?)",(user["id"],lesson_id,now()))
        return {"completed":True,"lesson_id":lesson_id}

@app.get("/",response_class=HTMLResponse)
def home(): return PAGE

PAGE = """<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>تعلَّم | منصة الكورسات</title>
<style>
:root{color-scheme:dark}*{box-sizing:border-box}body{margin:0;background:#0b1220;color:#edf2fa;font:15px Tahoma,Arial}header{padding:22px max(18px,calc((100% - 1100px)/2));background:#111d30;border-bottom:1px solid #2a3a53;display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}main{max-width:1100px;margin:28px auto;padding:0 18px}h1{margin:0;font-size:25px}.muted{color:#a9b8cc}.hero{padding:30px;border:1px solid #30435f;border-radius:18px;background:linear-gradient(130deg,#162d4b,#132034);margin-bottom:22px}.hero h2{font-size:28px;margin:0 0 10px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:14px}.card{background:#142137;border:1px solid #30435f;border-radius:14px;padding:17px}.tag{color:#9dc3ff;font-size:12px}button{background:#397df5;color:white;border:0;border-radius:9px;padding:10px 14px;cursor:pointer;font-weight:bold;margin:4px 0}input,textarea,select{width:100%;background:#0b1729;border:1px solid #405575;border-radius:8px;padding:11px;color:white;margin:5px 0 12px}label{display:block;color:#bdc9d9}section{margin:24px 0}.hidden{display:none}.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}.course h3{margin:8px 0}.notice{padding:12px;background:#0c1829;border-radius:9px;margin:12px 0}a{color:#9dc3ff}@media(max-width:600px){.hero h2{font-size:22px}header{padding:18px}}
</style></head><body><header><div><h1>تعلَّم <span class="tag">TAALLAM</span></h1><div class="muted">مساحة واحدة للتعلم والتدريس</div></div><div class="row"><button onclick="show('catalog')">الكورسات</button><button onclick="show('account')">حسابي</button></div></header>
<main><div class="hero"><h2>اتعلم مهارة جديدة. وشارك علمك مع العالم.</h2><p class="muted">كورسات منظمة، دروس واضحة، وتقدم تقدر تتابعه خطوة بخطوة.</p><button onclick="show('catalog')">اكتشف الكورسات</button></div>
<div id="message" class="notice hidden"></div>
<section id="catalog"><div class="row"><h2>الكورسات المتاحة</h2><button onclick="loadCourses()">تحديث</button></div><div id="courses" class="grid">جاري تحميل الكورسات...</div></section>
<section id="account" class="hidden"><div class="grid"><div class="card"><h2>إنشاء حساب</h2><label>الاسم</label><input id="regName" placeholder="اسمك"><label>البريد الإلكتروني</label><input id="regEmail" type="email" placeholder="name@example.com"><label>كلمة المرور (8 أحرف على الأقل)</label><input id="regPass" type="password"><label>نوع الحساب</label><select id="regRole"><option value="student">طالب</option><option value="teacher">مدرس</option></select><button onclick="register()">إنشاء الحساب</button></div>
<div class="card"><h2>تسجيل الدخول</h2><label>البريد الإلكتروني</label><input id="loginEmail" type="email"><label>كلمة المرور</label><input id="loginPass" type="password"><button onclick="login()">دخول</button><button onclick="logout()">تسجيل خروج</button><div id="profile" class="muted"></div></div></div>
<div id="teacherPanel" class="card hidden"><h2>لوحة المدرس</h2><label>عنوان الكورس</label><input id="courseTitle"><label>الوصف</label><textarea id="courseDesc"></textarea><label>التصنيف</label><input id="courseCat" placeholder="برمجة، لغات، رياضيات..."><label>السعر بالجنيه (0 = مجاني حاليًا)</label><input id="coursePrice" type="number" min="0" value="0"><button onclick="createCourse()">إنشاء كورس</button><div id="teacherCourses"></div></div>
<div id="studentPanel" class="card hidden"><h2>تعلمي</h2><div id="learning"></div></div></section></main>
<script>
let token=localStorage.getItem('taallam_token')||'', me=null;
const headers=()=>({'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{})});
function msg(t){let e=document.getElementById('message');e.textContent=t;e.classList.remove('hidden');}
function show(id){['catalog','account'].forEach(x=>document.getElementById(x).classList.toggle('hidden',x!==id));}
async function api(url,opts={}){let r=await fetch(url,{...opts,headers:{...headers(),...(opts.headers||{})}});let d=await r.json();if(!r.ok)throw Error(d.detail||'حدث خطأ');return d;}
async function loadCourses(){try{let a=await api('/api/courses');document.getElementById('courses').innerHTML=a.length?a.map(c=>'<article class="card course"><span class="tag">'+esc(c.category)+'</span><h3>'+esc(c.title)+'</h3><p class="muted">'+esc(c.description)+'</p><p>المدرس: '+esc(c.teacher_name)+' · '+c.lessons_count+' درس</p><b>'+(c.price===0?'مجاني':'جنيه '+c.price)+'</b><br><button onclick="enroll('+c.id+')">التحق بالكورس</button></article>').join(''):'لا توجد كورسات منشورة حتى الآن. كن أول مدرس ينشر كورسه!';}catch(e){msg(e.message)}}
function esc(s){return String(s||'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
async function register(){try{let d=await api('/api/register',{method:'POST',body:JSON.stringify({name:regName.value,email:regEmail.value,password:regPass.value,role:regRole.value})});token=d.token;localStorage.setItem('taallam_token',token);me=d.user;await refreshMe();msg('تم إنشاء الحساب بنجاح');}catch(e){msg(e.message)}}
async function login(){try{let d=await api('/api/login',{method:'POST',body:JSON.stringify({email:loginEmail.value,password:loginPass.value})});token=d.token;localStorage.setItem('taallam_token',token);me=d.user;await refreshMe();msg('أهلاً '+me.name);}catch(e){msg(e.message)}}
function logout(){token='';me=null;localStorage.removeItem('taallam_token');refreshMe();msg('تم تسجيل الخروج');}
async function refreshMe(){try{me=await api('/api/me');profile.textContent='مسجل الدخول: '+me.name+' ('+(me.role==='teacher'?'مدرس':'طالب')+')';teacherPanel.classList.toggle('hidden',me.role!=='teacher');studentPanel.classList.toggle('hidden',me.role!=='student');if(me.role==='student')loadLearning();}catch(e){me=null;profile.textContent='';teacherPanel.classList.add('hidden');studentPanel.classList.add('hidden');}}
async function createCourse(){try{let c=await api('/api/courses',{method:'POST',body:JSON.stringify({title:courseTitle.value,description:courseDesc.value,category:courseCat.value,price:Number(coursePrice.value)})});msg('تم إنشاء الكورس كمسودة. أضف دروسه ثم انشره.');document.getElementById('teacherCourses').innerHTML='<p>كورس رقم '+c.id+'</p><label>عنوان الدرس الأول</label><input id="lessonTitle"><label>رابط الفيديو أو المحتوى (اختياري)</label><input id="lessonUrl" placeholder="رابط تملكه أو لديك إذن باستخدامه"><button onclick="addLesson('+c.id+')">إضافة الدرس</button><button onclick="publishCourse('+c.id+')">نشر الكورس</button>';}catch(e){msg(e.message)}}
async function addLesson(id){try{await api('/api/courses/'+id+'/lessons',{method:'POST',body:JSON.stringify({title:lessonTitle.value,content_url:lessonUrl.value,position:1})});msg('تمت إضافة الدرس');}catch(e){msg(e.message)}}
async function publishCourse(id){try{await api('/api/courses/'+id+'/publish',{method:'POST'});msg('تم نشر الكورس');loadCourses();}catch(e){msg(e.message)}}
async function enroll(id){try{await api('/api/courses/'+id+'/enroll',{method:'POST'});msg('تم تسجيلك في الكورس');loadLearning();}catch(e){msg(e.message+' — سجل الدخول كطالب أولاً')}}
async function loadLearning(){try{let a=await api('/api/my-learning');learning.innerHTML=a.length?a.map(c=>'<div class="notice"><b>'+esc(c.title)+'</b><p>'+c.completed_lessons+' من '+c.total_lessons+' درس مكتمل</p></div>').join(''):'لم تلتحق بأي كورس بعد.';}catch(e){msg(e.message)}}
loadCourses();refreshMe();
</script></body></html>"""
