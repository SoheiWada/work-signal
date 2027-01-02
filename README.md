# WORK SIGNAL / Next — Intelligence Lab v0.3

Information is everywhere. Intelligence is not.

Production-independent prototype. **Do not merge this branch into main.** Its root is deliberately separate from the old site and workflows. The NBA, existing articles, domain and production Pages are not part of this branch.

## Build
Python 3.10+ only. No pip, key, database, Docker or standing server.
```sh
python3 -m unittest discover -s tests -v
python3 engine.py --mode demo --out demo
python3 -m http.server 8080 --directory demo
```
Open localhost:8080. Demo content is explicitly fictitious.

```sh
python3 engine.py --mode live --out live --state ./state.json
```
Live is a bounded probe, not a publisher. Only configured HTTPS publisher feeds, no redirects, bounded item counts and payload, 12-second connection timeout, duplicate suppression, source attribution, timestamp validation, topic/impact screening. All results are review candidates. The score is a heuristic, not verification of a claim. State remembers accepted URL IDs locally; it is not a full article archive. Reuse state between runs to suppress previously seen candidates.

## Architecture / stage
- DETECT: RSS and Atom from explicit allowlist.
- CONNECT: topic tags, deduplication, candidate prioritization; topic-related evidence bundles, not independent corroboration; event graph not implemented.
- ANALYZE: editorial questions, routing and review-only structured AI adapter. A one-off manual connector trial reached the provider but returned no complete draft; scheduled inference remains disabled.
- VERIFY: date, URL, XML, source metadata checks. No independent corroboration yet.
- ANTICIPATE: conditional forecasts are accepted only as unverified hypotheses linked to evidence.
- EVOLVE: basic seen-item persistence; no autonomous model updates.
- No AI API calls in CI; no publication; no scheduled runs; no new Cloudflare resources. CI artifact only, two-day retention.
- CI runs only on public-repo next-lab ref with least permissions; no secrets.

## Next gate
Verify Cloudflare account is truly on Workers Free (not Paid or prepaid AI Gateway). Before any live model test, verify plan, current pricing/model eligibility, and account usage. Shared durable usage accounting remains required before automated operation. Validate Japanese quality, provenance, unsupported claims, and multi-source corroboration using fixtures and observed source material. Keep public publishing disabled until approved. Migrate articles and legacy URLs separately; never merge this branch directly.

## Editor (v0.2)
```sh
python3 editor.py --mode simulate --report demo/report.json --out demo
python3 source_check.py --report live/report.json --out live/enriched.json
python3 editor.py --mode prepare --report live/enriched.json --out live
```
Open editor.html for review. Simulation is deterministic and is not AI. Prepare creates review-only
model input packets (publisher title, short feed excerpt, related topic leads and questions).
This is not corroboration; no claim is fact-checked merely by matching an anchor. The provider
interface enforces exact evidence IDs, verbatim anchors, distinct publishers in connections,
conditional forecasts, bounded JSON, and never accepts a model publication decision.
Primary-page extraction is now implemented; semantic/independent verification remains future work.

Live Cloudflare trial is deliberately NOT wired to CI. It requires a user/operator to verify
Workers Free (not Paid or prepaid Gateway) in the actual account dashboard on that UTC date,
then set WS_AI_ENABLE=1, WS_CF_FREE_PLAN_ATTESTED_UTC=YYYY-MM-DD,
WS_CF_FREE_PLAN_ATTESTED_ACCOUNT (same account ID as CLOUDFLARE_ACCOUNT_ID),
CLOUDFLARE_ACCOUNT_ID, CLOUDFLARE_API_TOKEN (scoped to Workers AI) through secure local
environment and run editor.py --mode cloudflare --report live/enriched.json --out live
--ledger /persistent/private/path/budget.json. Never store credentials or ledger on GitHub.
The manual flag is an attestation, not an API verification. No fallback or retries. Explicitly blocked under GitHub Actions. The test
limit is at most ONE attempt per UTC day on the same persistent host and journal (including
failed calls), max output 600 tokens. It does not count account-wide Neurons. Do not enable
if the verified free plan is not the hard billing boundary. The one-off manual connector test on 2027-01-03 JST consumed 21.97 Neurons (617 input, 600 completion tokens). Provider returned success with finish_reason=length and no answer. Rejected; no retry, no output published. The adapter now disables thinking for this bounded editorial task and requests JSON output, per the supported Gemma model parameters. Actual corrected response is not yet tested.

## Primary source checks (v0.3)
The top three live candidates can be checked against publisher article pages without AI.
Only known publisher HTTPS paths; up to two same-publisher redirects; 2 MB response limit.
HTML main/article paragraphs and h1/h2 are inspected. The page title must overlap the
feed title, and a relevant short excerpt is selected (at most 12 words / 120 characters).
We store the retrieval timestamp, source URL and content hash, not the entire publisher article.
A successful check proves the primary page was reachable and metadata matched, not that
a claim is true. A failed check is a hold. Live AI inference now refuses a candidate without
a checked primary page. Related publisher leads are never labeled as corroboration.
