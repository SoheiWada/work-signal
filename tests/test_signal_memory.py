import datetime as dt
import json
import unittest
import hashlib
import engine,editor,signal_memory as memory

NOW=dt.datetime(2027,1,3,tzinfo=dt.timezone.utc)
def candidate(source="Cloudflare",slug="one",title="AI agents runtime performance"):
    host={"Cloudflare":"developers.cloudflare.com","GitHub":"blog.github.com"}[source]
    path="/changelog/post/" if source=="Cloudflare" else "/changelog/"
    url="https://"+host+path+slug
    raw={"source":source,"title":title,"description":"AI runtime performance improvements","url":url,"category":"Infrastructure","published":NOW.isoformat()}
    c=engine.evaluate([raw],NOW,set())[0]
    c["page_evidence"]={"status":"PAGE_TITLE_AND_EXCERPT_MATCH","checked_at":NOW.isoformat(),"url":url+"/","page_title":title,"excerpt":"AI runtime performance improvements for agent developers","sha256":"a"*64}
    return c
def report(cs,now=NOW,mode="live"):
    return {"schema":1,"mode":mode,"as_of":now.isoformat(),"candidates":cs}

class MemoryTests(unittest.TestCase):
    def test_repeat_is_not_new(self):
        r=report([candidate()]);s,a=memory.observe(r,memory.init("live"),NOW)
        self.assertEqual(a["summary"]["new"],1)
        s,b=memory.observe(r,s,NOW)
        self.assertEqual(b["summary"]["new"],0);self.assertEqual(b["summary"]["unchanged"],1)
        self.assertEqual(b["summary"]["pending"],1)
    def test_raw_hash_does_not_create_update(self):
        c=candidate();s,_=memory.observe(report([c]),memory.init("live"),NOW)
        c["page_evidence"]["sha256"]="b"*64
        c["score"]=99
        _,r=memory.observe(report([c]),s,NOW)
        self.assertEqual(r["events"][0]["event"],"UNCHANGED")
    def test_feed_update_creates_revision(self):
        c=candidate();s,_=memory.observe(report([c]),memory.init("live"),NOW)
        c["title"]="AI agents runtime major performance update"
        c["page_evidence"]={"status":"HOLD"}
        s,r=memory.observe(report([c]),s,NOW)
        self.assertEqual(r["events"][0]["event"],"FEED_UPDATED")
        self.assertIsNone(s["entries"][c["id"]]["page_version"])
        self.assertFalse(r["events"][0]["eligible_for_review_trial"])
    def test_new_page_evidence(self):
        c=candidate();page=c.pop("page_evidence");s,_=memory.observe(report([c]),memory.init("live"),NOW)
        c["page_evidence"]=page
        _,r=memory.observe(report([c]),s,NOW)
        self.assertEqual(r["events"][0]["event"],"EVIDENCE_ADDED")
    def test_page_excerpt_revision(self):
        c=candidate();s,_=memory.observe(report([c]),memory.init("live"),NOW)
        c["page_evidence"]["excerpt"]="New runtime improvements for AI agent deployments"
        _,r=memory.observe(report([c]),s,NOW)
        self.assertEqual(r["events"][0]["event"],"EVIDENCE_CHANGED")
    def test_temporary_failure_not_reclassified_as_new(self):
        c=candidate();p=c["page_evidence"];s,_=memory.observe(report([c]),memory.init("live"),NOW)
        c["page_evidence"]={"status":"HOLD"}
        s,r=memory.observe(report([c]),s,NOW)
        self.assertEqual(r["events"][0]["event"],"UNCHANGED")
        self.assertFalse(r["events"][0]["eligible_for_review_trial"])
        c["page_evidence"]=p
        _,r=memory.observe(report([c]),s,NOW)
        self.assertEqual(r["events"][0]["event"],"UNCHANGED")
    def test_cross_source_edge_never_corroborated(self):
        _,r=memory.observe(report([candidate(),candidate("GitHub","two")]),memory.init("live"),NOW)
        self.assertEqual(len(r["relationships"]),1)
        self.assertEqual(r["relationships"][0]["kind"],"POSSIBLE_SAME_EVENT")
        self.assertFalse(r["relationships"][0]["corroborated"])
    def test_wrong_mode_and_older_report(self):
        r=report([candidate()])
        with self.assertRaises(ValueError):memory.observe(r,memory.init("demo"),NOW)
        s,_=memory.observe(r,memory.init("live"),NOW)
        with self.assertRaises(ValueError):memory.observe(report([candidate()],NOW-dt.timedelta(hours=1)),s,NOW)
    def test_invalid_id_rejected(self):
        c=candidate();c["id"]="f"*20
        with self.assertRaises(ValueError):memory.observe(report([c]),memory.init("live"),NOW)
    def test_simulation_does_not_mark_complete(self):
        r=report([candidate()]);s,_=memory.observe(r,memory.init("live"),NOW)
        packet=editor.prepare(r,NOW,s)[0];draft=editor.validate(packet,editor.simulate(packet),"SIMULATION_NOT_AI")
        with self.assertRaises(ValueError):memory.acknowledge_valid_draft(s,r,packet,draft,NOW)
        self.assertEqual(len(editor.prepare(r,NOW,s)),1)
    def test_valid_provider_receipt_skips_repeat_and_update_reopens(self):
        c=candidate();r=report([c]);s,_=memory.observe(r,memory.init("live"),NOW)
        packet=editor.prepare(r,NOW,s)[0]
        # Synthetic validated provider-shaped receipt; no actual network/AI.
        draft=editor.validate(packet,editor.simulate(packet),editor.MODEL)
        s=memory.acknowledge_valid_draft(s,r,packet,draft,NOW)
        self.assertEqual(editor.prepare(r,NOW,s),[])
        c["evidence_excerpt"]="new verified information"
        r=report([c]);s,_=memory.observe(r,s,NOW)
        self.assertEqual(len(editor.prepare(r,NOW,s)),1)
    def test_unobserved_revision_cannot_be_selected(self):
        c=candidate();r=report([c]);s,_=memory.observe(r,memory.init("live"),NOW)
        c["evidence_excerpt"]="changed"
        with self.assertRaises(ValueError):editor.prepare(r,NOW,s)
    def test_cross_publisher_identical_titles_kept(self):
        items=[{"source":source,"title":"AI agents runtime performance","description":"AI performance","url":"https://"+host+"/changelog/x","published":NOW.isoformat(),"category":"Infrastructure"} for source,host in [("GitHub","github.blog"),("Cloudflare","developers.cloudflare.com")]]
        self.assertEqual(len(engine.evaluate(items,NOW,set())),2)
if __name__=="__main__":unittest.main()
