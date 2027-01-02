"""Deterministic signal history and relationship graph. No AI, no publication."""
import argparse
import datetime as dt
import hashlib
import html
import json
import re
import sys
from pathlib import Path
from itertools import combinations
from engine import atomic, timestamp, canonical, valid_url
from source_check import allowed, tokens

ROOT=Path(__file__).resolve().parent
MAX_ENTRIES=1200
KEEP_DAYS=90
MAX_REPORT_CANDIDATES=12

def norm(v): return re.sub(r"\s+"," ",str(v or "")).strip()
def stable(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()
def fingerprint(c):
    # Do not include collection time, page HTML hash, score, or publication timestamp.
    return stable({"title":norm(c["title"]),"excerpt":norm(c.get("evidence_excerpt"))})
def page_fingerprint(c):
    page=c.get("page_evidence",{})
    if page.get("status")!="PAGE_TITLE_AND_EXCERPT_MATCH": return None
    return stable({"title":norm(page.get("page_title")),"excerpt":norm(page.get("excerpt"))})
def validate_candidate(c,sources):
    cid=c.get("id")
    if not isinstance(cid,str) or not re.fullmatch(r"[a-f0-9]{20}",cid):
        raise ValueError("invalid candidate ID")
    source=sources.get(c.get("source"))
    if not source or not valid_url(c.get("url",""),source["hosts"]): raise ValueError("unapproved source")
    if source.get("tier")=="EXTENSION" and not allowed(c["url"],source): raise ValueError("unapproved extension path")
    if hashlib.sha256(canonical(c["url"]).encode()).hexdigest()[:20]!=cid: raise ValueError("ID does not match URL")
    if not timestamp(c.get("published","")) or not norm(c.get("title")): raise ValueError("invalid candidate metadata")
    if not isinstance(c.get("topics"),list) or not c["topics"] or any(t not in {"AI","SECURITY","INFRASTRUCTURE","EFFICIENCY"} for t in c["topics"]):
        raise ValueError("invalid topic list")
    page=c.get("page_evidence",{})
    if page.get("status")=="PAGE_TITLE_AND_EXCERPT_MATCH":
        if not allowed(page.get("url",""),source) or not re.fullmatch(r"[a-f0-9]{64}",page.get("sha256","")) or not page.get("excerpt"):
            raise ValueError("invalid primary page evidence")
    return cid
def graph(entries):
    edges=[]
    for a,b in combinations(entries,2):
        if a["source"]==b["source"]: continue
        topics=sorted(set(a["topics"])&set(b["topics"]))
        ta,tb=tokens(a["title"]),tokens(b["title"])
        similarity=len(ta&tb)/len(ta|tb) if ta|tb else 0
        if not topics: continue
        if similarity>=0.8 and len(ta&tb)>=4:
            kind="POSSIBLE_SAME_EVENT"
        elif len(topics)>=2 or (len(ta&tb)>=2 and similarity>=0.25):
            kind="RELATED_TOPIC"
        else: kind="SHARED_TOPIC_LEAD"
        edges.append({"a":a["id"],"b":b["id"],"kind":kind,"topics":topics,
                      "title_similarity":round(similarity,3),"corroborated":False})
    return edges
def init(mode): return {"schema":1,"mode":mode,"last_observed":None,"entries":{}}
def validate_state(state,mode,now):
    if not isinstance(state,dict) or state.get("schema")!=1 or state.get("mode")!=mode or not isinstance(state.get("entries"),dict):
        raise ValueError("state schema or mode mismatch")
    if len(state["entries"])>MAX_ENTRIES: raise ValueError("state capacity exceeded")
    last=timestamp(state.get("last_observed","") or "")
    if state["last_observed"] is not None and (not last or last>now+dt.timedelta(minutes=10)):
        raise ValueError("state clock rollback or invalid timestamp")
    for k,x in state["entries"].items():
        if x.get("id")!=k or not timestamp(x.get("last_seen","")) or not timestamp(x.get("first_seen","")):
            raise ValueError("invalid historical entry")
        if x.get("status") not in {"PENDING","DRAFT_READY"} or not re.fullmatch(r"[0-9a-f]{64}",x.get("feed_version","")):
            raise ValueError("invalid historical version")
    return last
def observe(report,state,now=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    if report.get("schema")!=1 or report.get("mode") not in {"live","demo"}:
        raise ValueError("unsupported report")
    mode=report["mode"]; observed=timestamp(report.get("as_of",""))
    if not observed or observed>now+dt.timedelta(minutes=10) or now-observed>dt.timedelta(hours=24):
        raise ValueError("stale or invalid report")
    last=validate_state(state,mode,now)
    if last and observed<last: raise ValueError("older report cannot overwrite state")
    from source_registry import sources as registry
    sources=registry()
    candidates=report.get("candidates")
    if not isinstance(candidates,list) or len(candidates)>MAX_REPORT_CANDIDATES: raise ValueError("candidate bound")
    # Copy before changes: malformed publication cannot partially mutate input state.
    state=json.loads(json.dumps(state))
    cutoff=now-dt.timedelta(days=KEEP_DAYS)
    state["entries"]={cid:r for cid,r in state["entries"].items() if timestamp(r["last_seen"])>=cutoff}
    seen=set();events=[];current=[]
    for c in candidates:
        cid=validate_candidate(c,sources)
        if cid in seen: raise ValueError("duplicate candidate in report")
        seen.add(cid)
        fv=fingerprint(c);pv=page_fingerprint(c);previous=state["entries"].get(cid)
        if not previous: event="NEW"
        elif fv!=previous["feed_version"]: event="FEED_UPDATED"
        elif pv and not previous.get("page_version"): event="EVIDENCE_ADDED"
        elif pv and pv!=previous.get("page_version"): event="EVIDENCE_CHANGED"
        else:event="UNCHANGED"
        if previous and previous["url"]!=c["url"]: raise ValueError("ID collision or noncanonical URL")
        changed=event!="UNCHANGED"
        # Keep previous verified page fingerprint after a temporary acquisition failure,
        # but current eligibility still requires a fresh, matched primary page.
        effective_page=pv or (previous.get("page_version") if previous and event!="FEED_UPDATED" else None)
        status="PENDING" if changed else previous["status"]
        r={"id":cid,"source":c["source"],"url":c["url"],"title":c["title"],
           "topics":sorted(set(c["topics"])),"feed_version":fv,"page_version":effective_page,
           "first_seen":previous["first_seen"] if previous else observed.isoformat(),
           "last_seen":observed.isoformat(),"status":status}
        if status=="DRAFT_READY" and previous and previous.get("draft_digest"):
            r["draft_digest"]=previous["draft_digest"]
        if len(state["entries"])>=MAX_ENTRIES and not previous:
            raise ValueError("memory full; explicit archival required")
        state["entries"][cid]=r
        eligible=bool(pv) and status=="PENDING" and mode=="live"
        events.append({"id":cid,"title":c["title"],"source":c["source"],"event":event,
                       "primary_page_ready":bool(pv),"analysis_status":status,"eligible_for_review_trial":eligible})
        current.append(r)
    state["last_observed"]=observed.isoformat()
    edges=graph(current)
    summary={"new":sum(e["event"]=="NEW" for e in events),"changed":sum(e["event"] in {"FEED_UPDATED","EVIDENCE_ADDED","EVIDENCE_CHANGED"} for e in events),
             "unchanged":sum(e["event"]=="UNCHANGED" for e in events),"pending":sum(e["analysis_status"]=="PENDING" for e in events),
             "eligible":sum(e["eligible_for_review_trial"] for e in events),"relationships":len(edges),"retained":len(state["entries"])}
    return state,{"schema":1,"mode":mode,"as_of":observed.isoformat(),"summary":summary,"events":events,"relationships":edges,
                  "note":"Topic links are leads, never independently corroborated facts. Unchanged pending work is not a new signal and is not marked processed."}
def pending_ids(report,state,now=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    validate_state(state,report["mode"],now)
    ids=set()
    for c in report["candidates"]:
        r=state["entries"].get(c["id"])
        if not r or r["feed_version"]!=fingerprint(c) or (page_fingerprint(c) and r.get("page_version")!=page_fingerprint(c)):
            raise ValueError("observe current report before selecting pending work")
        if r["status"]=="PENDING": ids.add(c["id"])
    return ids

def acknowledge_valid_draft(state,report,packet,draft,now=None):
    """Call only after the actual provider response passes editor.validate."""
    import editor
    now=now or dt.datetime.now(dt.timezone.utc)
    if report["mode"]!="live" or draft.get("provider")!=editor.MODEL:
        raise ValueError("simulated drafts cannot acknowledge pending live work")
    if packet["candidate_id"] not in pending_ids(report,state,now):
        raise ValueError("draft not pending for current version")
    checked=editor.validate(packet,json.dumps(draft["analysis"],ensure_ascii=False),editor.MODEL)
    if checked!=draft: raise ValueError("draft receipt does not match validation")
    result=json.loads(json.dumps(state))
    r=result["entries"][packet["candidate_id"]]
    r["status"]="DRAFT_READY";r["draft_digest"]=stable(draft)
    # Review is still required: this is an analysis completion marker, never publication approval.
    return result

def render(report):
    e=lambda x:html.escape(str(x),quote=True)
    s=report["summary"]; events=report["events"]; names={x["id"]:x["title"] for x in events}
    rows="".join(f'<tr><td>{e(x["source"])}</td><td>{e(x["title"])}</td><td>{e(x["event"])}</td><td>{e(x["analysis_status"])}</td></tr>' for x in events)
    links="".join(f'<li>{e(names[x["a"]])} ↔ {e(names[x["b"]])}<small>{e(x["kind"])} | {e(", ".join(x["topics"]))} | 裏付け未確認</small></li>' for x in report["relationships"])
    return f"""<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="robots" content="noindex,nofollow"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'"><title>WORK SIGNAL | Memory Lab</title><style>body{{margin:0;background:#101419;color:#e9edf0;font:15px/1.7 system-ui}}main{{max-width:1100px;margin:auto;padding:24px}}h1{{font-size:clamp(30px,6vw,60px);letter-spacing:-.05em}}.metrics{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}}.metric,section{{background:#1a2027;border:1px solid #39424a;padding:16px;margin:12px 0}}strong{{display:block;color:#e1b76c;font-size:28px}}small{{display:block;color:#a8b5bc}}table{{border-collapse:collapse;width:100%}}td,th{{text-align:left;padding:8px;border-bottom:1px solid #39424a}}.scroll{{overflow-x:auto}}@media(max-width:550px){{.metrics{{grid-template-columns:repeat(2,1fr)}}}}</style></head><body><main><small>WORK SIGNAL / NEXT</small><h1>Memory Lab</h1><p>{'模擬データ。' if report['mode']=='demo' else '一次情報の検知履歴。'} 関連性は分析上の手掛かりであり、事実の裏付けではありません。</p><div class="metrics">{''.join(f'<div class="metric"><small>{e(k)}</small><strong>{s[v]}</strong></div>' for k,v in [('新規','new'),('更新・根拠追加','changed'),('変化なし','unchanged'),('保留中','pending'),('関連候補','relationships'),('記憶件数','retained')])}</div><section class="scroll"><h2>Signal changes</h2><table><thead><tr><th>発信元</th><th>検知</th><th>変更</th><th>分析</th></tr></thead><tbody>{rows}</tbody></table></section><section><h2>Connections</h2><ul>{links or '<li>関連候補なし</li>'}</ul></section></main></body></html>"""
def main():
    p=argparse.ArgumentParser();p.add_argument("--report",type=Path,required=True);p.add_argument("--state",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();report=json.loads(a.report.read_text())
    state=json.loads(a.state.read_text()) if a.state.exists() else init(report["mode"])
    state,result=observe(report,state)
    atomic(a.out/"memory-report.json",json.dumps(result,ensure_ascii=False,indent=2))
    atomic(a.out/"memory.html",render(result))
    atomic(a.state,json.dumps(state,ensure_ascii=False,indent=2))
    print(json.dumps(result["summary"],ensure_ascii=False))
if __name__=="__main__":
    try:main()
    except (ValueError,KeyError,TypeError,OSError) as e:
        print("Memory stopped:",type(e).__name__,file=sys.stderr);sys.exit(1)
