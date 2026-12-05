"""Offline regression for the owner-mediated Gemini path."""
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler
import office, scheduler, dashboard, business, system_backup
urlopen=build_opener(ProxyHandler({})).open

class ManualTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.root=Path(t.name)/'data'
        env=patch.dict(os.environ,{'GBI_INCLUDED_QUOTA_CONFIRMED':'1'},clear=True)
        env.start(); self.addCleanup(env.stop)
    def test_wait_does_not_block_other_tasks(self):
        with office.opened(self.root) as db:
            i=office.add(db,'test','public task',9,'manual',1)
            self.assertEqual(office.lookup(db,i)['state'],'awaiting_manual')
            self.assertEqual(scheduler.tick(db,after='00:00')['status'],'empty')
            self.assertEqual(office.next_task(db),None)
            j=office.add(db,'test','other',1,'qwen',1)
            self.assertEqual(office.next_task(db)['id'],j)
    def test_digest_and_exact_handoff(self):
        with office.opened(self.root) as db:
            office.remember(db,'test','memo','PRIVATE MEMORY','test')
            i=office.add(db,'test','public task',9,'manual',2)
            self.assertNotIn('PRIVATE MEMORY',office.manual_prompt(db,i))
            self.assertIn('public task',office.manual_prompt(db,i))
            with self.assertRaises(ValueError): office.submit_manual(db,i,'')
            with self.assertRaises(ValueError): office.submit_manual(db,i,'a'*1801)
            ans='unverified evidence: <script> and source'
            digest=office.submit_manual(db,i,ans)
            self.assertEqual(digest,office.submit_manual(db,i,ans))
            with self.assertRaises(ValueError): office.submit_manual(db,i,'different')
            seen=[]
            def fake(n,p):
                self.assertIn(ans,p)
                self.assertIn('gemini_manual_unverified',p)
                self.assertIn('PRIVATE MEMORY',p)
                seen.append(n); return 'synthetic answer'
            r=scheduler.tick(db,fake,lambda r:None,True,after='00:00')
            self.assertEqual(r['status'],'review_required')
            self.assertEqual(r['actual'],'manual')
            self.assertEqual(r['reserved'],{'claude':2,'codex':2})
            self.assertEqual(seen,['claude','codex','claude','codex'])
            stages=db.execute('SELECT agent,answer FROM stage ORDER BY rowid').fetchall()
            self.assertEqual(tuple(stages[0]),('gemini_manual_unverified',ans))
            self.assertEqual(scheduler.tick(db,after='00:00')['status'],'daily_limit')
    def test_corrupt_no_call(self):
        with office.opened(self.root) as db:
            i=office.add(db,'test','test',5,'manual',1)
            office.submit_manual(db,i,'evidence')
            db.execute('UPDATE manual_research SET answer=?',('tampered',)); db.commit()
            r=scheduler.tick(db,lambda *a:self.fail('unexpected inference'),lambda r:None,True,after='00:00')
            self.assertEqual(r['status'],'manual_answer_invalid')
            self.assertIsNone(scheduler.report(db)['dispatch'])
    def test_dashboard_submission_and_escape(self):
        s=dashboard.server(self.root,0)
        t=threading.Thread(target=s.serve_forever,daemon=True);t.start()
        self.addCleanup(s.server_close);self.addCleanup(s.shutdown)
        u='http://127.0.0.1:'+str(s.server_port)+'/'
        def post(**fields): return urlopen(Request(u,data=urlencode(fields).encode())).read().decode()
        post(csrf=s.csrf,action='add',project='test',body='public task',priority=5,route='manual',rounds=1)
        self.assertIn('Geminiへ送るプロンプト',urlopen(u+'?task=1').read().decode())
        with self.assertRaises(HTTPError): post(csrf='bad',action='manual_submit',id=1,answer='test')
        post(csrf=s.csrf,action='manual_submit',id=1,answer='<script>bad</script>')
        body=urlopen(u+'?task=1').read().decode()
        self.assertIn('&lt;script&gt;bad&lt;/script&gt;',body)
        self.assertNotIn('<script>',body)
        with office.opened(self.root) as db:
            self.assertEqual(office.lookup(db,1)['state'],'queued')
            self.assertEqual(db.execute('SELECT count(*) FROM attempt').fetchone()[0],0)
    def test_backup_restore_manual(self):
        with office.opened(self.root) as db, business.opened(self.root/'business.sqlite3'):
            i=office.add(db,'test','test',5,'manual',1)
            office.submit_manual(db,i,'evidence')
        snap=self.root.parent/'snap'; dest=self.root.parent/'restored'
        system_backup.create(self.root,snap); system_backup.restore(snap,dest)
        with office.opened(dest) as db:
            self.assertEqual(office.manual_entry(db,i),'evidence')
    def test_cancel_waiting(self):
        with office.opened(self.root) as db:
            i=office.add(db,'test','test',5,'manual',1)
            office.transition(db,i,('awaiting_manual',),'cancelled','test')
            with self.assertRaises(ValueError): office.submit_manual(db,i,'evidence')

if __name__=='__main__': unittest.main()
