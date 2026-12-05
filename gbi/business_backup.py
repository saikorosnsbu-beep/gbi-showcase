"""Create/verify SQLite snapshots and restore only to a NEW database path."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sqlite3

import business

TABLES = {"biz_event"}

def checksum(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""):h.update(block)
    return h.hexdigest()

def readonly(path):
    db=sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True)
    db.row_factory=sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    return db

def inspect(path):
    db=readonly(path)
    try:
        if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("SQLite integrity failed")
        names={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not TABLES<=names:raise ValueError("required tables missing")
        return business.verify(db)
    finally:db.close()

def create(db, destination):
    """No overwrite. Directory is private, unique per snapshot."""
    destination=Path(destination)
    destination.mkdir(mode=0o700,parents=False,exist_ok=False)
    snapshot=destination/"business.sqlite3"
    fd=os.open(snapshot,os.O_CREAT|os.O_EXCL|os.O_RDWR,0o600);os.close(fd)
    copy=sqlite3.connect(snapshot)
    try:db.backup(copy)
    finally:copy.close()
    result=inspect(snapshot)
    manifest={"format":1,"file":"business.sqlite3","sha256":checksum(snapshot),"size":snapshot.stat().st_size,**result,"created":business.clock()}
    fd=os.open(destination/"manifest.json",os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,"w",encoding="utf-8") as f:
        json.dump(manifest,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
    return manifest

def validate(source):
    source=Path(source)
    snap=source/"business.sqlite3";meta=source/"manifest.json"
    if snap.is_symlink() or meta.is_symlink():raise ValueError("symlink refused")
    if meta.stat().st_size>16384:raise ValueError("manifest too large")
    manifest=json.loads(meta.read_text(encoding="utf-8"))
    if manifest.get("format")!=1 or manifest.get("file")!="business.sqlite3":raise ValueError("unsupported snapshot")
    if snap.stat().st_size!=manifest.get("size") or checksum(snap)!=manifest.get("sha256"):raise ValueError("snapshot checksum mismatch")
    ins=inspect(snap)
    if any(ins[k]!=manifest.get(k) for k in ("events","head","integrity")):raise ValueError("ledger manifest mismatch")
    return manifest

def restore(source,destination):
    """Copy validated snapshot into an exclusive file; never replace production DB."""
    source,destination=Path(source),Path(destination)
    meta=validate(source)
    destination.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    fd=os.open(destination,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    try:
        with os.fdopen(fd,"wb") as out, (source/"business.sqlite3").open("rb") as inp:
            for block in iter(lambda:inp.read(1024*1024),b""):out.write(block)
            out.flush();os.fsync(out.fileno())
        if checksum(destination)!=meta["sha256"]:raise ValueError("restored checksum mismatch")
        inspect(destination)
    except BaseException:
        # Remove only the new, incomplete file created by this invocation.
        destination.unlink(missing_ok=True)
        raise
    return {"status":"restored_to_new_path","events":meta["events"],"head":meta["head"]}

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="command",required=True)
    c=sub.add_parser("create");c.add_argument("db",type=Path);c.add_argument("destination",type=Path)
    v=sub.add_parser("verify");v.add_argument("source",type=Path)
    r=sub.add_parser("restore");r.add_argument("source",type=Path);r.add_argument("destination",type=Path)
    a=p.parse_args()
    if a.command=="create":
        if not a.db.is_file():raise ValueError("database missing")
        with business.opened(a.db) as db:result=create(db,a.destination)
    elif a.command=="verify":result=validate(a.source)
    else:result=restore(a.source,a.destination)
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=="__main__":
    try:main()
    except (ValueError,OSError,sqlite3.Error) as exc:raise SystemExit(str(exc))
