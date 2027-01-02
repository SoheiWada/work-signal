import copy
import unittest
import synthesis as syn
import observatory as obs
import source_registry as reg
import source_check as sc
import durable_memory as d
import signal_memory as m
import editor
import engine
from test_signal_memory import NOW,candidate,report
from test_source_check import Fake
from test_observatory import rss,atom,S

def core():
    return dict(report([candidate()]),status="OK",AI_calls=0,published=0,
                sources=[{"source":n,"state":"OK","items":1} for n,s in reg.sources().items() if s["tier"]=="CORE"])
def trial():
    def fetch(s):
        if s["name"]=="OpenAI":return rss("https://openai.com/index/release")
        raise OSError("fixture offline")
    return obs.scan(NOW,fetch)
def merged():
    return syn.combine(core(),trial(),NOW)

class SynthesisTests(unittest.TestCase):
    def test_eight_source_registry(self):
        self.assertEqual(len(reg.sources()),8)
    def test_partial_observation_persists(self):
        r=merged();self.assertEqual(r["status"],"PARTIAL");self.assertEqual(len(r["sources"]),8)
        self.assertEqual(r["coverage"]["extension_candidates"],1)
        state,summary=d.transaction(m.init("live"),r,NOW)
        self.assertEqual(summary["summary"]["new"],2);self.assertEqual(len(state["entries"]),2)
    def test_core_failure_stops_persistence(self):
        r=core();r["sources"][0]["state"]="ERROR"
        with self.assertRaises(ValueError):syn.combine(r,trial(),NOW)
    def test_failed_optional_cannot_inject(self):
        t=trial();t["checks"][0]["state"]="HOLD"
        with self.assertRaises(ValueError):syn.combine(core(),t,NOW)
    def test_failed_optional_retains_previous_record(self):
        r=merged();state,_=d.transaction(m.init("live"),r,NOW)
        broken=obs.scan(NOW,lambda s:(_ for _ in ()).throw(OSError()))
        next_r=syn.combine(core(),broken,NOW)
        s,_=d.transaction(state,next_r,NOW)
        self.assertEqual(len(s["entries"]),2)
    def test_cross_repo_url_is_blocked(self):
        self.assertFalse(sc.allowed("https://github.com/unrelated/claude-code/releases/tag/v1.2.3",reg.sources()["Anthropic"]))
    def test_extension_page_check(self):
        r=merged();page=b"<main><h1>AI model inference efficiency</h1><p>AI model inference efficiency and runtime performance improvements for testing.</p></main>"
        enriched=sc.enrich(r,NOW,lambda *a,**k:Fake(page))
        self.assertEqual(enriched["page_checks"]["by_tier"],{"CORE":1,"EXTENSION":1})
        self.assertEqual(enriched["candidates"][1]["page_evidence"]["status"],"PAGE_TITLE_AND_EXCERPT_MATCH")
    def test_release_requires_exact_tag_and_matching_body(self):
        url="https://github.com/anthropics/claude-code/releases/tag/v1.2.3"
        c={"url":url,"title":"v1.2.3","evidence_excerpt":"Added runtime performance improvements for developers"}
        good=b"<main><h1>Release v1.2.3</h1><ul><li>Added runtime performance improvements for developers using the new agent tools.</li></ul></main>"
        self.assertEqual(sc.inspect_page(c,reg.sources()["Anthropic"],NOW,lambda *a,**k:Fake(good))["status"],"PAGE_TITLE_AND_EXCERPT_MATCH")
        wrong=good.replace(b"v1.2.3",b"v1.2.30")
        with self.assertRaises(ValueError):sc.inspect_page(c,reg.sources()["Anthropic"],NOW,lambda *a,**k:Fake(wrong))
        unrelated=good.replace(b"Added runtime performance improvements for developers",b"Read about unrelated links and menus")
        with self.assertRaises(ValueError):sc.inspect_page(c,reg.sources()["Anthropic"],NOW,lambda *a,**k:Fake(unrelated))
    def test_editor_excludes_unmatched_main_and_peer(self):
        checked=candidate();held=candidate("GitHub","two")
        held["page_evidence"]={"status":"HOLD"}
        r=report([checked,held])
        jobs=editor.prepare(r,NOW)
        self.assertEqual(len(jobs),1);self.assertEqual(len(jobs[0]["evidence"]),1)
    def test_extension_date_kind_not_lost(self):
        r=merged();c=r["candidates"][1]
        self.assertEqual(editor.evidence(c,1,NOW)["timestamp_basis"],"PUBLISHED")
    def test_ai_envelope_rejects_unmatched_peer(self):
        from test_editor import ENV
        r=report([candidate(),candidate("GitHub","two")])
        job=editor.prepare(r,NOW)[0]
        job["evidence"][1]["scope"]="feed metadata only"
        with self.assertRaises(ValueError):editor.envelope(job,ENV,NOW)
