"""GBI business ledger: independent, local-only database.

No inference, sending, publishing, contracting, network traffic or credentials.
Keep the business database separate from the office queue database.
"""
from __future__ import annotations
import argparse
import contextlib
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from collections import defaultdict
from html import escape

JST = dt.timezone(dt.timedelta(hours=9))
KINDS = {
    "project": {"name", "state", "goal"},
    "lead": {"project", "label", "state"},
    "work": {"project", "title", "state", "due", "role"},
    "money": {"project", "category", "yen", "date"},
    "memory": {"project", "text", "classification"},
    "proposal": {"project", "title", "body", "route"},
    "decision": {"proposal", "digest", "decision"},
}
STATES = {
    "project": {"active", "paused", "archived", "planned"},
    "lead": {"draft", "review", "contacted", "replied", "contracted", "declined", "closed"},
    "work": {"queued", "running", "review", "done", "blocked", "cancelled"},
}
MONEY = {"sale", "receipt", "expense", "payment", "sale_refund", "cash_refund"}
ROLES = {"discovery", "design", "audit", "production", "owner"}
ROUTES = {"qwen", "gemini", "two", "manual"}
ID = re.compile(r"[A-Za-z0-9_-]{1,80}\Z")
MAX_TEXT = 4000
MAX_FILE = 4 * 1024 * 1024
ZERO = "0" * 64

def clock():
    return dt.datetime.now(JST).isoformat(timespec="microseconds")

def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)

def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()

def label(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise ValueError("invalid identifier")
    return value

def bounded(value, n=MAX_TEXT):
    if not isinstance(value, str) or not 0 < len(value.strip()) <= n or "\x00" in value:
        raise ValueError("invalid text")
    return value.strip()

def date(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("invalid date")
    return dt.date.fromisoformat(value).isoformat()

def month(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}", value):
        raise ValueError("invalid month")
    date(value + "-01")
    return value

def schema(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS biz_event (
      seq INTEGER PRIMARY KEY, event_id TEXT NOT NULL UNIQUE,
      kind TEXT NOT NULL, entity_id TEXT NOT NULL, revision INTEGER NOT NULL,
      payload TEXT NOT NULL, source TEXT NOT NULL, created TEXT NOT NULL,
      previous_hash TEXT NOT NULL, event_hash TEXT NOT NULL UNIQUE,
      UNIQUE(kind, entity_id, revision));
    CREATE INDEX IF NOT EXISTS biz_entity ON biz_event(kind,entity_id,revision);
    """)

@contextlib.contextmanager
def opened(path):
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.is_symlink():
        raise ValueError("symlink database refused")
    fd = os.open(path, os.O_CREAT | os.O_RDWR | getattr(os,"O_NOFOLLOW",0), 0o600)
    try:
        os.fchmod(fd,0o600)
    finally:
        os.close(fd)
    db = sqlite3.connect(path, timeout=5)
    db.row_factory = sqlite3.Row
    try:
        schema(db)
        yield db
    finally:
        db.close()

def latest(db, kind, entity_id):
    return db.execute("SELECT * FROM biz_event WHERE kind=? AND entity_id=? ORDER BY revision DESC LIMIT 1",(kind,entity_id)).fetchone()

def current(db, kind):
    rows = db.execute("""SELECT e.* FROM biz_event e JOIN
        (SELECT entity_id,MAX(revision) rev FROM biz_event WHERE kind=? GROUP BY entity_id) a
        ON e.entity_id=a.entity_id AND e.revision=a.rev WHERE e.kind=? ORDER BY e.entity_id""",(kind,kind))
    return [{**dict(r), "payload":json.loads(r["payload"])} for r in rows]

def normalize(kind, p):
    if kind not in KINDS or not isinstance(p,dict) or set(p)!=KINDS[kind]:
        raise ValueError("unknown kind or fields")
    p = dict(p)
    for k,v in p.items():
        if k in ("project","proposal"):
            p[k] = label(v)
        elif k=="yen":
            if type(v) is not int or not 0<v<=1_000_000_000:
                raise ValueError("yen must be positive integer")
        elif k in ("date","due"):
            p[k] = date(v)
        else:
            p[k] = bounded(v, MAX_TEXT if k in ("text","body") else 300)
    if kind in STATES and p["state"] not in STATES[kind]:
        raise ValueError("invalid state")
    if kind=="money" and p["category"] not in MONEY:
        raise ValueError("invalid money category")
    if kind=="work" and p["role"] not in ROLES:
        raise ValueError("invalid role")
    if kind=="proposal" and p["route"] not in ROUTES:
        raise ValueError("invalid route")
    if kind=="memory" and p["classification"] not in ("historical","verified","assumption"):
        raise ValueError("invalid classification")
    if kind=="decision" and (p["decision"] not in ("accept_advice","reject_advice") or not re.fullmatch(r"[a-f0-9]{64}",p["digest"])):
        raise ValueError("invalid internal decision")
    return p

def append(db, event_id, kind, entity_id, expected_revision, payload, source):
    """Atomic idempotent append; compare-and-swap prevents stale writes."""
    event_id, entity_id = label(event_id), label(entity_id)
    source = bounded(source, 500)
    if type(expected_revision) is not int or expected_revision < 0:
        raise ValueError("invalid revision")
    payload = normalize(kind,payload)
    raw = canonical(payload)
    db.execute("BEGIN IMMEDIATE")
    try:
        old = db.execute("SELECT * FROM biz_event WHERE event_id=?",(event_id,)).fetchone()
        if old:
            if (old["kind"],old["entity_id"],old["revision"],old["payload"],old["source"]) != (kind,entity_id,expected_revision+1,raw,source):
                raise ValueError("event ID conflict")
            db.commit()
            return {"status":"unchanged","revision":old["revision"],"hash":old["event_hash"]}
        prior = latest(db,kind,entity_id)
        if (prior["revision"] if prior else 0)!=expected_revision:
            raise ValueError("stale revision")
        if kind in ("money","proposal","decision") and prior:
            raise ValueError("immutable event entity")
        if "project" in payload and not latest(db,"project",payload["project"]):
            raise ValueError("unknown project")
        if prior and "project" in payload and json.loads(prior["payload"])["project"]!=payload["project"]:
            raise ValueError("project cannot be reassigned")
        if kind=="decision":
            proposal=latest(db,"proposal",payload["proposal"])
            if not proposal or proposal["event_hash"]!=payload["digest"] or entity_id!=payload["proposal"]:
                raise ValueError("decision must bind exact proposal")
        prev=db.execute("SELECT seq,event_hash FROM biz_event ORDER BY seq DESC LIMIT 1").fetchone()
        seq=(prev["seq"] if prev else 0)+1
        values=[seq,event_id,kind,entity_id,expected_revision+1,raw,source,clock(),prev["event_hash"] if prev else ZERO]
        h=digest(values)
        db.execute("INSERT INTO biz_event VALUES(?,?,?,?,?,?,?,?,?,?)",(*values,h))
        db.commit()
        return {"status":"added","revision":expected_revision+1,"hash":h}
    except BaseException:
        db.rollback()
        raise

def verify(db):
    previous=ZERO
    count=0
    for row in db.execute("SELECT * FROM biz_event ORDER BY seq"):
        count+=1
        values=[row[k] for k in ("seq","event_id","kind","entity_id","revision","payload","source","created","previous_hash")]
        if row["seq"]!=count or row["previous_hash"]!=previous or digest(values)!=row["event_hash"]:
            raise ValueError("ledger integrity failed")
        previous=row["event_hash"]
    return {"events":count,"head":previous,"integrity":"ok"}

def report(db, period=None, today=None):
    today=date(today or dt.datetime.now(JST).date().isoformat())
    period=month(period or today[:7])
    projects={r["entity_id"]:r["payload"] for r in current(db,"project")}
    totals={k:dict(sale=0,receipt=0,expense=0,payment=0,sale_refund=0,cash_refund=0,entries=0) for k in projects}
    for r in current(db,"money"):
        p=r["payload"]
        if p["date"][:7]==period:
            t=totals[p["project"]]
            t[p["category"]]+=p["yen"]
            t["entries"]+=1
    for v in totals.values():
        v["recorded_margin"]=v["sale"]-v["sale_refund"]-v["expense"]
        v["recorded_net_cash"]=v["receipt"]-v["cash_refund"]-v["payment"]
    leads=defaultdict(lambda:defaultdict(int))
    for r in current(db,"lead"):
        p=r["payload"];leads[p["project"]][p["state"]]+=1
    works=defaultdict(lambda:defaultdict(int)); overdue=[]
    for r in current(db,"work"):
        p=r["payload"];works[p["project"]][p["state"]]+=1
        if p["due"]<today and p["state"] not in ("done","cancelled"):
            overdue.append({"id":r["entity_id"],"project":p["project"],"due":p["due"],"title":p["title"]})
    decisions={r["entity_id"]:r["payload"] for r in current(db,"decision")}
    pending=[{"id":r["entity_id"],"project":r["payload"]["project"],"title":r["payload"]["title"],"digest":r["event_hash"]} for r in current(db,"proposal") if r["entity_id"] not in decisions]
    return {"month":period,"as_of_jst":today,"projects":projects,"money":totals,"leads":{k:dict(v) for k,v in leads.items()},"work":{k:dict(v) for k,v in works.items()},"overdue":overdue,"pending_advice":pending,"source":"recorded entries only; unrecorded values unknown; not complete accounting","external_actions_authorized":False}

def render_panel(db,period=None):
    """Escaped HTML fragment intended for an existing authenticated dashboard."""
    r=report(db,period)
    e=lambda x:escape(str(x),quote=True)
    pieces=["<section><h2>事業管理（記録済みデータのみ）</h2><p>月: "+e(r["month"])+"｜未レビュー: "+str(len(r["pending_advice"]))+"｜期限超過: "+str(len(r["overdue"]))+"</p>"]
    for k,p in r["projects"].items():
        m=r["money"][k]
        pieces.append("<article><h3>"+e(p["name"])+"</h3><p>"+e(p["state"])+"｜記録売上 "+str(m["sale"]-m["sale_refund"])+"円｜記録入金 "+str(m["receipt"]-m["cash_refund"])+"円｜記録差益 "+str(m["recorded_margin"])+"円</p><p>金額記録 "+str(m["entries"])+"件</p></article>")
    return "".join(pieces)+"<p>未記録の金額は不明。外部送信・契約・課金の実行機能なし。</p></section>"

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",type=Path,default=Path(__file__).resolve().parent.parent/"runs"/"office"/"business.sqlite3")
    sub=parser.add_subparsers(dest="command",required=True)
    add=sub.add_parser("append");add.add_argument("event_id");add.add_argument("kind",choices=KINDS);add.add_argument("entity_id");add.add_argument("expected_revision",type=int);add.add_argument("source")
    rep=sub.add_parser("report");rep.add_argument("--month")
    sub.add_parser("verify")
    sub.add_parser("panel")
    args=parser.parse_args()
    with opened(args.db) as db:
        if args.command=="append":
            raw=sys.stdin.read(MAX_FILE+1)
            if len(raw)>MAX_FILE:raise ValueError("input too large")
            result=append(db,args.event_id,args.kind,args.entity_id,args.expected_revision,json.loads(raw),args.source)
        elif args.command=="report":result=report(db,args.month)
        elif args.command=="verify":result=verify(db)
        else:
            print(render_panel(db));return
        print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=="__main__":
    try:main()
    except (ValueError,sqlite3.Error) as exc:raise SystemExit(str(exc))
