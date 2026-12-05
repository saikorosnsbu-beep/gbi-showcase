"""Explicit operator-only bridge: accepted internal advice -> office queue.

No model calls, no external authorization, no automatic retries or sending.
The existing scheduler is the sole recommended live dispatch path.
"""
import argparse
import json
from pathlib import Path
import business
import business_workflow
import office

def enqueue(db, biz, proposal_id):
    # Check ledger and bind the exact immutable proposal and review.
    business.verify(biz)
    preview=business_workflow.handoff(biz,proposal_id)
    office.label(preview["project"])
    office.limited(preview["body"],600)
    proposal_hash=preview["proposal_hash"]
    db.execute("""CREATE TABLE IF NOT EXISTS business_handoff(
        proposal_hash TEXT PRIMARY KEY, proposal_id TEXT NOT NULL,
        task_id INTEGER NOT NULL UNIQUE, created TEXT NOT NULL)""")
    db.execute("BEGIN IMMEDIATE")
    try:
        found=db.execute("SELECT task_id FROM business_handoff WHERE proposal_hash=?",(proposal_hash,)).fetchone()
        if found:
            task=office.lookup(db,found["task_id"])
            result={"status":"unchanged","task_id":task["id"]}
        else:
            now=office.now()
            state="awaiting_manual" if preview["route"]=="manual" else "queued"
            task_id=db.execute("""INSERT INTO task(project,body,priority,route,rounds,state,created,updated)
                VALUES(?,?,?,?,?,?,?,?)""",(preview["project"],preview["body"],preview["priority"],preview["route"],preview["rounds"],state,now,now)).lastrowid
            db.execute("INSERT INTO event(task_id,state,at,note) VALUES(?,?,?,?)",(task_id,state,now,"accepted internal advice handoff; no external authorization"))
            db.execute("INSERT INTO business_handoff VALUES(?,?,?,?)",(proposal_hash,proposal_id,task_id,now))
            result={"status":state,"task_id":task_id}
        db.commit()
    except BaseException:
        db.rollback()
        raise
    return {**result,"proposal_hash":proposal_hash,"ai_calls":0,"external_actions_authorized":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("proposal")
    p.add_argument("--apply",action="store_true",help="explicitly enqueue; default preview")
    a=p.parse_args()
    with office.opened() as db, business.opened(office.ROOT/"business.sqlite3") as biz:
        business.verify(biz)
        result=enqueue(db,biz,a.proposal) if a.apply else business_workflow.handoff(biz,a.proposal)
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=="__main__":
    try: main()
    except (ValueError,business.sqlite3.Error) as exc: raise SystemExit(str(exc))
