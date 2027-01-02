import datetime as dt
import unittest
import anticipate as a
import signal_memory as m
import durable_memory as d
import trend_history as t
from test_signal_memory import NOW,candidate,report
from test_signal_score import ready

def item(source="Cloudflare",slug="one",title="Agent runtime sandbox",now=NOW):
    c=candidate(source,slug,title)
    c["published"]=now.isoformat()
    c["page_evidence"]["checked_at"]=now.isoformat()
    c["page_evidence"]["excerpt"]="The update includes changes for the specified environment."
    return c

def automation_pair():
    return [item(),item("GitHub","two","Copilot automation cron trigger")]

def scenario(result,key="resilient_automation"):
    return next(x for x in result["items"] if x["id"]==key)

def history(increase=True):
    state=m.init("live");journal=t.init()
    for i in range(14,0,-1):
        now=NOW-dt.timedelta(days=i);cs=[]
        if increase and i in {3,4,5}:
            cs=[item("GitHub" if i==3 else "Cloudflare","old"+str(i),now=now)]
        r=ready(cs,now)
        state,_=d.transaction(state,r,now)
        journal,_=t.update(journal,r,state,now)
    return state,journal

class AnticipateTests(unittest.TestCase):
    def test_distinct_publishers_watch_without_history(self):
        r=a.build(ready(automation_pair()),m.init("live"),t.init(),NOW)
        x=scenario(r)
        self.assertEqual(x["status"],"WATCH")
        self.assertEqual(len({e["source"] for e in x["evidence"]}),2)
        self.assertFalse(x["gates"]["fourteen_prior_qualifying_days"])
        self.assertIsNone(x["scenario"])
        self.assertFalse(x["publication_allowed"])
    def test_same_publisher_not_pair(self):
        cs=[item(),item("Cloudflare","two","Copilot automation cron trigger")]
        x=scenario(a.build(ready(cs),m.init("live"),t.init(),NOW))
        self.assertEqual(x["status"],"INSUFFICIENT_CURRENT_EVIDENCE")
        self.assertFalse(x["gates"]["distinct_page_matched_publishers"])
    def test_single_multi_theme_id_not_pair(self):
        cs=[item(title="Agent runtime sandbox and workflow cron trigger")]
        x=scenario(a.build(ready(cs),m.init("live"),t.init(),NOW))
        self.assertFalse(x["gates"]["distinct_page_matched_publishers"])
    def test_unmatched_page_not_anchor(self):
        cs=automation_pair();cs[1]["page_evidence"]={"status":"HOLD"}
        x=scenario(a.build(ready(cs),m.init("live"),t.init(),NOW))
        self.assertEqual(x["status"],"INSUFFICIENT_CURRENT_EVIDENCE")
        self.assertEqual(len(x["evidence"]),1)
    def test_no_unobserved_scenario_emitted(self):
        cs=[item(title="New version 2.1.0")]
        r=a.build(ready(cs),m.init("live"),t.init(),NOW)
        self.assertEqual(r["items"],[])
    def test_full_history_no_increase_still_watch(self):
        s,j=history(False)
        x=scenario(a.build(ready(automation_pair()),s,j,NOW))
        self.assertEqual(x["status"],"WATCH")
        self.assertTrue(x["gates"]["fourteen_prior_qualifying_days"])
        self.assertFalse(x["gates"]["sampled_increase_in_related_theme"])
    def test_conditional_only_when_all_gates(self):
        s,j=history()
        x=scenario(a.build(ready(automation_pair()),s,j,NOW))
        self.assertEqual(x["status"],"CONDITIONAL_REVIEW")
        self.assertTrue(all(x["gates"].values()))
        self.assertEqual(x["scenario"]["status"],"UNTESTED_CONDITIONAL")
        self.assertTrue(x["scenario"]["alternative_path"])
        self.assertFalse(x["corroborated"])
    def test_partial_source_blocks_scenario(self):
        s,j=history()
        r=ready(automation_pair());r["status"]="PARTIAL"
        next(x for x in r["sources"] if x["source"]=="OpenAI")["state"]="HOLD"
        x=scenario(a.build(r,s,j,NOW))
        self.assertEqual(x["status"],"WATCH")
        self.assertFalse(x["gates"]["current_full_sample"])
    def test_global_cap_blocks_scenario(self):
        s,j=history();r=ready(automation_pair());r["coverage"]["dropped_by_cap"]=1
        x=scenario(a.build(r,s,j,NOW))
        self.assertEqual(x["status"],"WATCH")
        self.assertFalse(x["gates"]["current_full_sample"])
    def test_missing_day_blocks_trend(self):
        s,j=history();j["days"].pop(sorted(j["days"])[0])
        x=scenario(a.build(ready(automation_pair()),s,j,NOW))
        self.assertEqual(x["status"],"WATCH")
        self.assertIsNone(x["scenario"])
    def test_demo_rejected(self):
        with self.assertRaises(ValueError):a.build(report([item()],mode="demo"),m.init("demo"),t.init(),NOW)
    def test_html_escape(self):
        cs=[item(title="Agent runtime <script>"),automation_pair()[1]]
        r=a.build(ready(cs),m.init("live"),t.init(),NOW)
        self.assertNotIn("<script>",a.render(r))
