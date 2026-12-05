import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import business as b
import business_backup as backup
import business_workflow as w

class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.path=self.root/"business.sqlite3"
        self.ctx=b.opened(self.path);self.db=self.ctx.__enter__()
        self.addCleanup(self.ctx.__exit__,None,None,None)
        self.add("p1","project","test",0,{"name":"架空事業","state":"active","goal":"テスト"})
    def add(self,e,k,i,v,p):
        return b.append(self.db,e,k,i,v,p,"synthetic:test")
    def proposal(self):
        return self.add("prop","proposal","prop",0,{"project":"test","title":"案","body":"内部調査","route":"qwen"})
    def test_project_revision(self):
        p={"name":"架空事業改","state":"paused","goal":"試験"}
        self.assertEqual(self.add("p2","project","test",1,p)["revision"],2)
        self.assertEqual(self.add("p2","project","test",1,p)["status"],"unchanged")
        with self.assertRaises(ValueError):self.add("p3","project","test",1,p)
        self.assertEqual(b.verify(self.db)["events"],2)
    def test_conflicting_id(self):
        with self.assertRaises(ValueError):self.add("p1","project","test",0,{"name":"違う","state":"active","goal":"違う"})
        self.assertEqual(b.verify(self.db)["events"],1)
    def test_unknown_project(self):
        with self.assertRaises(ValueError):self.add("m","money","m",0,{"project":"unknown","category":"sale","yen":100,"date":"2026-12-05"})
    def test_money_report(self):
        for i,(k,a) in enumerate([("sale",1000),("receipt",400),("expense",200),("payment",100),("sale_refund",50),("cash_refund",25)]):
            self.add("m"+str(i),"money","m"+str(i),0,{"project":"test","category":k,"yen":a,"date":"2026-12-05"})
        self.add("past","money","past",0,{"project":"test","category":"sale","yen":9999,"date":"2026-11-30"})
        r=b.report(self.db,"2026-12","2026-12-05")["money"]["test"]
        self.assertEqual(r["recorded_margin"],750);self.assertEqual(r["recorded_net_cash"],275);self.assertEqual(r["entries"],6)
    def test_money_bad_values(self):
        for amount in (0,-1,True,1.5,1000000001):
            with self.assertRaises(ValueError):self.add("m","money","m",0,{"project":"test","category":"sale","yen":amount,"date":"2026-12-05"})
        self.assertEqual(b.verify(self.db)["events"],1)
    def test_money_immutable(self):
        data={"project":"test","category":"sale","yen":123,"date":"2026-12-05"}
        self.add("m","money","m",0,data)
        with self.assertRaises(ValueError):self.add("m2","money","m",1,data)
    def test_memory_source(self):
        self.add("mem","memory","mem",0,{"project":"test","text":"仮説","classification":"assumption"})
        self.assertEqual(b.latest(self.db,"memory","mem")["source"],"synthetic:test")
    def test_work_and_routing(self):
        for i,role,due,state in [("late","discovery","2026-12-01","queued"),("today","audit","2026-12-05","queued"),("human","owner","2026-12-01","queued"),("done","design","2026-12-01","done")]:
            self.add(i,"work",i,0,{"project":"test","title":i,"state":state,"due":due,"role":role})
        r=w.suggest(self.db,"2026-12-05")
        self.assertEqual([v["work_id"] for v in r],["late","today"]);self.assertEqual(r[0]["route"],"qwen")
        self.assertEqual(len(b.report(self.db,"2026-12","2026-12-05")["overdue"]),2)
    def test_approval_exact_result(self):
        p=self.proposal()
        with self.assertRaises(ValueError):w.handoff(self.db,"prop")
        with self.assertRaises(ValueError):self.add("bad","decision","prop",0,{"proposal":"prop","digest":"0"*64,"decision":"accept_advice"})
        self.add("good","decision","prop",0,{"proposal":"prop","digest":p["hash"],"decision":"accept_advice"})
        r=w.handoff(self.db,"prop")
        self.assertEqual(r["ai_calls"],0);self.assertFalse(r["external_actions_authorized"])
        self.assertEqual(b.report(self.db)["pending_advice"],[])
        with self.assertRaises(ValueError):self.add("again","decision","prop",1,{"proposal":"prop","digest":p["hash"],"decision":"reject_advice"})
    def test_rejected_never_handoff(self):
        p=self.proposal()
        self.add("no","decision","prop",0,{"proposal":"prop","digest":p["hash"],"decision":"reject_advice"})
        with self.assertRaises(ValueError):w.handoff(self.db,"prop")
    def test_html_escaping(self):
        self.add("p2","project","test",1,{"name":"<script>alert(1)</script>","state":"active","goal":"x"})
        out=b.render_panel(self.db)
        self.assertIn("&lt;script&gt;",out);self.assertNotIn("<script>",out)
    def test_integrity_detects_mutation(self):
        self.db.execute("UPDATE biz_event SET payload='{}'");self.db.commit()
        with self.assertRaises(ValueError):b.verify(self.db)
    def test_backup_restore_and_no_overwrite(self):
        d=self.root/"snapshot"
        meta=backup.create(self.db,d)
        self.assertEqual(meta["events"],1);self.assertEqual(backup.validate(d)["head"],meta["head"])
        target=self.root/"restore.sqlite3"
        self.assertEqual(backup.restore(d,target)["status"],"restored_to_new_path")
        self.assertEqual(backup.inspect(target)["head"],meta["head"])
        with self.assertRaises(FileExistsError):backup.restore(d,target)
        self.assertEqual(backup.inspect(self.path)["events"],1)
    def test_backup_corruption(self):
        d=self.root/"snapshot";backup.create(self.db,d)
        with (d/"business.sqlite3").open("ab") as f:f.write(b"unexpected")
        with self.assertRaises(ValueError):backup.restore(d,self.root/"restore.sqlite3")
        self.assertFalse((self.root/"restore.sqlite3").exists())
    def test_parallel_writers(self):
        def writer(i):
            with b.opened(self.path) as db:
                return b.append(db,"w"+str(i),"lead","lead"+str(i),0,{"project":"test","label":str(i),"state":"draft"},"synthetic:test")
        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(len(list(pool.map(writer,range(100)))),100)
        self.assertEqual(b.verify(self.db)["events"],101)
    def test_stress_1000(self):
        for i in range(1000):
            self.add("load"+str(i),"money","load"+str(i),0,{"project":"test","category":"sale","yen":1,"date":"2026-12-05"})
        self.assertEqual(b.report(self.db,"2026-12")["money"]["test"]["sale"],1000)
        self.assertEqual(b.verify(self.db)["events"],1001)
if __name__=="__main__":unittest.main(verbosity=2)
