import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import engine
NOW=dt.datetime(2027,1,3,tzinfo=dt.timezone.utc)
SOURCE={"name":"Cloudflare","hosts":["developers.cloudflare.com"],"category":"Infrastructure"}
class EngineTest(unittest.TestCase):
    def test_demo_and_output(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); r=engine.build("demo",p,now=NOW)
            self.assertEqual(len(r["candidates"]),3)
            self.assertEqual(r["AI_calls"],0);self.assertEqual(r["published"],0)
            self.assertIn("模擬データ", (p/"index.html").read_text())
            self.assertNotIn('href="https://', (p/"index.html").read_text())
            self.assertTrue(all(c["editorial_status"]=="REVIEW_REQUIRED" for c in r["candidates"]))
    def test_duplicate_and_seen(self):
        items=engine.parse(engine.fixture(SOURCE,NOW),SOURCE,NOW)
        result=engine.evaluate(items*2,NOW,set())
        self.assertEqual(len(result),1)
        self.assertEqual(engine.evaluate(items,NOW,{result[0]["id"]}),[])
    def test_unsafe_xml(self):
        with self.assertRaises(ValueError): engine.parse(b'<!DOCTYPE x><rss/>',SOURCE,NOW)
        with self.assertRaises(ValueError): engine.parse(b'x'*(engine.MAX_BYTES+1),SOURCE,NOW)
    def test_url_allowlist(self):
        for u in ["http://developers.cloudflare.com/a","https://developers.cloudflare.com.evil.test","https://user@developers.cloudflare.com/a","https://developers.cloudflare.com:8080/a"]:
            self.assertFalse(engine.valid_url(u,SOURCE["hosts"]))
    def test_stale_and_future(self):
        for delta in [-20,1]:
            self.assertEqual(engine.parse(engine.fixture(SOURCE,NOW+dt.timedelta(days=delta)),SOURCE,NOW),[])
    def test_no_qualifying_items(self):
        items=engine.parse(engine.fixture(SOURCE,NOW),SOURCE,NOW)
        items[0]["title"]="Unrelated";items[0]["description"]=""
        self.assertEqual(engine.evaluate(items,NOW,set()),[])
    def test_all_failed_preserves_output(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/"index.html").write_text("previous")
            with patch("engine.download",side_effect=OSError):
                r=engine.build("live",p,now=NOW)
            self.assertEqual(r["status"],"DEGRADED")
            self.assertEqual((p/"index.html").read_text(),"previous")
            self.assertTrue((p/"failure.json").exists())
    def test_atom(self):
        xml=b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>AI worker</title><link href="https://developers.cloudflare.com/a"/><updated>2027-01-03T00:00:00Z</updated><summary>performance</summary></entry></feed>'
        self.assertEqual(len(engine.parse(xml,SOURCE,NOW)),1)
    def test_escape(self):
        r={"mode":"live","candidates":[{"source":"x","type":"x","score":77,"title":"<script>alert(1)</script>","topics":["AI"],"questions":["<script>"],"url":"https://example.com"}],"sources":[],"as_of":"now","AI_calls":0}
        self.assertNotIn("<script>",engine.render(r))
if __name__=="__main__": unittest.main()
