import tempfile, unittest, os, stat, sqlite3
from pathlib import Path
from unittest.mock import patch
import office

class OfficeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/'office'; self.ctx=office.opened(self.root); self.db=self.ctx.__enter__(); self.addCleanup(self.ctx.__exit__,None,None,None)
    def test_memory_version_scope_dedup(self):
        self.assertTrue(office.remember(self.db,'global','rule','old','owner'))
        office.remember(self.db,'global','rule','new','owner')
        self.assertIsNone(office.remember(self.db,'global','rule','new','owner'))
        office.remember(self.db,'other','secret','not shared','owner')
        selected=office.memory(self.db,'moon')
        self.assertEqual([x['body'] for x in selected],['new'])
        self.assertEqual(self.db.execute('SELECT count(*) FROM memory').fetchone()[0],3)
    def test_priority_fifo(self):
        a=office.add(self.db,'moon','a',1); b=office.add(self.db,'moon','b',9); c=office.add(self.db,'moon','c',9)
        self.assertEqual(office.next_task(self.db)['id'],b)
        office.transition(self.db,b,('queued',),'cancelled','test')
        self.assertEqual(office.next_task(self.db)['id'],c)
    def test_two_round_handoff(self):
        office.remember(self.db,'moon','goal','test-memory','owner')
        i=office.add(self.db,'moon','test',rounds=2)
        seen=[]
        def fake(agent,prompt):
            self.assertIn('test-memory',prompt); self.assertTrue(all(x in prompt for x in seen))
            answer=f'answer-{agent}-{len(seen)}'; seen.append(answer); return answer
        ans=office.run(self.db,office.lookup(self.db,i),fake)
        self.assertEqual(seen,['answer-qwen-0','answer-claude-1','answer-codex-2','answer-claude-3','answer-codex-4'])
        self.assertEqual(ans,seen[-1]); self.assertEqual(office.lookup(self.db,i)['state'],'review_required')
        office.transition(self.db,i,('review_required',),'closed','test'); self.assertEqual(office.lookup(self.db,i)['state'],'closed')
    def test_fail_no_retry_and_evidence(self):
        i=office.add(self.db,'moon','test',rounds=1)
        def fail(n,p):
            if n=='claude': raise RuntimeError('synthetic failure')
            return 'first answer'
        with self.assertRaises(RuntimeError): office.run(self.db,office.lookup(self.db,i),fail)
        self.assertEqual(office.lookup(self.db,i)['state'],'failed'); self.assertIsNone(office.next_task(self.db))
        self.assertEqual(self.db.execute('SELECT count(*) FROM stage').fetchone()[0],1)
        office.transition(self.db,i,('failed',),'queued','test retry')
        office.run(self.db,office.lookup(self.db,i),lambda n,p:'result')
        self.assertEqual(office.lookup(self.db,i)['attempt'],2)
        self.assertEqual(self.db.execute('SELECT count(*) FROM attempt').fetchone()[0],2)
    def test_no_double_run(self):
        i=office.add(self.db,'moon','test',rounds=1); row=office.lookup(self.db,i)
        office.run(self.db,row,lambda n,p:'result')
        with self.assertRaises(ValueError): office.run(self.db,row,lambda n,p:'unexpected')
    def test_quota_guard(self):
        with patch.dict(os.environ,{},clear=True):
            with self.assertRaises(ValueError): office.preflight('qwen')
        with patch.dict(os.environ,{'GBI_INCLUDED_QUOTA_CONFIRMED':'1','OPENAI_API_KEY':'fake'},clear=True):
            with self.assertRaises(ValueError): office.preflight('qwen')
    def test_permissions_and_lock(self):
        self.assertEqual(stat.S_IMODE(self.root.stat().st_mode),0o700)
        self.assertEqual(stat.S_IMODE((self.root/'office.sqlite3').stat().st_mode),0o600)
        with self.assertRaises(ValueError):
            with office.opened(self.root): pass
    def test_backup(self):
        office.remember(self.db,'global','rule','version','owner')
        dest=office.backup(self.db,self.root)
        self.assertEqual(stat.S_IMODE(dest.stat().st_mode),0o600)
        c=sqlite3.connect(dest)
        try: self.assertEqual(c.execute('SELECT body FROM memory').fetchone()[0],'version')
        finally: c.close()
    def test_input_validation(self):
        with self.assertRaises(ValueError): office.add(self.db,'bad/project','test')
        with self.assertRaises(ValueError): office.add(self.db,'moon','a'*601)
        with self.assertRaises(ValueError): office.add(self.db,'moon','test',rounds=3)

if __name__=='__main__': unittest.main(verbosity=2)
