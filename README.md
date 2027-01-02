# WORK SIGNAL / Next — Intelligence Lab v0.11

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
- CONNECT: topic tags, deduplication, candidate prioritization; topic-linked evidence bundles and deterministic relationship graph; no independent corroboration.
- ANALYZE: editorial questions, routing and review-only structured AI adapter. A one-off manual connector trial reached the provider but returned no complete draft; scheduled inference remains disabled.
- VERIFY: date, URL, XML, source metadata checks. No independent corroboration yet.
- ANTICIPATE: conditional forecasts are accepted only as unverified hypotheses linked to evidence.
- EVOLVE: bounded version-aware memory and pending/draft-ready queue. No autonomous model updates.
- No AI API calls in CI; no publication; no scheduled runs; no new Cloudflare resources. CI review artifacts have two-day retention; the metadata-only memory branch is durable.
- CI runs only on public-repo next-lab ref with least permissions; no secrets.

## Next gate
Verify Cloudflare account is truly on Workers Free (not Paid or prepaid AI Gateway). Before any live model test, verify plan, current pricing/model eligibility, and account usage. Shared durable usage accounting remains required before automated operation. Validate Japanese quality, provenance, unsupported claims, and multi-source corroboration using fixtures and observed source material. Keep public publishing disabled until approved. Migrate articles and legacy URLs separately; never merge this branch directly.

## Editor (v0.2)
```sh
python3 editor.py --mode simulate --report demo/report.json --out demo
python3 source_check.py --report live/report.json --out live/enriched.json
python3 signal_memory.py --report live/enriched.json --state live/memory.json --out live
python3 editor.py --mode prepare --report live/enriched.json --memory-state live/memory.json --out live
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
--ledger /persistent/private/path/budget.json --memory-state /persistent/private/path/memory.json. Never store credentials, the private AI budget ledger, or private live AI state on GitHub.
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

## Signal memory (v0.4)
Use the same persistent path for each run. Do not pass the older engine --state flag when
using this new ledger: that flag filters observations before revision detection.
The memory compares normalized feed title and short excerpt, and tracks the checked
page excerpt independently. Retrieval timestamps, raw page hash and score changes
alone are not new events. It retains up to 1,200 metadata entries for 90 days, with
explicit capacity failure instead of silently evicting active state.
A transient page failure retains the historical fingerprint, but holds live analysis.
New or changed signals remain PENDING until a real provider response passes validation.
Only the actual live adapter path may acknowledge a draft; simulations do not.
DRAFT_READY means completed review draft, not approved for publication.
Topic and title overlap links never claim independent corroboration.
The v0.4 CI replay verified new -> unchanged; the demo still runs this replay.
The v0.5 live path now uses the durable memory transaction below instead. Scheduling
remains disabled; review artifacts expire after two days.

## Durable observation memory (v0.5)
`next-lab-memory` is a separate public branch containing only the metadata snapshot and
a README. It has no workflow and is not a publishing target. Each successful lab push
(or explicit manual run, if available) restores the snapshot, collects current feeds,
and computes the new version. A separate write job verifies the original branch head,
recomputes the snapshot from the same observation, and pushes only memory.json without
force. The collector has read-only permissions; the writer makes no external feed or AI
requests. No private editorial drafts, excerpts, credentials or budget ledger enter this
branch. The active snapshot retains 90 days / 1,200 records; Git commit history remains
public and is not automatically erased. Failed feeds, missing state, unexpected fields,
stale reports, or a concurrent state update block persistence rather than resetting history.
No cron, production deployment or automatic AI invocation is enabled.


## CONNECT / specific thematic leads (v0.6)
```sh
python3 connect.py --report live/enriched.json --baseline ledger/memory.json --out live
```
Connect produces connect.json and connect.html in the existing review artifact, not
the public site. Six explicit, conjunctive title rules cover agent runtime, scheduling,
inference efficiency, security monitoring, runtime efficiency and edge deployment.
Generic AI or cloud keywords alone do not qualify. Distinct publisher names, not
article counts, determine multi-publisher status; a current page match requires a
fresh successful primary-page check and theme match in its title. A multi-publisher
match is a research lead, not corroboration, proof of a sector-wide trend or an
assessment of publisher independence. Missing/failed pages remain feed-only leads.
Each theme offers a research question and counter-checks before editorial use.
Historical counts are unique URLs first observed in the latest 7-day and preceding
7-day windows, classified with their latest retained title. They do not count all
published items or prove growth; repeat scans do not add observations, and historical
publishers cannot upgrade present-day evidence. Demo results are labeled and cannot
qualify as live leads. A degraded scan fails closed. No AI, new state schema, new cloud
resources, scheduling or publishing is enabled by this feature.


## OBSERVATORY / source trials (v0.7)
```sh
python3 observatory.py --out observatory
```
Five probationary channels are configured separately from the three-source core:
OpenAI News RSS, Anthropic Claude Code releases, Google Gemini CLI releases,
Microsoft Agent Framework releases, and Hugging Face main editorial blog RSS.
Release channels are product-specific, not full corporate news coverage.
Hugging Face may host guest authors; author identity is not inferred from domain.
Nested community-blog paths are excluded. Exact allowlisted host and article-path
patterns prevent another GitHub repository from being attributed to a publisher.
RSS link or explicit permalink GUID and Atom alternate links are supported;
release updates without a published timestamp are labeled UPDATED. Recognizable
unstable release tags are excluded, and Gemini CLI accepts stable-version tags only.
One bounded request per channel (8-second socket timeout, 8 MB response cap, no
redirects, no retry), at most 40 entries inspected and 2 candidates per channel.
No eligible item is different from a failed or malformed feed. Per-channel failures
are HOLD, not an interruption of the core scan. An independent read-only CI job
produces observatory.json and observatory.html in a two-day trial artifact.
No trial result enters core durable memory, CONNECT, or the editor until deliberate
promotion after observed successful retrieval and validation. Current coverage
is a sample, not a comprehensive industry news feed. No scheduling, publication,
new service or AI call has been enabled.


## SYNTHESIS / unified observation (v0.8)
The v0.7 five probationary feed endpoints passed live retrieval. They are now
extension sources in the unified registry, while the original three remain required
core sources. The former trial job is replaced by one integrated read-only job:
```sh
python3 engine.py --mode live --out live
python3 synthesis.py --core live/report.json --out live
python3 source_check.py --report live/integrated.json --out live/enriched.json
```
Synthesis admits only valid candidates from healthy allowlisted channels. It has a
12-candidate global limit, sharing six places per group before filling spare places.
Core acquisition failure blocks persistence; an optional channel failure is PARTIAL
and admits no candidates from the failed channel. Existing unexpired historical
records remain available. Source statuses are checked against the entire registry.
Memory schema is unchanged, and publication remains disabled. The raw Observatory
report represents the acquisition stage before integration, not the final admission.
Primary-page checks are capped at three core and three extension candidates. Release
pages must match the exact release tag in a heading and at least two tokens of the
short feed excerpt in the checked page text; weaker results stay on HOLD.
Editor selection now excludes all live items without matched pages, including
related candidates; actual provider invocation rejects unchecked peer evidence.
Release date basis is retained in CONNECT and editor packets, not mislabeled as
confirmed publication time. CONNECT remains title-based and intentionally does not
infer technical trends from opaque version strings. No AI or scheduled runs.


## SIGNAL SCORE / TREND DETECTION (v0.9)
The scoring stage assigns a transparent review priority (not probability or market
impact): specific theme 0/20/30, current publisher-page evidence 10/30, explicit
operational relevance 0/20, newly observed/changed event 0/6/10, distinct publisher
theme overlap 0/5/10. A hold never outranks an eligible item for editorial preparation.
Themes may be detected in a title or fresh checked excerpt separately; an opaque
release title alone does not imply a trend. No independent corroboration is claimed.
The read-only job produces signal-score.json, signal-score.html, trend.json, and a
ranked report consumed by the existing simulation editor. No AI invocation.
`trend-history.json` on the isolated public metadata branch contains only coverage
dates, last observation timestamps, complete-sample flags, and a configuration digest.
The writer recomputes it and memory.json before a single non-force commit; no
additional write paths. Coverage uses Japan time, retaining 35 days in the active
snapshot, excluding today from comparisons. A day qualifies only after all eight
configured channels responded and no candidates were dropped by the global cap.
Fourteen previous qualifying days are required before comparing adjacent seven-day
samples. Count unique URLs first observed, categorized by latest retained title;
only a rise of at least two to at least three URLs from at least two publishers
flags a sampled increase. Even that is not sector-wide growth, forecast, causation,
or continuous observation; each acquisition remains bounded. Partial source scans
do not supply qualifying coverage. A registry/theme configuration change requires
an explicit journal migration. No historical coverage was fabricated/backfilled.
No cron, new cloud services, or publishing enabled. Older public Git commits remain.

 
## IMPACT ANALYSIS (v0.10)
```sh
python3 impact.py --report live/enriched.json --baseline ledger/memory.json --out live
```
For each fresh page-matched candidate, link up to two narrowly matched technical
themes to an exact title or checked-excerpt anchor and source page digest.
Eight deterministic lenses generate conditional research hypotheses: relevant
stakeholders, adoption condition, possible mechanism, implications for organizations
and people, risk, controlled comparison, falsification condition, and a broader
social question. These are explicitly not verified effects, model-generated
analysis, market estimates, or forecasts. No context is fabricated for opaque
releases. Unclassified or unchecked signals remain in ordinary memory and the
priority report; they are held out of the specialized impact editorial queue.
Completed drafts are not requeued. The original report and ranking are not changed.
The review-only impact-ranked.json contains eligible candidates in priority order
with concrete comparison and rejection questions; its questions feed the existing
simulation editor. impact.json and impact.html are review artifacts, never
production output or durable state. The existing draft digest is now preserved
when an already-completed unchanged signal is re-observed, preventing a
state-schema failure; changed signals reopen as pending. No change to the trend
configuration fingerprint, no new resources, scheduled execution, AI or publication.

 
## ANTICIPATE (v0.11)
```sh
python3 anticipate.py --report live/enriched.json --baseline ledger/memory.json --history ledger/trend-history.json --out live
```
Five original cross-theme research questions: resilient automation, governed
defensive security, efficient inference, distributed runtime, and creative
prototyping. The engine recomputes score and observation coverage from validated
inputs. It requires a current matched page with a theme-specific exact title or
checked-excerpt anchor in each of the two required themes, two different candidate
IDs and publisher identities, current full eight-channel sample with no global
candidate-cap omissions, fourteen qualifying prior JST days, and a sampled
increase in at least one of the relevant themes. Only all four gates together
permit a conditional review scenario with opposing path and explicit conditions.
Without this, a two-publisher pair is a WATCH question only, without a directional
scenario; single-sided evidence remains INSUFFICIENT_CURRENT_EVIDENCE. If neither
theme is observed, omit the scenario entirely. Each visible question includes tests,
disconfirmation criteria and observation indicators. The suggested seven-day
review interval is not an event prediction or an active scheduled task.
Publisher diversity and observed sampled counts do not prove independence,
actual adoption, a causal relationship, or future outcomes.
anticipate.json/html are read-only review artifacts. No scenario is automatically
inserted into model packets or published. No new durable schema or trend
configuration change, no AI, no new cloud resources or scheduling.

## AUTONOMY / LEARNING LEDGER (v0.12–0.13)
The default branch schedule triggers the pinned lab engine at 07:17 JST daily.
The legacy website and NBA workflows are paused; no AI invocation or publication.
The isolated memory branch now includes learning-history.json, initialized
explicitly with an empty journal and no fabricated past samples. Each JST day's
first complete bounded sample freezes its source-health states and the candidate
IDs, publisher identities and title themes of URLs first observed on that day.
Partial samples can be replaced by a complete one; later complete runs never
rewrite the frozen classification or count a repeated URL again. Missing days
are not zero observations. The 35-day ledger contains no page text or secrets.
learning.json reports 14 prior days' completeness, missing and partial days,
per-source response-day counts and adjacent 7-day sampled novelty comparisons.
Only 14 complete prior days permit increase/decrease thresholds; at least
three unique URLs in the larger window, a difference of two and two publishers
are required. This is deterministic historical evidence, not model training,
independent corroboration, or sector-wide trends. Existing scenario gates are
unchanged pending real coverage. Both workflows recompute the new ledger with
the original baseline and verify expected output before a non-force atomic
commit of the three metadata files. No new cloud resource.
