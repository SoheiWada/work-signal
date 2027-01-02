"""Fail-closed transaction boundary for the isolated public lab memory branch."""
import argparse
import datetime as dt
import json
import re
from pathlib import Path
import engine
import signal_memory as memory
from source_check import allowed

MAX_BYTES=2_000_000
FIELDS={"id","source","url","title","topics","feed_version","page_version","first_seen","last_seen","status"}
HEX=re.compile(r"[0-9a-f]{64}")

def read(path):
    if not path.is_file() or path.is_symlink() or path.stat().st_size>MAX_BYTES:
        raise ValueError("missing or oversized snapshot; never initialize implicitly")
    return json.loads(path.read_text(encoding="utf-8"))

def sources():
    return {s["name"]:s for s in json.loads((engine.ROOT/"sources.json").read_text())}

def validate(state,now):
    memory.validate_state(state,"live",now)
    if set(state)!={"schema","mode","last_observed","entries"}:
        raise ValueError("unexpected state field")
    last=engine.timestamp(state["last_observed"] or "")
    if not last and state["entries"]: raise ValueError("missing observation time")
    for cid,r in state["entries"].items():
        ready=r["status"]=="DRAFT_READY"
        if set(r)!=(FIELDS|({"draft_digest"} if ready else set())):
            raise ValueError("unexpected metadata field")
        if ready and not HEX.fullmatch(r["draft_digest"]): raise ValueError("invalid draft digest")
        if r["page_version"] is not None and not HEX.fullmatch(r["page_version"]):
            raise ValueError("invalid page fingerprint")
        if not isinstance(r["title"],str) or not 1<=len(r["title"])<=240 or any(ord(c)<32 for c in r["title"]):
            raise ValueError("invalid title")
        if not isinstance(r["url"],str) or len(r["url"])>2048:
            raise ValueError("invalid URL")
        memory.validate_candidate(dict(r,published=r["last_seen"]),sources())
        if not allowed(r["url"],sources()[r["source"]]): raise ValueError("unapproved public article path")
        first=engine.timestamp(r["first_seen"]);seen=engine.timestamp(r["last_seen"])
        if not first<=seen<=last: raise ValueError("invalid record chronology")

def health(report):
    if report.get("mode")!="live" or report.get("status")!="OK" or report.get("AI_calls")!=0 or report.get("published")!=0:
        raise ValueError("only complete, non-publishing live scans can persist")
    statuses=report["sources"]
    if len(statuses)!=len(sources()) or {s["source"] for s in statuses}!=set(sources()) or any(s["state"]!="OK" for s in statuses):
        raise ValueError("source coverage incomplete; keep previous snapshot")

def transaction(state,report,now=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    health(report);validate(state,now)
    updated,summary=memory.observe(report,state,now)
    validate(updated,now)
    return updated,summary

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--state",type=Path,required=True)
    p.add_argument("--report",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--expected",type=Path)
    a=p.parse_args()
    updated,summary=transaction(read(a.state),read(a.report))
    if a.expected and updated!=read(a.expected):
        raise ValueError("recomputed snapshot differs from read-only job")
    engine.atomic(a.out,json.dumps(updated,ensure_ascii=False,sort_keys=True,indent=2)+"\n")
    print(json.dumps(summary["summary"],ensure_ascii=False))
if __name__=="__main__":
    main()
