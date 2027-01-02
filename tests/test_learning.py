import datetime as dt
import unittest
import learning as l
import durable_memory as d
import signal_memory as m
from test_signal_memory import NOW
from test_anticipate import item
from test_signal_score import ready

class LearningTests(unittest.TestCase):
    def test_freeze_and_no_backfill(self):
        b=m.init("live");r=ready([item()])
        j,x=l.update(l.init(),r,b,NOW)
        self.assertEqual(x["today_novel"],1)
        self.assertEqual(x["missing_prior_days"],14)
        s,_=d.transaction(b,r,NOW)
        later=NOW+dt.timedelta(minutes=2)
        r2=ready([item(title="Security monitoring alerts",now=later)],later)
        j2,x2=l.update(j,r2,s,later)
        self.assertEqual(j,j2)
    def test_partial_can_recover(self):
        r=ready([item()]);r["status"]="PARTIAL";next(s for s in r["sources"] if s["source"]=="OpenAI")["state"]="HOLD"
        j,x=l.update(l.init(),r,m.init("live"),NOW)
        self.assertFalse(x["today_frozen"]);self.assertEqual(x["today_novel"],0)
        s,_=d.transaction(m.init("live"),r,NOW)
        later=NOW+dt.timedelta(minutes=1)
        j,x=l.update(j,ready([item(now=later)],later),s,later)
        self.assertTrue(x["today_frozen"]);self.assertEqual(x["today_novel"],1)
    def test_complete_window_and_repeat(self):
        j=l.init();b=m.init("live")
        for i in range(14, -1,-1):
            n=NOW-dt.timedelta(days=i)
            cs=[item("GitHub" if i==3 else "Cloudflare",str(i),now=n)] if i in {3,4,5} else []
            r=ready(cs,n);j,x=l.update(j,r,b,n);b,_=d.transaction(b,r,n)
        self.assertEqual(x["complete_prior_days"],14)
        self.assertEqual(next(t for t in x["themes"] if t["theme"]=="agent_runtime")["status"],"SAMPLED_INCREASE")
        self.assertEqual(x["today_novel"],0)
    def test_repeat_next_day_not_new(self):
        r=ready([item()]);j,_=l.update(l.init(),r,m.init("live"),NOW)
        s,_=d.transaction(m.init("live"),r,NOW)
        later=NOW+dt.timedelta(days=1)
        _,x=l.update(j,ready([item(now=later)],later),s,later)
        self.assertEqual(x["today_novel"],0)
    def test_configuration_mismatch(self):
        j=l.init();j["configuration"]="invalid"
        with self.assertRaises(ValueError):l.update(j,ready([]),m.init("live"),NOW)
    def test_missing_day_gates(self):
        j=l.init();b=m.init("live");r=ready([item()])
        j,x=l.update(j,r,b,NOW)
        self.assertEqual(x["complete_prior_days"],0)
        self.assertEqual(x["sources"]["Cloudflare"]["observed_days"],0)
    def test_untrusted_report_rejected(self):
        r=ready([]);r["AI_calls"]=1
        with self.assertRaises(ValueError):l.update(l.init(),r,m.init("live"),NOW)
    def test_duplicate_frozen_id_rejected(self):
        r=ready([item()]);j,_=l.update(l.init(),r,m.init("live"),NOW)
        old=NOW-dt.timedelta(days=1)
        key=old.astimezone(l.trend.JST).date().isoformat()
        j["days"][key]=dict(next(iter(j["days"].values())),as_of=old.isoformat())
        with self.assertRaises(ValueError):l.validate(j,NOW.astimezone(l.trend.JST).date())
