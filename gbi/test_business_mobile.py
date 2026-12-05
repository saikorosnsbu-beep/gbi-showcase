import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import Request,build_opener,ProxyHandler
from urllib.parse import urlencode
from urllib.error import HTTPError
import dashboard,office,business
urlopen=build_opener(ProxyHandler({})).open

class MobileTest(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);self.root=Path(d.name)
        s=dashboard.server(self.root,0);self.s=s
        t=threading.Thread(target=s.serve_forever,daemon=True);t.start()
        self.addCleanup(s.server_close);self.addCleanup(s.shutdown)
        self.url='http://127.0.0.1:'+str(s.server_port)+'/'
    def post(self,**fields):
        fields.setdefault('csrf',self.s.csrf)
        return urlopen(Request(self.url,data=urlencode(fields).encode())).read().decode()
    def add(self,kind,entity,event,**payload):
        return self.post(action='biz_append',kind=kind,entity=entity,event=event,revision=0,source='synthetic',**payload)
    def test_review_queue_and_replay(self):
        self.add('project','demo','p',name='<script>test</script>',state='active',goal='synthetic')
        self.add('proposal','adv','a',project='demo',title='test',body='test',route='manual')
        with business.opened(self.root/'business.sqlite3') as db: digest=business.latest(db,'proposal','adv')['event_hash']
        with self.assertRaises(HTTPError):self.post(action='biz_queue',entity='adv',digest=digest)
        with self.assertRaises(HTTPError):self.post(action='biz_review',entity='adv',digest='0'*64,decision='accept_advice')
        with self.assertRaises(HTTPError):self.post(action='biz_review',entity='adv',digest=digest,decision='accept_advice',csrf='bad')
        self.post(action='biz_review',entity='adv',digest=digest,decision='accept_advice')
        self.post(action='biz_review',entity='adv',digest=digest,decision='accept_advice')
        html=self.post(action='biz_queue',entity='adv',digest=digest)
        self.assertNotIn('<script>',html);self.assertIn('&lt;script&gt;',html)
        self.post(action='biz_queue',entity='adv',digest=digest)
        with office.opened(self.root) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM task').fetchone()[0],1)
            self.assertEqual(office.lookup(db,1)['state'],'awaiting_manual')
            self.assertEqual(db.execute('SELECT count(*) FROM attempt').fetchone()[0],0)
        with business.opened(self.root/'business.sqlite3') as db:self.assertEqual(business.verify(db)['events'],3)
    def test_money_and_revision_validation(self):
        self.add('project','demo','p',name='demo',state='active',goal='test')
        self.add('money','m1','m',project='demo',category='receipt',yen=100,date='2026-12-05')
        with self.assertRaises(HTTPError):self.add('money','invalid','x',project='demo',category='receipt',yen=-10,date='2026-12-05')
        with self.assertRaises(HTTPError):self.add('project','demo','stale',name='changed',state='active',goal='test')
        with business.opened(self.root/'business.sqlite3') as db:self.assertEqual(business.report(db,'2026-12')['money']['demo']['receipt'],100)
if __name__=='__main__':unittest.main()
