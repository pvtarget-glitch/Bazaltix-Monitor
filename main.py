"""Bazaltix Monitor. Single worker, one local administrator."""
import asyncio
import json
import logging
import os
import secrets
import sqlite3
import time
from collections import deque
from contextlib import asynccontextmanager, contextmanager, closing
from pathlib import Path
from typing import Literal

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, SecretStr

import checks
import hub_login
import notifications

VERSION="0.1.0"
ROOT=Path(__file__).parent
DB=ROOT/"data/monitor.sqlite"
PASSWORD=os.getenv("ADMIN_PASSWORD","")
sessions={}
attempts=deque()
running=set()
PORTS=dict(crm=8080,forms=8090,docs=8100,desk=8110,portal=8120,analytics=8130,hub=8140,cms=None)


def now():
    return int(time.time())


@contextmanager
def database(write=False):
    with closing(sqlite3.connect(DB,timeout=5)) as db,db:
        db.row_factory=sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db


def initialize():
    DB.parent.mkdir(exist_ok=True)
    with database() as db:
        db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS monitors(
          id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, kind TEXT, target TEXT, interval INTEGER,
          threshold INTEGER, public INTEGER, pause INTEGER DEFAULT 0, due INTEGER DEFAULT 0,
          failures INTEGER DEFAULT 0, first_fail INTEGER, down INTEGER DEFAULT 0,
          expires INTEGER, warned INTEGER, revision INTEGER DEFAULT 1, UNIQUE(kind,target));
        CREATE TABLE IF NOT EXISTS samples(
          id INTEGER PRIMARY KEY, service INTEGER REFERENCES monitors ON DELETE CASCADE,
          at INTEGER, ok INTEGER, ms INTEGER, detail TEXT);
        CREATE INDEX IF NOT EXISTS recent ON samples(service,at,id);
        CREATE TABLE IF NOT EXISTS events(
          id INTEGER PRIMARY KEY, service INTEGER REFERENCES monitors ON DELETE CASCADE,
          at INTEGER, kind TEXT, detail TEXT);
        CREATE TABLE IF NOT EXISTS deliveries(
          event INTEGER REFERENCES events ON DELETE CASCADE, channel TEXT,
          attempts INTEGER DEFAULT 0, due INTEGER, PRIMARY KEY(event,channel));
        """)


def event(db,mid,at,kind,detail):
    eid=db.execute("INSERT INTO events(service,at,kind,detail) VALUES(?,?,?,?)",(mid,at,kind,detail)).lastrowid
    db.executemany("INSERT INTO deliveries(event,channel,due) VALUES(?,?,?)",
                   [(eid,c,at) for c in notifications.channels()])


def record(row,result,at):
    ok,detail,expires,ms=result
    mid=row["id"]
    with database(True) as db:
        m=db.execute("SELECT * FROM monitors WHERE id=? AND revision=?",(mid,row["revision"])).fetchone()
        if not m or m["pause"]>at:
            return
        db.execute("INSERT INTO samples(service,at,ok,ms,detail) VALUES(?,?,?,?,?)",(mid,at,ok,ms,detail))
        failures=0 if ok else m["failures"]+1
        first=None if ok else m["first_fail"] or at
        down=m["down"]
        if not down and failures>=m["threshold"]:
            down=1
            event(db,mid,at,"down",f"Сервис недоступен · {detail}")
        elif down and ok:
            down=0
            elapsed=max(0,at-m["first_fail"])
            event(db,mid,at,"up",f"Доступ восстановлен · простой {elapsed//60} мин {elapsed%60} с")
        warned=m["warned"]
        if expires and expires-at<=14*86400 and warned!=expires:
            event(db,mid,at,"tls","Сертификат истекает "+time.strftime("%d.%m.%Y",time.gmtime(expires)))
            warned=expires
        db.execute("""UPDATE monitors SET due=?,failures=?,first_fail=?,down=?,expires=COALESCE(?,expires),
                   warned=?,pause=0 WHERE id=?""",(at+m["interval"],failures,first,down,expires,warned,mid))


async def run(row):
    mid=row["id"]
    if mid in running:
        return
    running.add(mid)
    try:
        record(row,await checks.measure(row["kind"],row["target"]),now())
    finally:
        running.discard(mid)


async def scheduler():
    cleanup=0
    while True:
        try:
            at=now()
            if at>=cleanup:
                with database(True) as db:
                    db.execute("DELETE FROM samples WHERE at<?",(at-30*86400,))
                    db.execute("DELETE FROM events WHERE at<?",(at-90*86400,))
                cleanup=at+3600
            with database() as db:
                rows=db.execute("SELECT * FROM monitors WHERE due<=? AND pause<=? ORDER BY due,id LIMIT 8",(at,at)).fetchall()
            await asyncio.gather(*(run(row) for row in rows))
        except Exception:
            logging.error("Check cycle failed")
        await asyncio.sleep(1)


async def deliver():
    with database() as db:
        job=db.execute("""SELECT d.*,e.detail,m.name FROM deliveries d JOIN events e ON d.event=e.id
                         JOIN monitors m ON e.service=m.id WHERE d.due<=? AND d.attempts<5
                         AND NOT EXISTS (
                           SELECT 1 FROM deliveries prev JOIN events older ON older.id=prev.event
                           WHERE prev.channel=d.channel AND prev.event<d.event
                           AND older.service=e.service AND prev.attempts<5)
                         ORDER BY d.event LIMIT 1""",(now(),)).fetchone()
    if not job:
        return
    args=(job["event"],job["channel"])
    try:
        await asyncio.to_thread(notifications.send,job["channel"],f'Bazaltix Monitor · {job["name"]}\n{job["detail"]}')
    except Exception:
        with database(True) as db:
            db.execute("UPDATE deliveries SET attempts=attempts+1,due=? WHERE event=? AND channel=?",
                       (now()+60*2**job["attempts"],*args))
    else:
        with database(True) as db:
            db.execute("DELETE FROM deliveries WHERE event=? AND channel=?",args)


async def sender():
    while True:
        try:
            await deliver()
        except sqlite3.Error:
            logging.error("Notification queue unavailable")
        await asyncio.sleep(2)


@asynccontextmanager
async def lifespan(app):
    if len(PASSWORD)<16:
        raise RuntimeError("Run ./setup.sh or set ADMIN_PASSWORD (16+ characters)")
    initialize()
    tasks=[asyncio.create_task(fn()) for fn in (scheduler,sender)]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
        sessions.clear()
        attempts.clear()


app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
app.mount("/static",StaticFiles(directory=ROOT/"static"),name="static")


@app.middleware("http")
async def protect(req:Request,call_next):
    res=await call_next(req)
    res.headers["Cache-Control"]="no-store"
    res.headers["X-Content-Type-Options"]="nosniff"
    res.headers["Referrer-Policy"]="no-referrer"
    res.headers.setdefault("Content-Security-Policy","default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
    return res


@app.get("/")
@app.get("/status")
def home():
    return FileResponse(ROOT/"static/index.html")


@app.get("/logo.svg")
def logo():
    return FileResponse(ROOT/"assets/logo.svg")


@app.get("/api/health")
def health():
    with database() as db:
        db.execute("SELECT id FROM monitors LIMIT 1")
    return dict(status="ok",version=VERSION)


@app.get("/.well-known/bazaltix.json")
def manifest():
    return dict(id="monitor",name="Bazaltix Monitor",spec="1.0",version=VERSION,
                api=["monitor.status.v1"],accepts=[],publishes=[])


def issue(account,ttl):
    if account!="admin":
        return None
    token=secrets.token_urlsafe(32)
    sessions["Bearer "+token]=time.monotonic()+ttl
    for key,expiry in list(sessions.items()):
        if expiry<=time.monotonic():
            sessions.pop(key,None)
    return token


hub_login.install(app,"monitor","monitor",lambda:DB,issue)


class Login(BaseModel):
    password:SecretStr


@app.post("/api/login")
async def login(data:Login):
    t=time.monotonic()
    while attempts and attempts[0]<t-60:
        attempts.popleft()
    if len(attempts)>=10:
        raise HTTPException(429,"Повторите через минуту")
    if not secrets.compare_digest(PASSWORD.encode(),data.password.get_secret_value().encode()):
        attempts.append(t)
        raise HTTPException(401,"Неверный пароль")
    return dict(token=issue("admin",43200))


def admin(request:Request):
    key=request.headers.get("authorization","")
    if sessions.get(key,0)<=time.monotonic():
        raise HTTPException(401,"Войдите снова")
    return key


@app.post("/api/logout")
def logout(key=Depends(admin)):
    sessions.pop(key,None)
    return {}


class Monitor(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    name:str=Field(min_length=1,max_length=80,pattern=r"^[^\x00-\x1f]+$")
    kind:Literal["http","tcp","dns"]
    target:str=Field(min_length=1,max_length=500)
    interval:Literal[60,300,900]=60
    threshold:int=Field(default=3,ge=1,le=10)
    public:bool=False


def lookup(db,mid):
    row=db.execute("SELECT * FROM monitors WHERE id=?",(mid,)).fetchone()
    if not row:
        raise HTTPException(404,"Проверка удалена")
    return row


@app.post("/api/monitors")
def create(body:Monitor,key=Depends(admin)):
    try:
        checks.parse(body.kind,body.target)
    except ValueError:
        raise HTTPException(422,"Проверьте адрес. Используйте URL без параметров, хост с портом для TCP или домен для DNS.")
    with database(True) as db:
        if db.execute("SELECT count(*) FROM monitors").fetchone()[0]>=100:
            raise HTTPException(409,"Достигнут лимит в 100 проверок")
        cur=db.execute("""INSERT OR IGNORE INTO monitors(name,kind,target,interval,threshold,public)
                          VALUES(:name,:kind,:target,:interval,:threshold,:public)""",body.model_dump())
        if not cur.rowcount:
            raise HTTPException(409,"Адрес уже добавлен")
        return {"id":cur.lastrowid}


class Settings(BaseModel):
    name:str=Field(min_length=1,max_length=80,pattern=r"^[^\x00-\x1f]+$")
    interval:Literal[60,300,900]
    threshold:int=Field(ge=1,le=10)
    public:bool


@app.put("/api/monitors/{mid}")
def edit(mid:int,body:Settings,key=Depends(admin)):
    with database(True) as db:
        lookup(db,mid)
        db.execute("""UPDATE monitors SET name=:name,interval=:interval,threshold=:threshold,
            public=:public,revision=revision+1,due=0 WHERE id=:id""",dict(body.model_dump(),id=mid))
    return {}


@app.delete("/api/monitors/{mid}")
def remove(mid:int,key=Depends(admin)):
    with database(True) as db:
        lookup(db,mid)
        db.execute("DELETE FROM monitors WHERE id=?",(mid,))
    return {}


@app.post("/api/monitors/{mid}/pause")
def pause(mid:int,minutes:Literal["0","30","120","1440"],key=Depends(admin)):
    until=now()+int(minutes)*60 if minutes!="0" else 0
    with database(True) as db:
        lookup(db,mid)
        db.execute("""UPDATE monitors SET pause=?,due=?,revision=revision+1,
            failures=CASE WHEN down THEN failures ELSE 0 END,
            first_fail=CASE WHEN down THEN first_fail ELSE NULL END WHERE id=?""",(until,until,mid))
    return {}


def snapshot(public):
    at=now()
    with database() as db:
        rows=[]
        for m in db.execute("SELECT * FROM monitors WHERE public=1 OR ? ORDER BY id DESC",(not public,)):
            samples=db.execute("SELECT at,ok,ms,detail FROM samples WHERE service=? ORDER BY at DESC,id DESC LIMIT 60",(m["id"],)).fetchall()
            stats=db.execute("SELECT count(*),sum(ok) FROM samples WHERE service=? AND at>=?",(m["id"],at-86400)).fetchone()
            status=("paused" if m["pause"]>at else "unknown" if not samples or at-samples[0]["at"]>m["interval"]*2+30
                    else "down" if m["down"] else "warning" if m["failures"] else "up")
            rows.append(dict(name=m["name"],status=status,uptime=round(stats[1]*100/stats[0],2) if stats[0] else None,
                             last=samples[0]["at"] if samples else None,
                             samples=[dict(at=r["at"],ok=r["ok"],ms=r["ms"]) if public else dict(r) for r in reversed(samples)],
                             **({} if public else {k:m[k] for k in m.keys() if k!="name"})))
        if public:
            return dict(items=rows,time=at)
        events=db.execute("""SELECT m.name,e.at,e.kind,e.detail FROM events e JOIN monitors m ON e.service=m.id
                            ORDER BY e.id DESC LIMIT 100""")
        return dict(items=rows,time=at,version=VERSION,events=list(map(dict,events)),channels=notifications.channels(),
                    failed=db.execute("SELECT COUNT(*) FROM deliveries WHERE attempts>=5").fetchone()[0])


@app.get("/api/dashboard")
def dashboard(key=Depends(admin)):
    return snapshot(False)


@app.get("/api/status")
def status():
    return snapshot(True)


@app.get("/api/monitors/{mid}/history")
def history(mid:int,days:int=1,key=Depends(admin)):
    if days not in (1,7,30):
        raise HTTPException(400)
    step=days*900
    with database() as db:
        lookup(db,mid)
        rows=db.execute("""SELECT (at/?)*? AS at,round(avg(ms)) AS ms,min(ok) AS ok,count(*) AS n
                         FROM samples WHERE service=? AND at>=? GROUP BY 1 ORDER BY 1""",
                        (step,step,mid,now()-days*86400))
        return list(map(dict,rows))


@app.post("/api/discover")
async def discover(key=Depends(admin)):
    async def fetch(url):
        async with client.stream("GET",url,headers={"Accept-Encoding":"identity"}) as res:
            res.raise_for_status()
            raw=bytearray()
            async for chunk in res.aiter_bytes(16384):
                raw.extend(chunk)
                if len(raw)>65536:
                    raise ValueError()
            return raw

    async def identify(pid,port):
        url=os.getenv(pid.upper()+"_URL",f"http://127.0.0.1:{port}" if port else "").rstrip("/")
        if not url:
            return
        try:
            checks.parse("http",url)
            path="/admin" if pid=="cms" else "/api/health"
            raw=await fetch(url+path)
            if pid=="cms":
                if "Bazaltix CMS" not in raw.decode():
                    return
            else:
                data=json.loads(raw)
                if data.get("status")!="ok" or not data.get("version"):
                    return
                if pid=="crm":
                    if data.get("db")!="ok":
                        return
                elif json.loads(await fetch(url+"/.well-known/bazaltix.json")).get("id")!=pid:
                    return
            return dict(name="Bazaltix "+(pid.upper() if pid in ("cms","crm") else pid.title()),target=url+path)
        except (ValueError,httpx.HTTPError,AttributeError,RecursionError):
            return
    async def limited(pid,port):
        try:
            return await asyncio.wait_for(identify(pid,port),4)
        except asyncio.TimeoutError:
            return None

    async with httpx.AsyncClient(timeout=2,trust_env=False) as client:
        results=await asyncio.gather(*(limited(pid,port) for pid,port in PORTS.items()))
    return [r for r in results if r]


if __name__=="__main__":
    import uvicorn
    uvicorn.run(app,host="127.0.0.1",port=int(os.getenv("MONITOR_PORT","8150")),access_log=False,proxy_headers=False)
