import sqlite3
from pathlib import Path
import unittest

from linux_web import assess


class Measures(unittest.TestCase):
    def test_queries(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript(Path(__file__).with_name("measure.sql").read_text())
        db.executescript("""
            INSERT INTO snapshot VALUES (8);
            INSERT INTO reviews VALUES ('a',2,3,10),('b',3,NULL,7),('c',5,NULL,10);
            INSERT INTO adoption VALUES ('a','migration',10,2,0,0,0);
            INSERT INTO requests VALUES
            ('a','tool','v1','portal',0,3,5,9,'verified'),
            ('b','tool','v1','other',0,3,NULL,NULL,'failed'),
            ('c','tool','v1',NULL,0,NULL,NULL,NULL,'pending'),
            ('d','tool','v1',NULL,0,NULL,NULL,NULL,'rejected');
            INSERT INTO coverage VALUES ('x',1,1,1),('y',1,1,0),('z',1,1,NULL);
            INSERT INTO periods VALUES ('x',2,7,1),('y',4,12,0);
        """)
        db.executemany("INSERT INTO timings VALUES ('lab',1,?,?,?)", [(i,i,i+5) for i in range(1,101)])
        def one(query):
            return db.execute(query).fetchone()
        self.assertEqual(one("SELECT seconds FROM review_wait WHERE state='open'"),(3,))
        self.assertEqual(one("SELECT mean_seconds FROM adoption_effort"),(10,))
        self.assertEqual(one("SELECT * FROM provisioning"), ("tool",1,2,2))
        self.assertEqual(one("SELECT * FROM path_results"), ("v1",0.5,1,1,9,0.5,2))
        self.assertEqual(one("SELECT * FROM monitoring"), (3,1,0.5))
        self.assertEqual(one("SELECT avg(seconds) FROM drift_repair"), (5,))
        self.assertEqual(one("SELECT p50,p95,p99 FROM latency WHERE metric='completion'"), (55,100,104))

    def test_incidents(self):
        for engine in ("argo","tekton"):
            for incident, middle in (
                ("A", ["scheduled-detected","still-divergent","approved"]),
                ("B", ["event-detected","rejected","new-proposal","approved"]),
                ("C", ["window-blocked","window-open","policy-allowed"]),
            ):
                steps = ["vm-ready","agent-healthy","nginx-ready","http-confirmed"] + middle
                steps += ["claimed","repaired","http-confirmed"]
                records = [dict(engine=engine, path="linux-web/v1", target="opaque-a", uid=str(i),
                                step=step, confirmed=True, bodyMatched=True,
                                proposal="old" if step=="rejected" else "new",
                                effect={"vm-ready":"provision","repaired":"repair"}.get(step,"none"))
                           for i,step in enumerate(steps)]
                def result():
                    return assess("linux-web/v1", records, engine, incident)
                self.assertEqual(result(), "ConsistentSample")
                records[-1]["bodyMatched"] = False
                self.assertEqual(result(), "Incomplete")
                records[-2]["effect"] = "provision"
                self.assertEqual(result(), "UnexpectedEffect")
                records[-1]["target"] = "different"
                self.assertEqual(result(), "Unknown")
