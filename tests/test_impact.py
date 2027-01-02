import copy
import unittest
import impact
import signal_score as score
import durable_memory as d
import signal_memory as m
import editor
from test_signal_memory import NOW,candidate,report
from test_connect import healthy

def ready(cs):
    return dict(healthy(cs),coverage={"dropped_by_cap":0})

class ImpactTests(unittest.TestCase):
    def test_all_themes_have_lens(self):
        self.assertEqual(set(impact.LENSES),set(score.THEMES))
    def test_grounded_conditional_dossier(self):
        c=candidate(title="Agent runtime sandbox")
        result,queue=impact.build(ready([c]),m.init("live"),NOW)
        i=result["items"][0]
        self.assertEqual(i["status"],"HYPOTHESIS_READY")
        l=i["lenses"][0]
        self.assertEqual(l["anchor"],c["title"])
        self.assertEqual(l["page_digest"],c["page_evidence"]["sha256"])
        self.assertEqual(l["hypothesis_status"],"CONDITIONAL_UNTESTED")
        self.assertTrue(l["risk"] and l["validation"] and l["falsifier"])
        self.assertFalse(i["corroborated"])
        self.assertEqual(len(queue["candidates"]),1)
    def test_unchecked_source_has_no_hypothesis(self):
        c=candidate();c["page_evidence"]={"status":"HOLD"}
        r,q=impact.build(ready([c]),m.init("live"),NOW)
        self.assertEqual(r["items"][0]["status"],"HOLD_PAGE")
        self.assertEqual(r["items"][0]["lenses"],[])
        self.assertEqual(q["candidates"],[])
    def test_unclassified_verified_page_needs_context(self):
        c=candidate(title="Version 2.1.2")
        c["page_evidence"]["excerpt"]="This release contains several small changes and updates."
        r,q=impact.build(ready([c]),m.init("live"),NOW)
        self.assertEqual(r["items"][0]["status"],"NEEDS_CONTEXT")
        self.assertEqual(q["candidates"],[])
    def test_checked_excerpt_can_anchor_opaque_release(self):
        c=candidate(title="Version 2.1.2")
        c["page_evidence"]["excerpt"]="Agent runtime sandbox improvements for tools."
        r,_=impact.build(ready([c]),m.init("live"),NOW)
        l=r["items"][0]["lenses"][0]
        self.assertEqual(l["anchor_kind"],"CHECKED_EXCERPT")
        self.assertEqual(l["anchor"],c["page_evidence"]["excerpt"])
    def test_does_not_join_weak_title_and_excerpt(self):
        c=candidate(title="AI agent update")
        c["page_evidence"]["excerpt"]="This runtime receives a new revision."
        r,q=impact.build(ready([c]),m.init("live"),NOW)
        self.assertEqual(r["items"][0]["status"],"NEEDS_CONTEXT")
    def test_editor_queue_uses_specific_questions_without_changing_memory(self):
        c=candidate(title="Agent runtime sandbox")
        original=ready([c])
        before=copy.deepcopy(original)
        state,_=d.transaction(m.init("live"),original,NOW)
        r,q=impact.build(original,m.init("live"),NOW)
        jobs=editor.prepare(q,NOW,state)
        self.assertEqual(original,before)
        self.assertEqual(len(jobs),1)
        self.assertIn("比較検証",jobs[0]["verification_questions"][1])
        self.assertIn("採用を見送る条件",jobs[0]["verification_questions"][2])
        editor.validate(jobs[0],editor.simulate(jobs[0]),"SIMULATION_NOT_AI")
    def test_demo_is_not_ready_or_linked(self):
        r,q=impact.build(report([candidate()],mode="demo"),m.init("demo"),NOW)
        self.assertEqual(r["items"][0]["status"],"DEMO_ONLY")
        self.assertEqual(q["candidates"],[])
        self.assertNotIn('href="https://',impact.render(r))
    def test_partial_core_healthy_valid(self):
        r=ready([candidate()])
        r["status"]="PARTIAL"
        next(x for x in r["sources"] if x["source"]=="OpenAI")["state"]="HOLD"
        result,_=impact.build(r,m.init("live"),NOW)
        self.assertEqual(result["summary"]["hypothesis_ready"],1)
    def test_past_draft_not_requeued(self):
        c=candidate();r=ready([c]);s,_=d.transaction(m.init("live"),r,NOW)
        job=editor.prepare(r,NOW,s)[0]
        draft=editor.validate(job,editor.simulate(job),editor.MODEL)
        s=m.acknowledge_valid_draft(s,r,job,draft,NOW)
        result,q=impact.build(r,s,NOW)
        self.assertEqual(result["items"][0]["status"],"ALREADY_ANALYZED")
        self.assertEqual(q["candidates"],[])
    def test_max_two_lenses(self):
        c=candidate(title="AI agent runtime performance cron security monitoring")
        r,_=impact.build(ready([c]),m.init("live"),NOW)
        self.assertLessEqual(len(r["items"][0]["lenses"]),2)
    def test_html_escaped(self):
        c=candidate(title="Agent runtime sandbox <script>")
        r,_=impact.build(ready([c]),m.init("live"),NOW)
        self.assertNotIn("<script>",impact.render(r))
