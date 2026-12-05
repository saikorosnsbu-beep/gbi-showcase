import tempfile
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch
import business, business_bridge, office, system_backup, team

class ReleaseTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.base=Path(t.name); self.root=self.base/'data'
        with office.opened(self.root) as db, business.opened(self.root/'business.sqlite3') as biz:
            business.append(biz,'p','project','demo',0,{'name':'Test','goal':'Test','state':'active'},'test')
            result=business.append(biz,'a','proposal','a',0,{'project':'demo','title':'test','body':'test','route':'qwen'},'test')
            business.append(biz,'d','decision','a',0,{'proposal':'a','digest':result['hash'],'decision':'accept_advice'},'test')
            business_bridge.enqueue(db,biz,'a')
    def test_pair(self):
        snap=self.base/'snap'; dest=self.base/'restore'
        expected=system_backup.create(self.root,snap)
        self.assertEqual(expected['tasks'],1)
        self.assertEqual(system_backup.verify(snap),expected)
        self.assertEqual(system_backup.restore(snap,dest),expected)
        with office.opened(dest) as db,business.opened(dest/'business.sqlite3') as biz:
            self.assertEqual(business_bridge.enqueue(db,biz,'a')['status'],'unchanged')
        with self.assertRaises(FileExistsError): system_backup.restore(snap,dest)
    def test_corrupt(self):
        snap=self.base/'snap'; system_backup.create(self.root,snap)
        with (snap/'office.sqlite3').open('ab') as f: f.write(b'bad')
        with self.assertRaises(ValueError): system_backup.restore(snap,self.base/'restore')
        self.assertFalse((self.base/'restore').exists())
    def test_cross_reference(self):
        with office.opened(self.root) as db:
            db.execute("UPDATE business_handoff SET task_id=999");db.commit()
        with self.assertRaises(ValueError): system_backup.create(self.root,self.base/'snap')
    def test_qwen_limit(self):
        args=team.argv('qwen','test')
        self.assertEqual(args[args.index('-n')+1],'96')
    def test_timeout_redaction(self):
        with patch('team.subprocess.run',side_effect=subprocess.TimeoutExpired(['private task'],240)):
            with self.assertRaisesRegex(RuntimeError,'timed out; no retry') as ctx: team.invoke('qwen','private task',self.root)
            self.assertNotIn('private task',str(ctx.exception))
if __name__=='__main__': unittest.main()
