import datetime as dt
import unittest
from xml.sax.saxutils import escape
import observatory as o

NOW=dt.datetime(2027,1,3,tzinfo=dt.timezone.utc)
S={s["name"]:s for s in o.registry()}

def rss(url,kind="link",date="Sun, 03 Jan 2027 00:00:00 GMT"):
    tag=f"<link>{escape(url)}</link>" if kind=="link" else f'<guid isPermaLink="{kind}">{escape(url)}</guid>'
    return f"<rss version='2.0'><channel><item><title>AI model inference efficiency</title>{tag}<pubDate>{date}</pubDate><description>AI inference latency and runtime performance</description></item></channel></rss>".encode()

def atom(url,tag="updated"):
    return f'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>AI agent runtime performance</title><link href="{escape(url)}" rel="alternate"/><{tag}>2027-01-03T00:00:00Z</{tag}><content>AI runtime cost and latency improvements</content></entry></feed>'.encode()

class ObservatoryTests(unittest.TestCase):
    def test_registry_count(self):
        self.assertEqual(len(S),5)
    def test_openai_rss(self):
        items,info=o.parse(rss("https://openai.com/index/release"),S["OpenAI"],NOW)
        self.assertEqual(info["recent"],1);self.assertEqual(items[0]["timestamp_basis"],"PUBLISHED")
    def test_hf_guid_requires_permalink(self):
        url="https://huggingface.co/blog/new-model"
        self.assertEqual(len(o.parse(rss(url,"true"),S["Hugging Face"],NOW)[0]),1)
        with self.assertRaises(ValueError):o.parse(rss(url,"false"),S["Hugging Face"],NOW)
    def test_hf_community_path_excluded(self):
        with self.assertRaises(ValueError):o.parse(rss("https://huggingface.co/blog/random-user/post"),S["Hugging Face"],NOW)
    def test_release_updated_not_published(self):
        items,_=o.parse(atom("https://github.com/anthropics/claude-code/releases/tag/v1.2.3"),S["Anthropic"],NOW)
        self.assertEqual(items[0]["timestamp_basis"],"UPDATED")
    def test_github_other_repo_rejected(self):
        with self.assertRaises(ValueError):o.parse(atom("https://github.com/other/claude-code/releases/tag/v1.2.3"),S["Anthropic"],NOW)
    def test_google_nightly_held_out(self):
        items,info=o.parse(atom("https://github.com/google-gemini/gemini-cli/releases/tag/v1.2.3-nightly.1"),S["Google"],NOW)
        self.assertEqual(items,[]);self.assertEqual(info["unstable_skipped"],1)
    def test_google_stable_allowed(self):
        self.assertEqual(len(o.parse(atom("https://github.com/google-gemini/gemini-cli/releases/tag/v1.2.3"),S["Google"],NOW)[0]),1)
    def test_wrong_host_query_dots_rejected(self):
        for url in ("https://openai.com.evil.test/index/a","https://openai.com/index/a?secret=x","https://openai.com/index/..","https://openai.com/index/%2e%2e"):
            self.assertFalse(o.article_url(url,S["OpenAI"]))
    def test_html_empty_and_dtd_rejected(self):
        for data in (b"<html/>",b"<rss><channel/></rss>",b"<!DOCTYPE rss><rss/>",b"\x00<rss/>"):
            with self.assertRaises(ValueError):o.parse(data,S["OpenAI"],NOW)
    def test_stale_feed_has_no_current_candidates(self):
        items,info=o.parse(rss("https://openai.com/index/old",date="Sun, 01 Nov 2026 00:00:00 GMT"),S["OpenAI"],NOW)
        self.assertEqual(info["approved_dated"],1);self.assertEqual(items,[])
    def test_failure_isolated(self):
        def fetch(s):
            if s["name"]=="OpenAI":return rss("https://openai.com/index/release")
            raise OSError("offline")
        r=o.scan(NOW,fetch,[S["OpenAI"],S["Google"]])
        self.assertEqual(r["summary"]["healthy"],1);self.assertEqual(r["summary"]["held"],1)
        self.assertEqual(r["summary"]["candidates"],1);self.assertEqual(r["summary"]["durable_writes"],0)
        self.assertEqual(r["candidates"][0]["editorial_status"],"SOURCE_TRIAL_REVIEW_ONLY")
    def test_cap_per_source(self):
        xml="<rss><channel>"+"".join(f"<item><title>AI runtime performance {i}</title><link>https://openai.com/index/release-{i}</link><pubDate>Sun, 03 Jan 2027 00:00:00 GMT</pubDate><description>AI runtime memory performance</description></item>" for i in range(10))+"</channel></rss>"
        r=o.scan(NOW,lambda s:xml.encode(),[S["OpenAI"]])
        self.assertEqual(r["summary"]["candidates"],2)
