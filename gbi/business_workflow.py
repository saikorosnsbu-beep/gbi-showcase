"""Offline, advisory-only work routing and approved handoff previews.

Does not call an AI, alter legacy office databases, or execute a proposal.
"""
import argparse
import json
from pathlib import Path
import business

ROLES={
    "discovery":"qwen",
    "design":"two",
    "audit":"two",
    "production":"two",
}

def suggest(db,today=None):
    """Prioritize overdue or due-today internal tasks, not external actions."""
    import datetime as dt
    today=business.date(today or dt.datetime.now(business.JST).date().isoformat())
    result=[]
    for row in business.current(db,"work"):
        p=row["payload"]
        if p["state"]!="queued" or p["role"]=="owner":continue
        result.append({"work_id":row["entity_id"],"project":p["project"],"title":p["title"],"due":p["due"],"route":ROLES[p["role"]],"priority":9 if p["due"]<today else 7 if p["due"]==today else 4,"status":"advisory_preview","external_actions_authorized":False})
    result.sort(key=lambda r:(-r["priority"],r["due"],r["work_id"]))
    return result

def handoff(db,proposal):
    """Return immutable approved advice for integration validation; never dispatch."""
    proposal=business.label(proposal)
    p=business.latest(db,"proposal",proposal)
    d=business.latest(db,"decision",proposal)
    if not p or not d:raise ValueError("proposal not reviewed")
    decision=json.loads(d["payload"])
    if decision["digest"]!=p["event_hash"] or decision["decision"]!="accept_advice":raise ValueError("proposal not accepted")
    payload=json.loads(p["payload"])
    if len(payload["project"])>40 or len(payload["body"])>600:raise ValueError("legacy office input exceeds limits")
    return {"status":"approved_internal_advice_preview","proposal_id":proposal,"proposal_hash":p["event_hash"],"project":payload["project"],"body":payload["body"],"route":payload["route"],"rounds":1,"priority":5,"requires_verified_legacy_bridge":True,"external_actions_authorized":False,"ai_calls":0}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,default=Path(__file__).resolve().parent.parent/"runs"/"office"/"business.sqlite3")
    s=p.add_subparsers(dest="command",required=True)
    s.add_parser("suggest")
    h=s.add_parser("handoff");h.add_argument("proposal")
    a=p.parse_args()
    with business.opened(a.db) as db:
        print(json.dumps(suggest(db) if a.command=="suggest" else handoff(db,a.proposal),ensure_ascii=False,indent=2))
if __name__=="__main__":
    try:main()
    except ValueError as exc:raise SystemExit(str(exc))
