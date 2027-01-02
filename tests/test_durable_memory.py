import copy
import tempfile
import unittest
from pathlib import Path
import durable_memory as d
import signal_memory as m
from test_signal_memory import NOW,candidate,report

def healthy():
    return dict(report([candidate()]),status="OK",AI_calls=0,published=0,
                sources=[{"source":s,"state":"OK","items":1} for s in d.sources()])

class DurableTests(unittest.TestCase):
    def test_disk_restart(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"memory.json"
            s,r=d.transaction(m.init("live"),healthy(),NOW)
            p.write_text(json.dumps(s))
            s2,r2=d.transaction(d.read(p),healthy(),NOW)
            self.assertEqual(r["summary"]["new"],1)
            self.assertEqual(r2["summary"]["unchanged"],1)
            self.assertEqual(s,s2)
    def test_missing_state_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):d.read(Path(tmp)/"missing.json")
    def test_degraded_scan_cannot_replace(self):
        r=healthy();r["status"]="DEGRADED"
        with self.assertRaises(ValueError):d.transaction(m.init("live"),r,NOW)
    def test_missing_source_cannot_replace(self):
        r=healthy();r["sources"].pop()
        with self.assertRaises(ValueError):d.transaction(m.init("live"),r,NOW)
    def test_secret_field_rejected(self):
        s,_=d.transaction(m.init("live"),healthy(),NOW)
        next(iter(s["entries"].values()))["secret"]="fixture"
        with self.assertRaises(ValueError):d.validate(s,NOW)
    def test_demo_state_rejected(self):
        with self.assertRaises(ValueError):d.transaction(m.init("demo"),healthy(),NOW)
    def test_mutated_url_rejected(self):
        s,_=d.transaction(m.init("live"),healthy(),NOW)
        next(iter(s["entries"].values()))["url"]="https://example.org/"
        with self.assertRaises(ValueError):d.validate(s,NOW)
    def test_no_ai_or_publish(self):
        r=healthy();r["AI_calls"]=1
        with self.assertRaises(ValueError):d.transaction(m.init("live"),r,NOW)
        r=healthy();r["published"]=1
        with self.assertRaises(ValueError):d.transaction(m.init("live"),r,NOW)
