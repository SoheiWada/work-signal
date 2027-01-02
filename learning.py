"""Frozen daily observation samples. No model training, AI calls or publishing."""
import argparse
import datetime as dt
import json
import re
from pathlib import Path
import durable_memory as durable
import engine
import signal_memory as memory
import signal_score as score
import trend_history as trend

KEEP=35
def fingerprint():
    return memory.stable({"trend":trend.fingerprint(),"basis":"first-complete-sample-title-novelty-v1"})
def init():
    return {"schema":1,"configuration":fingerprint(),"days":{}}
def full(report):
    return report["status"]=="OK" and report.get("coverage",{}).get("dropped_by_cap")==0

def validate(journal,day):
    registry=durable.sources()
    if (not isinstance(journal,dict) or set(journal)!={"schema","configuration","days"}
        or journal["schema"]!=1 or journal["configuration"]!=fingerprint()
        or not isinstance(journal["days"],dict) or len(journal["days"])>KEEP):
        raise ValueError("learning ledger missing or incompatible")
    seen=set()
    for k,v in journal["days"].items():
        date=dt.date.fromisoformat(k)
        if date.isoformat()!=k or date>day or not isinstance(v,dict) or set(v)!={"as_of","complete","sources","novel"} or type(v["complete"]) is not bool:
            raise ValueError("invalid learning day")
        observed=engine.timestamp(v["as_of"])
        if not observed or observed.astimezone(trend.JST).date()!=date:raise ValueError("invalid learning timestamp")
        sources=v["sources"]
        if not isinstance(sources,dict) or set(sources)!=set(registry) or any(x not in {"OK","HOLD","ERROR"} for x in sources.values()):
            raise ValueError("invalid source coverage")
        if v["complete"] and any(x!="OK" for x in sources.values()):
            raise ValueError("invalid full sample")
        novel=v["novel"]
        if not isinstance(novel,dict) or len(novel)>memory.MAX_REPORT_CANDIDATES or (not v["complete"] and novel):
            raise ValueError("invalid novelty sample")
        for cid,r in novel.items():
            if not re.fullmatch(r"[a-f0-9]{20}",cid) or cid in seen or not isinstance(r,dict) or set(r)!={"source","themes"} or r["source"] not in registry:
                raise ValueError("invalid or repeated sample ID")
            themes=r["themes"]
            if not isinstance(themes,list) or any(t not in score.THEMES for t in themes) or themes!=sorted(set(themes)):
                raise ValueError("invalid theme sample")
            seen.add(cid)

def summarize(journal,day):
    prior=[(day-dt.timedelta(days=i)).isoformat() for i in range(14,0,-1)]
    rows=[journal["days"].get(k) for k in prior]
    n=sum(bool(r and r["complete"]) for r in rows)
    themes=[]
    for key in score.THEMES:
        counts=[];publishers=[]
        for window in (rows[:7],rows[7:]):
            selected=[v for r in window if r and r["complete"] for v in r["novel"].values() if key in v["themes"]]
            counts.append(len(selected));publishers.append(len({v["source"] for v in selected}))
        if not any(counts):continue
        status="INSUFFICIENT_COVERAGE" if n<14 else "SAMPLED_INCREASE" if counts[1]>=3 and counts[1]-counts[0]>=2 and publishers[1]>=2 else "SAMPLED_DECREASE" if counts[0]>=3 and counts[0]-counts[1]>=2 and publishers[0]>=2 else "NO_THRESHOLD_CROSSED"
        themes.append({"theme":key,"earlier_unique":counts[0],"recent_unique":counts[1],"earlier_publishers":publishers[0],"recent_publishers":publishers[1],"status":status})
    source_health={s:{"responded":sum(bool(r and r["sources"][s]=="OK") for r in rows),
                      "observed_days":sum(r is not None for r in rows)} for s in durable.sources()}
    today=journal["days"][day.isoformat()]
    return {"schema":1,"as_of":today["as_of"],"timezone":"Asia/Tokyo","complete_prior_days":n,
            "missing_prior_days":sum(r is None for r in rows),"partial_prior_days":sum(bool(r and not r["complete"]) for r in rows),
            "today_frozen":today["complete"],"today_novel":len(today["novel"]),"sources":source_health,"themes":themes,
            "AI_calls":0,"published":0,
            "note":"First complete bounded sample per JST day only. Titles classified once, no backfill. Missing days are not zeros. Not sector adoption, independent corroboration or model training."}

def update(journal,report,baseline,now=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    state,_=durable.transaction(baseline,report,now)
    observed=engine.timestamp(report["as_of"])
    day=observed.astimezone(trend.JST).date();key=day.isoformat()
    validate(journal,day)
    history=json.loads(json.dumps(journal))
    existing=history["days"].get(key)
    if existing and engine.timestamp(existing["as_of"])>observed:raise ValueError("learning clock rollback")
    # Freeze the first complete daily sample. Later runs never reclassify history.
    if not existing or not existing["complete"]:
        complete=full(report)
        novel={}
        if complete:
            for c in report["candidates"]:
                r=state["entries"][c["id"]]
                if engine.timestamp(r["first_seen"]).astimezone(trend.JST).date()==day:
                    novel[c["id"]]={"source":c["source"],"themes":sorted(score.themes(c["title"]))}
        history["days"][key]={"as_of":observed.isoformat(),"complete":complete,
                              "sources":{s["source"]:s["state"] for s in report["sources"]},"novel":novel}
    cutoff=day-dt.timedelta(days=KEEP-1)
    history["days"]={k:v for k,v in history["days"].items() if dt.date.fromisoformat(k)>=cutoff}
    validate(history,day)
    return history,summarize(history,day)

def main():
    p=argparse.ArgumentParser();p.add_argument("--report",type=Path,required=True);p.add_argument("--baseline",type=Path,required=True);p.add_argument("--history",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--expected",type=Path)
    a=p.parse_args()
    history,result=update(durable.read(a.history),durable.read(a.report),durable.read(a.baseline))
    if a.expected and history!=durable.read(a.expected):raise ValueError("recomputed learning ledger differs")
    engine.atomic(a.out/"learning-history.json",json.dumps(history,ensure_ascii=False,sort_keys=True,indent=2)+"\n")
    engine.atomic(a.out/"learning.json",json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    print("Learning:",json.dumps({k:v for k,v in result.items() if k not in {"sources","themes","note"}},ensure_ascii=False))
if __name__=="__main__":main()
