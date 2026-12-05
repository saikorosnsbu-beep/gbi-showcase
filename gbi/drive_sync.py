"""Import curated, connector-read Drive summaries; never write to Drive."""
import argparse
import hashlib
import json
import re
import sys
from datetime import datetime
import office


def sync(db, payload, apply=False):
    if not isinstance(payload, dict) or payload.get('version') != 1 or not isinstance(payload.get('records'), list) or len(payload['records']) > 50:
        raise ValueError('invalid manifest')
    records = []
    seen = set()
    for item in payload['records']:
        if not isinstance(item, dict) or set(item) != {'file_id','modified','title','summary'} or not all(isinstance(v, str) for v in item.values()):
            raise ValueError('invalid record')
        fid, mod, title, body = [item[k].strip() for k in ('file_id','modified','title','summary')]
        if not re.fullmatch(r'[A-Za-z0-9_-]{10,80}', fid) or fid in seen or not 0 < len(title) <= 80 or not 0 < len(body) <= 450 or len(mod) > 30:
            raise ValueError('invalid record fields')
        dt = datetime.fromisoformat(mod.replace('Z','+00:00'))
        if dt.utcoffset() is None:
            raise ValueError('timezone required')
        seen.add(fid)
        records.append((fid, mod, title, body, dt, hashlib.sha256((title+'\n'+body).encode()).hexdigest()))
    exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='drive_sync'").fetchone()
    planned = []
    for fid, mod, title, body, dt, digest in records:
        old = db.execute('SELECT modified,digest FROM drive_sync WHERE file_id=?',(fid,)).fetchone() if exists else None
        if old:
            previous = datetime.fromisoformat(old[0].replace('Z','+00:00'))
            if dt < previous or (dt == previous and digest != old[1]):
                raise ValueError('stale or conflicting revision')
            if dt == previous:
                continue
        planned.append((fid,mod,title,body,digest))
    if apply:
        with db:
            db.execute('CREATE TABLE IF NOT EXISTS drive_sync(file_id TEXT PRIMARY KEY, modified TEXT NOT NULL, title TEXT NOT NULL, digest TEXT NOT NULL)')
            for fid,mod,title,body,digest in planned:
                key = 'drive_'+hashlib.sha256(fid.encode()).hexdigest()[:32]
                db.execute('INSERT INTO memory(project,key,body,source,created) VALUES(?,?,?,?,?)',('drive_history',key,body,'Drive:'+fid+'@'+mod,office.now()))
                db.execute('INSERT OR REPLACE INTO drive_sync VALUES(?,?,?,?)',(fid,mod,title,digest))
    return {'mode':'apply' if apply else 'dry-run','new':len(planned),'unchanged':len(records)-len(planned)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    try:
        raw=sys.stdin.read(100001)
        if len(raw)>100000: raise ValueError('manifest too large')
        with office.opened() as db:
            print(json.dumps(sync(db,json.loads(raw),args.apply)))
    except (ValueError, KeyError) as exc:
        sys.exit('Import rejected: '+str(exc))
