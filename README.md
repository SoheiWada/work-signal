# WORK SIGNAL / Next — Intelligence Lab v0.1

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
- CONNECT: topic tags, deduplication, candidate prioritization; cross-source entity and event graph not implemented.
- ANALYZE: editorial questions and routing to ordinary or deep-dive queues; no model generation yet.
- VERIFY: date, URL, XML, source metadata checks. No independent corroboration yet.
- ANTICIPATE: not implemented; future hypotheses must be labeled and linked to evidence.
- EVOLVE: basic seen-item persistence; no autonomous model updates.
- No AI API calls; no publication; no scheduled runs; no Cloudflare resources. CI artifact only, two-day retention.
- CI runs only on public-repo next-lab ref with least permissions; no secrets.

## Next gate
Verify Cloudflare account is truly on Workers Free (not Paid or prepaid AI Gateway). Add a bounded provider adapter with explicit enablement, an account-wide usage check and shared durable budget before autonomous runs. Validate Japanese quality, provenance, unsupported claims, and multi-source corroboration using fixtures and observed source material. Keep public publishing disabled until approved. Migrate articles and legacy URLs separately; never merge this branch directly.
