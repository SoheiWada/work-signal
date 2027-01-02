"""Bounded JST observation-day coverage; compare sampled windows, not market trends."""
import argparse
import datetime as dt
import json
from pathlib import Path
import engine
import durable_memory as durable
import signal_memory as memory
import signal_score as score
import source_registry

JST=dt.timezone(dt.timedelta(hours=9))
KEEP=35
def fingerprint():
    return memory.stable({"registry":source_registry.sources(),"themes":score.THEMES,"basis":"jst-first-observed-v1"})

def init():return {"schema":1,"configuration":fingerprint(),"days":{}}
def daykey(s):return dt.date.fromisoformat(s)
def validate(journal,day):
    if set(journal)!={"schema","configuration","days"} or journal["schema"]!=1 or journal["configuration"]!=fingerprint() or not isinstance(journal["days"],dict) or len(journal["days"])>KEEP:
        raise ValueError("history missing, invalid or configuration changed; explicit migration required")
    for k,v in journal["days"].items():
        if daykey(k)>day or set(v)!={"complete","last_observed"} or type(v["complete"]) is not bool:
            raise ValueError("invalid coverage day")
        t=engine.timestamp(v["last_observed"])
        if not t or t.astimezone(JST).date()!=daykey(k):raise ValueError("invalid coverage timestamp")

def update(journal,report,state,now=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    if report["mode"]!="live":raise ValueError("only live observations enter trend history")
    durable.health(report);durable.validate(state,now)
    observed=engine.timestamp(report["as_of"])
    if not observed or observed>now+dt.timedelta(minutes=10) or now-observed>dt.timedelta(hours=24) or state["last_observed"]!=observed.isoformat():
        raise ValueError("report and memory snapshot mismatch")
    day=observed.astimezone(JST).date()
    validate(journal,day)
    history=json.loads(json.dumps(journal))
    key=day.isoformat();previous=history["days"].get(key)
    if previous and engine.timestamp(previous["last_observed"])>observed:raise ValueError("coverage clock rollback")
    full=report["status"]=="OK" and report.get("coverage",{}).get("dropped_by_cap")==0
    history["days"][key]={"complete":bool(full or (previous and previous["complete"])),"last_observed":observed.isoformat()}
    cutoff=day-dt.timedelta(days=KEEP-1)
    history["days"]={k:v for k,v in history["days"].items() if daykey(k)>=cutoff}
    validate(history,day)
    earlier=day-dt.timedelta(days=14);middle=day-dt.timedelta(days=7)
    days=[(earlier+dt.timedelta(days=i)).isoformat() for i in range(14)]
    complete=sum(bool(history["days"].get(k,{}).get("complete")) for k in days)
    # First-observed dates are immutable. A URL is counted once, classified
    # by latest retained TITLE only, never by a newly attached excerpt.
    groups={key:[{},{}] for key in score.THEMES}
    for cid,r in state["entries"].items():
        first=engine.timestamp(r["first_seen"]).astimezone(JST).date()
        if not earlier<=first<day:continue
        index=0 if first<middle else 1
        for theme in score.themes(r["title"]):groups[theme][index][cid]=r["source"]
    out=[]
    for theme,(prior,recent) in groups.items():
        if not prior and not recent:continue
        count1,count2=len(prior),len(recent)
        breadth=len(set(recent.values()))
        flag="INSUFFICIENT_COVERAGE" if complete<14 else "OBSERVATION_INCREASE" if count2>=3 and count2-count1>=2 and breadth>=2 else "NO_INCREASE_SIGNAL"
        out.append({"theme":theme,"earlier_unique":count1,"recent_unique":count2,
                    "recent_publishers":breadth,"status":flag,"corroborated":False})
    return history,{"schema":1,"as_of":report["as_of"],"timezone":"Asia/Tokyo","complete_days":complete,
                    "status":"COMPARABLE_SAMPLED_WINDOWS" if complete==14 else "INSUFFICIENT_COVERAGE",
                    "today_complete":history["days"][key]["complete"],"themes":out,
                    "note":"Requires one fully responding source scan per day, without global candidate-cap omissions. Still bounded source samples, not continuous monitoring or industry statistics. Today excluded."}

def main():
    p=argparse.ArgumentParser();p.add_argument("--report",type=Path,required=True);p.add_argument("--baseline",type=Path,required=True);p.add_argument("--history",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--expected",type=Path)
    a=p.parse_args()
    r=durable.read(a.report);baseline=durable.read(a.baseline);journal=durable.read(a.history)
    ranking,ranked,state=score.rank(r,baseline)
    history,trend=update(journal,r,state)
    if a.expected and history!=durable.read(a.expected):raise ValueError("recomputed history differs")
    engine.atomic(a.out/"trend-history.json",json.dumps(history,ensure_ascii=False,sort_keys=True,indent=2)+"\n")
    engine.atomic(a.out/"trend.json",json.dumps(trend,ensure_ascii=False,indent=2))
    engine.atomic(a.out/"signal-score.json",json.dumps(ranking,ensure_ascii=False,indent=2))
    engine.atomic(a.out/"ranked.json",json.dumps(ranked,ensure_ascii=False,indent=2))
    engine.atomic(a.out/"signal-score.html",score.render(ranking,trend))
    print("Signal score:",json.dumps(ranking["summary"],ensure_ascii=False))
    print("Trend:",json.dumps({k:trend[k] for k in ("complete_days","status","today_complete")},ensure_ascii=False))
    print("Priority:",json.dumps([{"source":i["source"],"score":i["score"],"readiness":i["readiness"]} for i in ranking["items"]],ensure_ascii=False))
if __name__=="__main__":main()
