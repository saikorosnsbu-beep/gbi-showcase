import tempfile
import unittest
import threading
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from urllib.parse import urlencode
import office, drive_sync, dashboard

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
    def test_sync(self):
        item={'file_id':'synthetic_document1','modified':'2026-12-01T01:00:00Z','title':'test','summary':'history'}
        manifest=lambda *r:{'version':1,'records':list(r)}
        with office.opened(self.root) as db:
            self.assertEqual(drive_sync.sync(db,manifest(item))['new'],1)
            self.assertEqual(db.execute('SELECT count(*) FROM memory').fetchone()[0],0)
            self.assertEqual(drive_sync.sync(db,manifest(item),True)['new'],1)
            self.assertEqual(drive_sync.sync(db,manifest(item),True)['unchanged'],1)
            with self.assertRaises(ValueError): drive_sync.sync(db,manifest(dict(item,summary='conflict')),True)
            with self.assertRaises(ValueError): drive_sync.sync(db,manifest(dict(item,file_id='synthetic_document2'),dict(item,modified='2026-11-01T01:00:00Z')),True)
            self.assertEqual(db.execute('SELECT count(*) FROM memory').fetchone()[0],1)
            self.assertEqual(drive_sync.sync(db,manifest(dict(item,modified='2026-12-02T01:00:00Z',summary='revision')),True)['new'],1)
            self.assertEqual(db.execute("SELECT count(*) FROM memory WHERE project='drive_history'").fetchone()[0],2)
    def test_dashboard(self):
        s=dashboard.server(self.root,0)
        t=threading.Thread(target=s.serve_forever,daemon=True); t.start()
        self.addCleanup(s.server_close); self.addCleanup(s.shutdown)
        u='http://127.0.0.1:'+str(s.server_port)+'/'
        def post(**fields): return urlopen(Request(u,data=urlencode(fields).encode())).read().decode()
        self.assertIn('GBI Office',urlopen(u).read().decode())
        with self.assertRaises(HTTPError) as e: post(csrf='bad',action='add')
        self.assertEqual(e.exception.code,403)
        fields=dict(csrf=s.csrf,action='add',project='synthetic',body='<script>alert(1)</script>',priority=5,route='qwen',rounds=1)
        self.assertIn('&lt;script&gt;',post(**fields))
        self.assertNotIn('<script>',urlopen(u+'?task=1').read().decode())
        with self.assertRaises(HTTPError): post(csrf=s.csrf,action='close',id=1)
        with self.assertRaises(HTTPError): post(**dict(fields,priority=99))
        post(csrf=s.csrf,action='cancel',id=1)
        with office.opened(self.root) as db:
            self.assertEqual(office.lookup(db,1)['state'],'cancelled')
            self.assertEqual(db.execute('SELECT count(*) FROM task').fetchone()[0],1)
if __name__=='__main__': unittest.main(verbosity=2)
