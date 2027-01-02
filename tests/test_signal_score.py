import datetime as dt
import unittest
import signal_score as s
import trend_history as t
import signal_memory as m
import durable_memory as d
from test_signal_memory import NOW,candidate,report
from test_connect import healthy

def ready(cs,now=NOW):
    return dict(healthy(cs,now),coverage={"dropped_by_cap":0})

class PriorityTests(unittest.TestCase):
    def test_heuristic_bounded_and_explainable(self):
        r,ranked,_=s.rank(ready([candidate(title="AI agent runtime performance")]),m.init("live"),NOW)
        it=r["items"][0]
        self.assertEqual(it["score"],sum(it["components"].values()))
        self.assertEqual(it["score"],90)
        self.assertFalse(it["corroborated"])
    def test_breadth_distinct_publishers_only(self):
        a=candidate(title="AI agent runtime performance");b=candidate("GitHub","two",title="Agent runtime sandbox")
        r,_,_=s.rank(ready([a,b]),m.init("live"),NOW)
        self.assertEqual(r["items"][0]["components"]["publisher_breadth"],10)
        b=candidate(slug="two",title="Agent runtime sandbox")
        r,_,_=s.rank(ready([a,b]),m.init("live"),NOW)
        self.assertEqual(r["items"][0]["components"]["publisher_breadth"],0)
    def test_hold_even_with_relevance(self):
        a=candidate();b=candidate("GitHub","two");b["page_evidence"]={"status":"HOLD"}
        r,ranked,_=s.rank(ready([b,a]),m.init("live"),NOW)
        self.assertEqual(r["items"][0]["id"],a["id"])
        self.assertEqual(r["items"][1]["readiness"],"HOLD_PAGE")
    def test_replay_no_novelty(self):
        r=ready([candidate()]);state,_=d.transaction(m.init("live"),r,NOW)
        ranking,_,_=s.rank(r,state,NOW)
        self.assertEqual(ranking["items"][0]["components"]["change"],0)
    def test_specific_checked_excerpt_only(self):
        a=candidate(title="v2.1.354");a["page_evidence"]["excerpt"]="Agent runtime sandbox improvements for tools"
        r,_,_=s.rank(ready([a]),m.init("live"),NOW)
        self.assertEqual(r["items"][0]["checked_excerpt_themes"],["agent_runtime"])
        self.assertEqual(r["items"][0]["components"]["specificity"],20)
        a["page_evidence"]={"status":"HOLD","excerpt":"Agent runtime sandbox improvements for tools"}
        r,_,_=s.rank(ready([a]),m.init("live"),NOW)
        self.assertEqual(r["items"][0]["components"]["specificity"],0)
    def test_new_model_security_theme(self):
        self.assertIn("model_security",s.themes("GPT cyber-critical models"))
    def test_no_false_claim_from_demo(self):
        r,_,_=s.rank(report([candidate()],mode="demo"),m.init("demo"),NOW)
        self.assertEqual(r["summary"]["eligible"],0)
        self.assertIsNone(r["items"][0]["url"])

class TrendTests(unittest.TestCase):
    def test_initial_day_not_enough(self):
        r=ready([candidate()]);_,_,state=s.rank(r,m.init("live"),NOW)
        journal,trend=t.update(t.init(),r,state,NOW)
        self.assertEqual(trend["complete_days"],0)
        self.assertTrue(trend["today_complete"])
        self.assertEqual(trend["status"],"INSUFFICIENT_COVERAGE")
        replay,_=t.update(journal,r,state,NOW)
        self.assertEqual(replay,journal)
    def test_partial_and_capped_not_complete(self):
        for partial in [True,False]:
            r=ready([candidate()])
            if partial:
                r["status"]="PARTIAL"
                next(x for x in r["sources"] if x["source"]=="OpenAI")["state"]="HOLD"
            else:r["coverage"]["dropped_by_cap"]=1
            _,_,state=s.rank(r,m.init("live"),NOW)
            _,result=t.update(t.init(),r,state,NOW)
            self.assertFalse(result["today_complete"])
    def test_migration_not_silent(self):
        r=ready([candidate()]);_,_,state=s.rank(r,m.init("live"),NOW)
        j=t.init();j["configuration"]="wrong"
        with self.assertRaises(ValueError):t.update(j,r,state,NOW)
    def test_full_days_with_increase_not_market_prediction(self):
        journal=t.init();state=m.init("live")
        # Complete 14 previous JST days plus today, three unique signals from two
        # publishers in the more recent week. No new first-seen counts from replay.
        for i in range(14,-1,-1):
            now=NOW-dt.timedelta(days=i)
            cs=[]
            if i in (3,4,5):
                a=candidate("GitHub" if i==3 else "Cloudflare",str(i),title="AI agent runtime performance")
                a["published"]=now.isoformat();a["page_evidence"]["checked_at"]=now.isoformat()
                cs=[a]
            r=ready(cs,now)
            _,_,state=s.rank(r,state,now)
            journal,result=t.update(journal,r,state,now)
        self.assertEqual(result["complete_days"],14)
        self.assertEqual(result["status"],"COMPARABLE_SAMPLED_WINDOWS")
        x=next(x for x in result["themes"] if x["theme"]=="agent_runtime")
        self.assertEqual(x["status"],"OBSERVATION_INCREASE")
        self.assertFalse(x["corroborated"])
