import copy
import datetime as dt
import unittest
import connect as c
import signal_memory as m
import durable_memory as d
from test_signal_memory import NOW,candidate,report

def healthy(cs,now=NOW):
    return dict(report(cs,now),status="OK",AI_calls=0,published=0,
                sources=[{"source":s,"state":"OK","items":1} for s in d.sources()])

def item(source="Cloudflare",slug="one",title="Agents SDK runtime"):
    return candidate(source,slug,title)

def find(r,key="agent_runtime"):
    return next(t for t in r["themes"] if t["id"]==key)

class ConnectTests(unittest.TestCase):
    def test_specific_match_not_generic_ai(self):
        self.assertFalse(c.matches("AI agents new model", "agent_runtime"))
        self.assertTrue(c.matches("Agents SDK runtime","agent_runtime"))
    def test_two_checked_publishers(self):
        r=c.thematic_report(healthy([item(),item("GitHub","two","Agent runtime sandbox")]),m.init("live"),NOW)
        t=find(r)
        self.assertEqual(t["level"],"MULTI_PUBLISHER_PAGE_MATCH")
        self.assertFalse(t["corroborated"])
        self.assertEqual(r["summary"]["cross_publisher_page_matches"],1)
    def test_multiple_from_same_publisher_not_cross(self):
        r=c.thematic_report(healthy([item(),item(slug="two",title="Agent runtime sandbox")]),m.init("live"),NOW)
        self.assertEqual(find(r)["level"],"SINGLE_PUBLISHER")
    def test_no_page_hold_is_feed_lead(self):
        a=item();b=item("GitHub","two","Agent runtime sandbox");b["page_evidence"]={"status":"HOLD"}
        r=c.thematic_report(healthy([a,b]),m.init("live"),NOW)
        self.assertEqual(find(r)["level"],"MULTI_PUBLISHER_FEED_LEAD")
    def test_stale_page_is_feed_lead(self):
        a=item();b=item("GitHub","two","Agent runtime sandbox")
        b["page_evidence"]["checked_at"]=(NOW-dt.timedelta(days=1)).isoformat()
        self.assertEqual(find(c.thematic_report(healthy([a,b]),m.init("live"),NOW))["level"],"MULTI_PUBLISHER_FEED_LEAD")
    def test_different_themes_no_cross(self):
        a=item();b=item("GitHub","two","Copilot automation cron trigger")
        r=c.thematic_report(healthy([a,b]),m.init("live"),NOW)
        self.assertEqual(r["summary"]["cross_publisher_page_matches"],0)
        self.assertEqual(r["summary"]["single_publisher"],2)
    def test_repeated_url_not_new_history(self):
        r=healthy([item()]);s,_=d.transaction(m.init("live"),r,NOW)
        t=find(c.thematic_report(r,s,NOW))
        self.assertEqual(t["recent_first_seen"]["count"],1)
        self.assertFalse(t["current"][0]["new_to_memory"])
    def test_historical_publisher_not_current_cross(self):
        old=NOW-dt.timedelta(days=8)
        a=item("GitHub","two","Agent runtime sandbox")
        a["published"]=old.isoformat();a["page_evidence"]["checked_at"]=old.isoformat()
        s,_=d.transaction(m.init("live"),healthy([a],old),old)
        t=find(c.thematic_report(healthy([item()]),s,NOW))
        self.assertEqual(t["level"],"SINGLE_PUBLISHER")
        self.assertEqual(t["prior_first_seen"]["count"],1)
        self.assertEqual(t["recent_first_seen"]["count"],1)
    def test_unmatched_count(self):
        r=c.thematic_report(healthy([item(title="AI improves development")]),m.init("live"),NOW)
        self.assertEqual(r["summary"]["unmatched_candidates"],1)
    def test_degraded_scan_rejected(self):
        r=healthy([item()]);r["status"]="DEGRADED"
        with self.assertRaises(ValueError):c.thematic_report(r,m.init("live"),NOW)
    def test_demo_never_live_level_or_link(self):
        r=c.thematic_report(report([item()],mode="demo"),m.init("demo"),NOW)
        t=find(r)
        self.assertEqual(t["level"],"DEMO_ONLY");self.assertIsNone(t["current"][0]["url"])
    def test_render_escapes_title(self):
        a=item(title="Agents SDK runtime <script>")
        r=c.thematic_report(healthy([a]),m.init("live"),NOW)
        self.assertNotIn("<script>",c.render(r))
