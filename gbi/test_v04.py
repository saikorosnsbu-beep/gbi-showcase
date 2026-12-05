import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from datetime import datetime,timedelta
import office,scheduler

class TestScheduler(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.root=Path(d.name)
        env=patch.dict(os.environ,{'GBI_INCLUDED_QUOTA_CONFIRMED':'1'},clear=True); env.start(); self.addCleanup(env.stop)
        self.calls=[]
    def fake(self,name,prompt): self.calls.append(name); return 'synthetic advice'
    def test_fallback_review_and_limit(self):
        with office.opened(self.root) as d:
            i=office.add(d,'synthetic','sample',9,'gemini',2)
            office.add(d,'synthetic','next',5,'qwen',1)
            def check(route):
                if route=='gemini': raise ValueError('Google eligibility/quota check failed; no fallback.')
            r=scheduler.tick(d,self.fake,check,True,after='00:00')
            self.assertEqual(r['actual'],'qwen'); self.assertEqual(r['status'],'review_required')
            self.assertEqual(self.calls,['qwen','claude','codex','claude','codex'])
            self.assertEqual(scheduler.report(d)['pending_review_ids'],[i])
            self.assertEqual(scheduler.tick(d,self.fake,check,True,after='00:00')['status'],'daily_limit')
            self.assertEqual(len(scheduler.decide(d,i,'accept_advice')),64)
            self.assertEqual(office.lookup(d,i)['state'],'closed')
            with self.assertRaises(ValueError): scheduler.decide(d,i,'reject_advice')
    def test_guard_and_dry(self):
        with office.opened(self.root) as d:
            office.add(d,'test','sample',5,'qwen',1)
            self.assertEqual(scheduler.tick(d,after='00:00')['status'],'ready')
            self.assertEqual(scheduler.planned(d,datetime(2026,12,5,5,0,tzinfo=scheduler.JST))['status'],'before_schedule')
            with patch.dict(os.environ,{'GBI_INCLUDED_QUOTA_CONFIRMED':'0'}):
                self.assertEqual(scheduler.tick(d,self.fake,lambda r:None,True,after='00:00')['status'],'quota_confirmation_required')
            with patch.dict(os.environ,{'OPENAI_API_KEY':'test'}):
                self.assertEqual(scheduler.tick(d,self.fake,lambda r:None,True,after='00:00')['status'],'paid_api_guard')
            def denied(r): raise ValueError('Missing CLI: claude')
            self.assertEqual(scheduler.tick(d,self.fake,denied,True,after='00:00')['status'],'preflight_blocked')
            self.assertEqual(self.calls,[])
            self.assertIsNone(scheduler.report(d)['dispatch'])
    def test_failure_is_reserved_and_no_retry(self):
        with office.opened(self.root) as d:
            i=office.add(d,'test','sample',5,'qwen',1)
            def missing(r):
                if r=='qwen': raise ValueError('Missing Qwen model: bash gbi/install-qwen.sh')
            def fail(n,p): self.calls.append(n); raise RuntimeError('synthetic failure')
            r=scheduler.tick(d,fail,missing,True,after='00:00')
            self.assertEqual(r['actual'],'two'); self.assertEqual(r['status'],'failed_no_retry')
            self.assertEqual(self.calls,['claude']); self.assertEqual(office.lookup(d,i)['state'],'failed')
            self.assertEqual(scheduler.tick(d,self.fake,missing,True,after='00:00')['status'],'daily_limit')
    def test_pending_and_legacy_attempt(self):
        with office.opened(self.root) as d:
            i=office.add(d,'test','sample',5,'two',1)
            office.add(d,'test','next',4,'two',1)
            office.run(d,office.lookup(d,i),self.fake)
            self.assertEqual(scheduler.planned(d,after='00:00')['status'],'review_or_recovery_pending')
            scheduler.decide(d,i,'reject_advice')
            self.assertEqual(scheduler.planned(d,after='00:00')['status'],'existing_attempt_today')
if __name__=='__main__': unittest.main(verbosity=2)
