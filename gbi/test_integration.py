import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import business, business_bridge, office, dashboard, scheduler

class Integration(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.root=Path(t.name)
    def create(self,biz,decision=None):
        business.append(biz,"p1","project","demo-project",0,{"name":"<script>synthetic","state":"active","goal":"test"},"test")
        p=business.append(biz,"prop1","proposal","advice",0,{"project":"demo-project","title":"Synthetic","body":"Internal advice only","route":"qwen"},"test")
        if decision:
            business.append(biz,"d1","decision","advice",0,{"proposal":"advice","digest":p["hash"],"decision":decision},"test operator")
    def test_unapproved_and_rejected(self):
        for decision in (None,"reject_advice"):
            root=self.root/str(decision)
            with office.opened(root) as db, business.opened(root/"business.sqlite3") as biz:
                self.create(biz,decision)
                with self.assertRaises(ValueError): business_bridge.enqueue(db,biz,"advice")
                self.assertIsNone(office.next_task(db))
    def test_accepted_idempotent_scheduler(self):
        with office.opened(self.root) as db, business.opened(self.root/"business.sqlite3") as biz:
            self.create(biz,"accept_advice")
            r=business_bridge.enqueue(db,biz,"advice")
            self.assertEqual(r["status"],"queued"); self.assertEqual(r["ai_calls"],0)
            self.assertEqual(business_bridge.enqueue(db,biz,"advice")["status"],"unchanged")
            self.assertEqual(db.execute("SELECT count(*) FROM task").fetchone()[0],1)
            self.assertEqual(scheduler.tick(db,after="00:00")["status"],"ready")
            self.assertEqual(office.next_task(db)["rounds"],1)
            calls=[]
            def runner(name,prompt): calls.append(name); return "Synthetic advice"
            with patch.dict("os.environ",{"GBI_INCLUDED_QUOTA_CONFIRMED":"1"},clear=True):
                self.assertEqual(scheduler.tick(db,runner,lambda r:None,True,after="00:00")["status"],"review_required")
            self.assertEqual(calls,["qwen","claude","codex"])
            self.assertEqual(scheduler.tick(db,after="00:00")["status"],"daily_limit")
            self.assertEqual(business_bridge.enqueue(db,biz,"advice")["status"],"unchanged")
    def test_rollback(self):
        with office.opened(self.root) as db, business.opened(self.root/"business.sqlite3") as biz:
            self.create(biz,"accept_advice")
            db.execute("CREATE TRIGGER fail BEFORE INSERT ON event BEGIN SELECT RAISE(ABORT,'synthetic'); END")
            with self.assertRaises(business.sqlite3.Error): business_bridge.enqueue(db,biz,"advice")
            self.assertIsNone(office.next_task(db))
            db.execute("DROP TRIGGER fail")
            self.assertEqual(business_bridge.enqueue(db,biz,"advice")["status"],"queued")
    def test_dashboard_escape(self):
        with office.opened(self.root) as db, business.opened(self.root/"business.sqlite3") as biz:
            self.create(biz)
            html=dashboard.page(db,"test",business_panel=business.render_panel(biz))
            self.assertIn("事業管理",html)
            self.assertIn("&lt;script&gt;synthetic",html)
            self.assertNotIn("<script>",html)
if __name__=="__main__": unittest.main(verbosity=2)
