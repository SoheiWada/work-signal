"""Transparent review priority, not predicted significance or factual confidence."""
import argparse
import datetime as dt
import html
import json
import re
from pathlib import Path
import connect
import durable_memory as durable
import engine
import signal_memory as memory
from source_check import allowed

# Additional narrow themes. Match title or a fresh, checked excerpt independently;
# never synthesize a theme by joining disconnected text fields.
THEMES=dict(connect.THEMES,model_security=(
    "AIモデルとサイバーセキュリティ",r"\b(?:ai models?|models?|gpt|claude|gemini|llm)\b",
    r"\b(?:cyber\w*|security|vulnerabilit\w*|threat\w*)\b",
    "防御用途の評価手順に変化があるか","対象用途、測定条件、制限、独立評価"),
    world_model=("世界モデル・シミュレーション",
    r"\b(?:world models?|virtual worlds?|animating worlds|simulation|simulat\w*)\b",
    r"\b(?:model\w*|generat\w*|interactive|animation|video|render\w*)\b",
    "生成やシミュレーションの実用範囲は広がるか","評価条件、制御性、計算資源、提供範囲"))
OPERATIONAL=re.compile(r"\b(?:cost|pricing|latency|throughput|cpu|memory|runtime|security|cyber\w*|sandbox|deploy\w*|cron|schedul\w*|monitor\w*|alert\w*|workflow\w*)\b",re.I)

def themes(text):
    return {key for key,(_,a,b,__,___) in THEMES.items() if re.search(a,text,re.I) and re.search(b,text,re.I)}

def page_ready(c,report,now):
    if report["mode"]!="live":return False
    page=c.get("page_evidence",{})
    checked=engine.timestamp(page.get("checked_at",""))
    observed=engine.timestamp(report["as_of"])
    return (page.get("status")=="PAGE_TITLE_AND_EXCERPT_MATCH" and checked is not None
            and observed-dt.timedelta(minutes=10)<=checked<=now+dt.timedelta(minutes=10)
            and now-checked<=dt.timedelta(hours=24)
            and allowed(page.get("url",""),durable.sources()[c["source"]]))

def rank(report,baseline,now=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    if report["mode"]=="live":state,events=durable.transaction(baseline,report,now)
    else:state,events=memory.observe(report,baseline,now)
    event_by_id={e["id"]:e for e in events["events"]}
    prepared=[]
    for c in report["candidates"]:
        checked=page_ready(c,report,now)
        title_themes=themes(c["title"])
        excerpt=c.get("page_evidence",{}).get("excerpt","") if checked else ""
        excerpt_themes=themes(excerpt)
        prepared.append((c,checked,title_themes,excerpt_themes,excerpt))
    items=[]
    for c,checked,title_themes,excerpt_themes,excerpt in prepared:
        current=title_themes|excerpt_themes
        checked_peers=set();lead_peers=set()
        for other,ready,ot,oe,_ in prepared:
            if other["source"]==c["source"] or not current&(ot|oe):continue
            (checked_peers if ready and checked else lead_peers).add(other["source"])
        event=event_by_id[c["id"]]
        components={
            "specificity":30 if title_themes else 20 if excerpt_themes else 0,
            "source_evidence":30 if checked else 10,
            "operational_relevance":20 if OPERATIONAL.search(c["title"]) or OPERATIONAL.search(excerpt) else 0,
            "change":10 if event["event"]=="NEW" else 6 if event["event"]!="UNCHANGED" else 0,
            "publisher_breadth":10 if checked_peers else 5 if lead_peers else 0,
        }
        priority=sum(components.values())
        readiness="DEMO_ONLY" if report["mode"]=="demo" else "HOLD_PAGE" if not checked else "DRAFT_READY_ALREADY" if event["analysis_status"]=="DRAFT_READY" else "REVIEW_ELIGIBLE"
        items.append({"id":c["id"],"source":c["source"],"title":c["title"],"url":c["url"] if report["mode"]=="live" else None,
                      "score":priority,"components":components,"readiness":readiness,
                      "event":event["event"],"title_themes":sorted(title_themes),
                      "checked_excerpt_themes":sorted(excerpt_themes-title_themes),
                      "checked_peer_publishers":sorted(checked_peers),"lead_peer_publishers":sorted(lead_peers),
                      "corroborated":False})
    items.sort(key=lambda x:(x["readiness"] not in {"REVIEW_ELIGIBLE","DEMO_ONLY"},-x["score"],x["id"]))
    by_id={c["id"]:c for c in report["candidates"]}
    ranked=dict(report,candidates=[by_id[x["id"]] for x in items])
    return {"schema":1,"mode":report["mode"],"as_of":report["as_of"],"items":items,
            "summary":{"candidates":len(items),"eligible":sum(x["readiness"]=="REVIEW_ELIGIBLE" for x in items),
                       "held":sum(x["readiness"]=="HOLD_PAGE" for x in items),
                       "specific_themes":sum(bool(x["title_themes"] or x["checked_excerpt_themes"]) for x in items),
                       "cross_publisher_leads":sum(bool(x["checked_peer_publishers"] or x["lead_peer_publishers"]) for x in items),"AI_calls":0,"published":0},
            "note":"Heuristic editorial review priority, not factual confidence, market impact, or prediction. Same-publisher repetition does not increase breadth."},ranked,state

def render(result,trend=None):
    e=lambda x:html.escape(str(x),quote=True)
    labels={"specificity":"具体性","source_evidence":"ページ照合","operational_relevance":"運用への関連","change":"変化","publisher_breadth":"複数発信元"}
    rows=[]
    for x in result["items"]:
        name=e(x["title"]);title=f'<a href="{e(x["url"])}" rel="noopener noreferrer">{name}</a>' if x["url"] else name
        comp=" / ".join(f'{labels[k]} {v}' for k,v in x["components"].items())
        theme="・".join(THEMES[t][0] for t in sorted(set(x["title_themes"]+x["checked_excerpt_themes"]))) or "詳細分類なし"
        rows.append(f'<article><small>{e(x["source"])} · {e(x["readiness"])}</small><h2>{title}</h2><p><strong>{x["score"]}</strong> /100 · {e(theme)}</p><p>{e(comp)}</p></article>')
    timeline=""
    if trend:
        timeline=f'<section><h2>Trend observation</h2><p>比較可能な過去14日間：{trend["complete_days"]}/14日</p><p>{e(trend["status"])}</p><p>観測サンプルの増減であり、市場全体の変化ではありません。</p></section>'
    return f"""<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'"><title>WORK SIGNAL / Priority</title><style>body{{margin:0;background:#101419;color:#e9edf0;font:15px/1.7 system-ui}}main{{max-width:940px;margin:auto;padding:24px}}h1{{font-size:clamp(36px,7vw,68px);letter-spacing:-.05em}}article,section{{border-top:1px solid #46515e;padding:14px 0}}small{{color:#a8b5bc}}a,strong{{color:#e7c38c}}strong{{font-size:30px}}</style></head><body><main><small>WORK SIGNAL / NEXT</small><h1>Signal priority</h1><p>編集上の優先順位を示す試験スコア。事実の信頼度や将来の影響の確率ではありません。</p>{timeline}{"".join(rows) or "<p>候補なし</p>"}</main></body></html>"""
