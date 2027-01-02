import datetime as dt
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
import engine,editor

NOW=dt.datetime(2027,1,3,tzinfo=dt.timezone.utc)
ACCOUNT="a"*32
ENV={"WS_AI_ENABLE":"1","WS_CF_FREE_PLAN_ATTESTED_UTC":"2027-01-03",
     "CLOUDFLARE_ACCOUNT_ID":ACCOUNT,"WS_CF_FREE_PLAN_ATTESTED_ACCOUNT":ACCOUNT,"CLOUDFLARE_API_TOKEN":"fake-test-token"}
class EditorTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.p=Path(self.tmp.name)
        self.report=engine.build("demo",self.p,now=NOW)
        self.job=editor.prepare(self.report,now=NOW)[0]
    def live_job(self):
        # Synthetic data never leaves test process. Only exercise mocked transport.
        job=json.loads(json.dumps(self.job));job["mode"]="live";job["evidence"][0]["scope"]="publisher page matched; excerpt only";job["evidence"][0]["page_digest"]="a"*64;job["input_digest"]=editor.digest(job);return job
    def change(self,fn):
        body=json.loads(editor.simulate(self.job));fn(body)
        return json.dumps(body,ensure_ascii=False)
    def test_bounded_jobs_and_facts(self):
        jobs=editor.prepare(self.report,now=NOW)
        self.assertEqual(len(jobs),3);self.assertEqual(len(self.job["evidence"]),3)
        d=editor.validate(self.job,editor.simulate(self.job),"SIMULATION_NOT_AI")
        self.assertFalse(d["publication_allowed"]);self.assertEqual(d["status"],"REVIEW_REQUIRED")
        self.assertEqual(d["facts"][0]["reported_title"],self.job["evidence"][0]["title"])
    def test_reject_fake_anchor(self):
        raw=self.change(lambda b:b["significance"][0].update(anchor="invented quote"))
        with self.assertRaises(ValueError): editor.validate(self.job,raw,"fake")
    def test_reject_unknown_evidence(self):
        raw=self.change(lambda b:b["significance"][0].update(evidence_ids=["E99"]))
        with self.assertRaises(ValueError): editor.validate(self.job,raw,"fake")
    def test_reject_fake_facts_and_publish(self):
        for field in ("facts","publication_allowed"):
            raw=self.change(lambda b:b.update({field:True}))
            with self.assertRaises(ValueError): editor.validate(self.job,raw,"fake")
    def test_reject_unconditional_forecast(self):
        raw=self.change(lambda b:b["forecast"][0].update(text="確実に市場を支配する。"))
        with self.assertRaises(ValueError): editor.validate(self.job,raw,"fake")
    def test_reject_one_source_connection(self):
        raw=self.change(lambda b:b.update(connections=b["significance"]))
        with self.assertRaises(ValueError): editor.validate(self.job,raw,"fake")
    def test_reject_url_and_markup(self):
        for s in ("https://fake.example","<script>"):
            raw=self.change(lambda b:b["significance"][0].update(text=s))
            with self.assertRaises(ValueError): editor.validate(self.job,raw,"fake")
    def test_duplicate_json_key(self):
        raw=editor.simulate(self.job).replace('{"candidate_id":','{"candidate_id":"bad","candidate_id":',1)
        with self.assertRaises(ValueError): editor.validate(self.job,raw,"fake")
    def test_no_live_call_without_gates(self):
        transport=Mock()
        for job,env in [(self.job,ENV),(self.live_job(),{}),(self.live_job(),dict(ENV,WS_CF_FREE_PLAN_ATTESTED_UTC="2027-01-02")),(self.live_job(),dict(ENV,WS_CF_FREE_PLAN_ATTESTED_ACCOUNT="other")),(self.live_job(),dict(ENV,GITHUB_ACTIONS="true"))]:
            with self.assertRaises(ValueError): editor.cloudflare(job,self.p/"ledger.json",env,now=NOW,transport=transport)
        transport.assert_not_called();self.assertFalse((self.p/"ledger.json").exists())
    def test_live_without_primary_page_held(self):
        job=dict(self.job,mode="live")
        transport=Mock()
        with self.assertRaisesRegex(ValueError,"primary source page"):
            editor.cloudflare(job,self.p/"ledger.json",ENV,NOW,transport)
        transport.assert_not_called()
    def test_valid_mock_transport_one_call_only(self):
        job=self.live_job()
        fixture={"success":True,"result":{"choices":[{"finish_reason":"stop","message":{"content":editor.simulate(job)}}]}}
        transport=Mock(return_value=io.BytesIO(json.dumps(fixture).encode()))
        d=editor.cloudflare(job,self.p/"ledger.json",ENV,NOW,transport)
        self.assertEqual(d["provider"],editor.MODEL)
        req=transport.call_args.args[0]
        self.assertIn("api.cloudflare.com",req.full_url)
        self.assertEqual(json.loads(req.data)["max_tokens"],editor.MAX_OUTPUT_TOKENS)
        self.assertEqual(json.loads(req.data)["chat_template_kwargs"],{"enable_thinking":False})
        self.assertEqual(json.loads(req.data)["response_format"],{"type":"json_object"})
        with self.assertRaises(ValueError): editor.cloudflare(job,self.p/"ledger.json",ENV,NOW,transport)
        self.assertEqual(transport.call_count,1)
    def test_reject_truncated_real_trial_shape(self):
        job=self.live_job()
        fixture={"success":True,"result":{"choices":[{"finish_reason":"length","message":{"content":None}}]}}
        transport=Mock(return_value=io.BytesIO(json.dumps(fixture).encode()))
        with self.assertRaisesRegex(ValueError,"incomplete model response"):
            editor.cloudflare(job,self.p/"ledger.json",ENV,NOW,transport)
        with self.assertRaises(ValueError):
            editor.cloudflare(job,self.p/"ledger.json",ENV,NOW,transport)
        self.assertEqual(transport.call_count,1)
    def test_failed_attempt_consumes_slot(self):
        job=self.live_job();transport=Mock(side_effect=OSError("test"))
        with self.assertRaises(OSError): editor.cloudflare(job,self.p/"ledger.json",ENV,NOW,transport)
        with self.assertRaises(ValueError): editor.cloudflare(job,self.p/"ledger.json",ENV,NOW,transport)
        self.assertEqual(transport.call_count,1)
    def test_stale_report_and_unapproved_url(self):
        with self.assertRaises(ValueError): editor.prepare(self.report,now=NOW+dt.timedelta(days=2))
        self.report["candidates"][0]["url"]="https://malicious.example/test"
        with self.assertRaises(ValueError): editor.prepare(self.report,now=NOW)
    def test_demo_links_are_not_clickable(self):
        d=editor.validate(self.job,editor.simulate(self.job),"SIMULATION_NOT_AI")
        self.assertNotIn('href="https://',editor.render([d],"demo"))
if __name__=="__main__": unittest.main()
