"""Bounded, opt-in JST dispatch and internal review ledger; no external actions."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
import subprocess
import tempfile
import time
import office
import team

JST=timezone(timedelta(hours=9))
CAPS={'claude':2,'codex':2,'gemini':1,'qwen':1}
FALLBACK={'gemini':('gemini','qwen','two'),'qwen':('qwen','two'),'two':('two',),'manual':('manual',)}

def now_jst(): return datetime.now(JST)

def schema(db):
    db.executescript('''CREATE TABLE IF NOT EXISTS dispatch(day TEXT PRIMARY KEY, task_id INTEGER NOT NULL, attempt INTEGER NOT NULL, requested TEXT NOT NULL, actual TEXT NOT NULL, reserved TEXT NOT NULL, created TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS review(task_id INTEGER NOT NULL, attempt INTEGER NOT NULL, digest TEXT NOT NULL, decision TEXT NOT NULL, note TEXT NOT NULL, created TEXT NOT NULL, PRIMARY KEY(task_id,attempt));''')

def call_budget(route,rounds):
    return Counter(name for n in range(rounds) for name,_ in (office.ROUTES[route] if n==0 else team.ROLES[1:]))

def planned(db, now=None, after='06:30'):
    now=(now or now_jst()).astimezone(JST)
    start=datetime.strptime(after,'%H:%M').time()
    day=now.date().isoformat()
    schema(db)
    if now.time()<start: return {'status':'before_schedule','day':day}
    if db.execute('SELECT 1 FROM dispatch WHERE day=?',(day,)).fetchone(): return {'status':'daily_limit','day':day}
    if db.execute("SELECT 1 FROM task WHERE state IN ('running','review_required') LIMIT 1").fetchone(): return {'status':'review_or_recovery_pending','day':day}
    t=office.next_task(db)
    if t is None: return {'status':'empty','day':day}
    # Count legacy attempts on this JST day too, even if interrupted before a stage was recorded.
    start_utc=now.replace(hour=0,minute=0,second=0,microsecond=0).astimezone(timezone.utc).isoformat()
    if db.execute('SELECT 1 FROM attempt WHERE created>=? LIMIT 1',(start_utc,)).fetchone(): return {'status':'existing_attempt_today','day':day}
    return {'status':'ready','day':day,'task':t['id'],'requested':t['route'],'rounds':t['rounds']}

def route_specific(route,exc):
    # Never fall back for missing shared providers, paid-key guard, or unknown errors.
    message=str(exc)
    return (route=='gemini' and message in ('Missing CLI: gemini','Google eligibility/quota check failed; no fallback.')) or (route=='qwen' and message in ('Missing CLI: qwen','Missing Qwen model: bash gbi/install-qwen.sh'))

def tick(db, runner=None, check=office.preflight, live=False, now=None, after='06:30'):
    plan=planned(db,now,after)
    if plan['status']!='ready' or not live: return plan
    if runner is None: raise ValueError('live runner required')
    if os.environ.get('GBI_INCLUDED_QUOTA_CONFIRMED')!='1': return dict(plan,status='quota_confirmation_required')
    if any(os.environ.get(k) for k in team.BLOCKED-{'GH_TOKEN','GITHUB_TOKEN'}): return dict(plan,status='paid_api_guard')
    t=office.lookup(db,plan['task']); actual=None
    if t['route']=='manual':
        try: office.manual_entry(db,t['id'])
        except ValueError: return dict(plan,status='manual_answer_invalid')
    for route in FALLBACK[t['route']]:
        cost=call_budget(route,t['rounds'])
        if any(n>CAPS.get(k,0) for k,n in cost.items()): continue
        try: check(route)
        except ValueError as exc:
            if route_specific(route,exc): continue
            return dict(plan,status='preflight_blocked',reason=str(exc))
        except subprocess.TimeoutExpired:
            return dict(plan,status='preflight_timeout')
        actual=route; break
    if actual is None: return dict(plan,status='no_eligible_route')
    # Reserve the full worst-case call count *before* starting, including failed attempts.
    # The office lock spans this operation and the complete debate.
    with db:
        db.execute('INSERT INTO dispatch VALUES(?,?,?,?,?,?,?)',(plan['day'],t['id'],t['attempt']+1,t['route'],actual,json.dumps(dict(cost)),office.now()))
        if actual!=t['route']:
            db.execute('UPDATE task SET route=?,updated=? WHERE id=?',(actual,office.now(),t['id']))
            db.execute('INSERT INTO event(task_id,state,at,note) VALUES(?,?,?,?)',(t['id'],'queued',office.now(),'preflight fallback '+t['route']+' -> '+actual))
    try:
        office.run(db,office.lookup(db,t['id']),runner)
    except Exception as exc:
        return dict(plan,status='failed_no_retry',actual=actual,error=type(exc).__name__)
    return dict(plan,status='review_required',actual=actual,reserved=dict(cost))

def decide(db, task_id, decision, note=''):
    schema(db)
    if decision not in ('accept_advice','reject_advice'): raise ValueError('invalid decision')
    if len(note)>300: raise ValueError('note too long')
    t=office.lookup(db,task_id)
    if t['state']!='review_required' or not t['result']: raise ValueError('no pending result')
    digest=hashlib.sha256(t['result'].encode()).hexdigest()
    with db:
        db.execute('INSERT INTO review VALUES(?,?,?,?,?,?)',(task_id,t['attempt'],digest,decision,note,office.now()))
        db.execute('UPDATE task SET state=?,updated=? WHERE id=?',('closed',office.now(),task_id))
        db.execute('INSERT INTO event(task_id,state,at,note) VALUES(?,?,?,?)',(task_id,'closed',office.now(),decision+'; advisory only, no external authorization'))
    return digest

def report(db,now=None):
    schema(db)
    day=(now or now_jst()).astimezone(JST).date().isoformat()
    entry=db.execute('SELECT task_id,requested,actual,reserved FROM dispatch WHERE day=?',(day,)).fetchone()
    return {'day_jst':day,'daily_dispatch_cap':1,'provider_call_caps':CAPS,'dispatch':dict(entry) if entry else None,'states':dict(db.execute('SELECT state,count(*) FROM task GROUP BY state').fetchall()),'pending_review_ids':[r[0] for r in db.execute("SELECT id FROM task WHERE state='review_required' ORDER BY id LIMIT 50")],'external_actions_authorized':False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='cmd',required=True)
    t=sub.add_parser('tick'); t.add_argument('--after',default='06:30'); t.add_argument('--live',action='store_true')
    w=sub.add_parser('watch'); w.add_argument('--after',default='06:30'); w.add_argument('--live',action='store_true'); w.add_argument('--minutes',type=int,choices=range(1,16),default=15)
    sub.add_parser('report')
    r=sub.add_parser('review'); r.add_argument('id',type=int); r.add_argument('decision',choices=('accept_advice','reject_advice')); r.add_argument('--note',default='')
    a=p.parse_args()
    if a.cmd=='watch':
        deadline=time.monotonic()+60*a.minutes
        while True:
            try:
                with office.opened() as db, tempfile.TemporaryDirectory(prefix='gbi-scheduler-') as work:
                    result=tick(db,lambda n,p:team.invoke(n,p,work),live=a.live,after=a.after)
            except ValueError as exc:
                if str(exc)!='Office is busy; no concurrent runs allowed.': raise
                result={'status':'busy'}
            print(json.dumps(result,ensure_ascii=False),flush=True)
            if result['status'] not in ('before_schedule','empty','busy') or time.monotonic()>=deadline: return
            time.sleep(min(60,max(0,deadline-time.monotonic())))
    with office.opened() as db:
        if a.cmd=='review': result={'result_digest':decide(db,a.id,a.decision,a.note),'external_actions_authorized':False}
        elif a.cmd=='report': result=report(db)
        else:
            with tempfile.TemporaryDirectory(prefix='gbi-scheduler-') as work:
                result=tick(db,lambda n,p:team.invoke(n,p,work),live=a.live,after=a.after)
        print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':
    try: main()
    except ValueError as exc: raise SystemExit(str(exc))

