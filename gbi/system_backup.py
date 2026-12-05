"""Matched private office + business backup and restore into a new directory."""
import argparse
import json
import os
from pathlib import Path
import sqlite3
import business
import business_backup as bb
import business_workflow
import office

FILES = ('office.sqlite3', 'business.sqlite3')
REQUIRED = {'memory', 'task', 'attempt', 'stage', 'event'}

def verify_pair(root):
    root = Path(root)
    for name in FILES:
        if not (root/name).is_file() or (root/name).is_symlink():
            raise ValueError('missing or unsafe database')
    odb = bb.readonly(root/FILES[0])
    bdb = bb.readonly(root/FILES[1])
    try:
        if odb.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise ValueError('office integrity failed')
        tables = {x[0] for x in odb.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not REQUIRED <= tables: raise ValueError('missing office tables')
        ledger = business.verify(bdb)
        if 'business_handoff' in tables:
            for row in odb.execute('SELECT proposal_hash,proposal_id,task_id FROM business_handoff'):
                preview = business_workflow.handoff(bdb,row['proposal_id'])
                if preview['proposal_hash'] != row['proposal_hash'] or not odb.execute('SELECT 1 FROM task WHERE id=?',(row['task_id'],)).fetchone():
                    raise ValueError('inconsistent handoff')
        return {'tasks': odb.execute('SELECT count(*) FROM task').fetchone()[0], 'events': ledger['events'], 'head': ledger['head']}
    finally:
        odb.close(); bdb.close()

def snapshot(src, dst):
    fd = os.open(dst, os.O_EXCL|os.O_CREAT|os.O_WRONLY, 0o600); os.close(fd)
    target = sqlite3.connect(dst)
    try: src.backup(target)
    finally: target.close()

def create(root, destination):
    root, destination = Path(root), Path(destination)
    if any(not (root/name).is_file() for name in FILES):
        raise ValueError('both existing databases required')
    destination.mkdir(mode=0o700, exist_ok=False)
    with office.opened(root) as odb, business.opened(root/FILES[1]) as lock:
        # Existing office lock excludes queue writers; SQLite RESERVED lock excludes ledger writers.
        lock.execute('BEGIN IMMEDIATE')
        try:
            src=bb.readonly(root/FILES[1])
            try:
                snapshot(odb,destination/FILES[0])
                snapshot(src,destination/FILES[1])
            finally: src.close()
        finally: lock.rollback()
    summary=verify_pair(destination)
    manifest={'format':1,'files':{n:bb.checksum(destination/n) for n in FILES},'summary':summary}
    fd=os.open(destination/'manifest.json',os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,'w') as f:
        json.dump(manifest,f); f.flush(); os.fsync(f.fileno())
    return summary

def verify(source):
    source=Path(source); path=source/'manifest.json'
    if path.is_symlink() or path.stat().st_size>8192: raise ValueError('invalid manifest')
    manifest=json.loads(path.read_text())
    if manifest.get('format')!=1 or set(manifest.get('files',{}))!=set(FILES): raise ValueError('invalid manifest')
    for name in FILES:
        file=source/name
        if file.is_symlink() or bb.checksum(file)!=manifest['files'][name]: raise ValueError('checksum mismatch')
    result=verify_pair(source)
    if result!=manifest.get('summary'): raise ValueError('summary mismatch')
    return result

def restore(source,destination):
    source,destination=Path(source),Path(destination)
    result=verify(source)
    expected={name:bb.checksum(source/name) for name in FILES}
    destination.mkdir(mode=0o700,exist_ok=False)
    for name in FILES:
        fd=os.open(destination/name,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        with os.fdopen(fd,'wb') as out,(source/name).open('rb') as inp:
            import shutil
            shutil.copyfileobj(inp,out); out.flush(); os.fsync(out.fileno())
        if bb.checksum(destination/name)!=expected[name]: raise ValueError('copy mismatch')
    if verify_pair(destination)!=result: raise ValueError('restore mismatch')
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    s=p.add_subparsers(dest='cmd',required=True)
    c=s.add_parser('create'); c.add_argument('root',type=Path); c.add_argument('destination',type=Path)
    v=s.add_parser('verify'); v.add_argument('source',type=Path)
    r=s.add_parser('restore'); r.add_argument('source',type=Path); r.add_argument('destination',type=Path)
    a=p.parse_args()
    output=create(a.root,a.destination) if a.cmd=='create' else verify(a.source) if a.cmd=='verify' else restore(a.source,a.destination)
    print(json.dumps(output,ensure_ascii=False))
if __name__=='__main__':
    try: main()
    except (ValueError, OSError, sqlite3.Error) as exc: raise SystemExit(str(exc))
