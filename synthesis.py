"""Combine core and admitted extension feeds; no live AI or publication."""
import argparse
import datetime as dt
import json
from pathlib import Path
import engine
import observatory
import source_registry
from source_check import allowed
from signal_memory import validate_candidate

MAX_TOTAL=12
CORE_RESERVE=6
EXTENSION_RESERVE=6

def combine(core,extension,now=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    if core.get("mode")!="live" or core.get("schema")!=1 or extension.get("mode")!="source_trial" or extension.get("schema")!=1:
        raise ValueError("unexpected report schema")
    for report in (core,extension):
        at=engine.timestamp(report["as_of"])
        if not at or now-at>dt.timedelta(minutes=30) or at>now+dt.timedelta(minutes=10):
            raise ValueError("stale acquisition")
    if core.get("AI_calls")!=0 or core.get("published")!=0 or any(extension["summary"].get(k)!=0 for k in ("AI_calls","published","durable_writes")):
        raise ValueError("non-observation input")
    registry=source_registry.sources()
    statuses=[dict(x,tier="CORE") for x in core["sources"]]+[
        {"source":x["source"],"tier":"EXTENSION","state":"OK" if x["state"]=="OK" else "HOLD","items":x.get("recent",0)}
        for x in extension["checks"]]
    by_name={x["source"]:x for x in statuses}
    if len(by_name)!=len(statuses) or set(by_name)!=set(registry):
        raise ValueError("coverage mismatch")
    for name,s in by_name.items():
        if s["tier"]!=registry[name]["tier"] or s["state"] not in {"OK","ERROR","HOLD"}:raise ValueError("invalid source status")
    core_ok=all(x["state"]=="OK" for x in statuses if x["tier"]=="CORE")
    if not core_ok:raise ValueError("required core acquisition incomplete; do not replace state")
    groups=[]
    ids=set()
    for tier,data in [("CORE",core),("EXTENSION",extension)]:
        valid=[]
        for c in data["candidates"]:
            source=registry.get(c["source"])
            if not source or source["tier"]!=tier or by_name[c["source"]]["state"]!="OK":
                raise ValueError("candidate from missing or wrong source")
            cid=validate_candidate(c,registry)
            if cid in ids or not allowed(c["url"],source):raise ValueError("duplicate or unapproved source URL")
            ids.add(cid)
            n=dict(c,editorial_status="REVIEW_REQUIRED",source_tier=tier)
            n.pop("page_evidence",None) # only a fresh integrated page check can qualify
            if tier=="EXTENSION" and n.get("timestamp_basis") not in {"PUBLISHED","UPDATED"}:raise ValueError("missing timestamp basis")
            valid.append(n)
        groups.append(sorted(valid,key=lambda x:(x["score"],x["published"]),reverse=True))
    a,b=groups
    chosen=a[:CORE_RESERVE]+b[:EXTENSION_RESERVE]
    remaining=sorted(a[CORE_RESERVE:]+b[EXTENSION_RESERVE:],key=lambda x:(x["score"],x["published"]),reverse=True)
    chosen+=remaining[:MAX_TOTAL-len(chosen)]
    result={"schema":1,"mode":"live","as_of":now.isoformat(),"AI_calls":0,"published":0,
            "status":"OK" if all(s["state"]=="OK" for s in statuses) else "PARTIAL",
            "sources":statuses,"candidates":chosen,
            "coverage":{"core":sum(x["state"]=="OK" and x["tier"]=="CORE" for x in statuses),
                        "extensions":sum(x["state"]=="OK" and x["tier"]=="EXTENSION" for x in statuses),
                        "core_candidates":sum(x["source_tier"]=="CORE" for x in chosen),
                        "extension_candidates":sum(x["source_tier"]=="EXTENSION" for x in chosen),
                        "dropped_by_cap":len(a)+len(b)-len(chosen)}}
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument("--core",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    trial=observatory.scan()
    engine.atomic(a.out/"observatory.json",json.dumps(trial,ensure_ascii=False,indent=2))
    engine.atomic(a.out/"observatory.html",observatory.render(trial))
    result=combine(json.loads(a.core.read_text()),trial)
    engine.atomic(a.out/"integrated.json",json.dumps(result,ensure_ascii=False,indent=2))
    engine.atomic(a.out/"index.html",engine.render(result))
    print("Synthesis:",json.dumps(result["coverage"],ensure_ascii=False),"status:",result["status"])
    print("Observatory:",json.dumps(trial["summary"],ensure_ascii=False))
if __name__=="__main__":main()
