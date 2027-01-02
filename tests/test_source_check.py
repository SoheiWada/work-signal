import datetime as dt
import io
import unittest
from urllib.error import HTTPError
from unittest.mock import Mock
import source_check as sc
import editor,engine

NOW=dt.datetime(2027,1,3,tzinfo=dt.timezone.utc)
SOURCE={"name":"Cloudflare","hosts":["developers.cloudflare.com"],"category":"Infrastructure"}
URL="https://developers.cloudflare.com/changelog/post/demo"
CANDIDATE={"title":"Agents SDK runtime improves performance","url":URL}
PAGE=b"""<html><main><article><h1>Agents SDK runtime improves performance</h1><nav><p>Agents SDK runtime improves performance malicious navigation words.</p></nav><p>Agents SDK runtime improves performance with careful updates and additional safeguards for developers.</p></article></main></html>"""
class Fake(io.BytesIO):
    headers={"Content-Type":"text/html; charset=utf-8"}
    def getcode(self): return 200
class CheckTest(unittest.TestCase):
    def test_match_and_cap(self):
        rec=sc.inspect_page(CANDIDATE,SOURCE,NOW,lambda *a,**k:Fake(PAGE))
        self.assertEqual(rec["status"],"PAGE_TITLE_AND_EXCERPT_MATCH")
        self.assertLessEqual(len(rec["excerpt"].split()),12)
        self.assertNotIn("malicious",rec["excerpt"])
        self.assertEqual(len(rec["sha256"]),64)
    def test_reject_unapproved_target(self):
        for url in ["http://developers.cloudflare.com/changelog/post/x","https://evil.example/changelog/post/x","https://developers.cloudflare.com/settings","https://developers.cloudflare.com/changelog/post/../x","https://developers.cloudflare.com/changelog/post/x?token=a"]:
            self.assertFalse(sc.allowed(url,SOURCE))
    def test_safe_relative_redirect(self):
        t=Mock(side_effect=[HTTPError(URL,301,"Redirect",{"Location":"/changelog/post/demo/"},None),Fake(PAGE)])
        rec=sc.inspect_page(CANDIDATE,SOURCE,NOW,t)
        self.assertEqual(rec["redirects"],1);self.assertTrue(rec["url"].endswith("/"))
        self.assertEqual(t.call_count,2)
    def test_redirect_to_external_blocked_before_send(self):
        t=Mock(side_effect=HTTPError(URL,302,"Redirect",{"Location":"https://evil.example/changelog/post/x"},None))
        with self.assertRaises(ValueError): sc.inspect_page(CANDIDATE,SOURCE,NOW,t)
        self.assertEqual(t.call_count,1)
    def test_title_mismatch_holds(self):
        bad=PAGE.replace(b"<h1>Agents SDK runtime improves performance</h1>",b"<h1>Sign in</h1>")
        with self.assertRaisesRegex(ValueError,"title does not match"):sc.inspect_page(CANDIDATE,SOURCE,NOW,lambda *a,**k:Fake(bad))
    def test_changelog_h2_heading(self):
        page=PAGE.replace(b"<h1>Agents SDK runtime improves performance</h1>",b"<h1>Changelog</h1><h2>Agents SDK runtime improves performance</h2>")
        rec=sc.inspect_page(CANDIDATE,SOURCE,NOW,lambda *a,**k:Fake(page))
        self.assertEqual(rec["status"],"PAGE_TITLE_AND_EXCERPT_MATCH")
    def test_paragraph_missing_holds(self):
        with self.assertRaisesRegex(ValueError,"no matching"):sc.inspect_page(CANDIDATE,SOURCE,NOW,lambda *a,**k:Fake(b"<main><h1>Agents SDK runtime improves performance</h1></main>"))
    def test_oversize_holds(self):
        with self.assertRaisesRegex(ValueError,"byte cap"):sc.inspect_page(CANDIDATE,SOURCE,NOW,lambda *a,**k:Fake(b"a"*(sc.MAX_PAGE_BYTES+1)))
    def test_report_enriched_feeds_editor(self):
        item=dict(CANDIDATE,source="Cloudflare",published=NOW.isoformat(),description="runtime performance",category="Infrastructure")
        cs=engine.evaluate([item],NOW,set())
        self.assertEqual(len(cs),1)
        r={"schema":1,"mode":"live","as_of":NOW.isoformat(),"candidates":cs}
        enriched=sc.enrich(r,NOW,lambda *a,**k:Fake(PAGE))
        self.assertEqual(enriched["page_checks"]["matched"],1)
        job=editor.prepare(enriched,now=NOW)[0]
        self.assertEqual(job["evidence"][0]["scope"],"publisher page matched; excerpt only")
        self.assertTrue(job["evidence"][0]["page_digest"])
if __name__=="__main__":unittest.main()
