"""Specific thematic leads across publishers, not claim corroboration or industry statistics."""
import argparse
import datetime as dt
import html
import json
import re
from pathlib import Path

import durable_memory as durable
import engine
import signal_memory as memory
from source_check import allowed

# Conjunctive patterns: bare "AI", "agent", "performance", and "cloud" are insufficient.
# A match requires both halves in the title, not feed advertising text.
THEMES = {
    "agent_runtime": ("エージェントの実行基盤",
        r"\b(?:ai agents?|agents?|agentic)\b",
        r"\b(?:sdk|runtime|harness|sandbox|orchestrat\w*|durable execution|session)\b",
        "長時間実行・状態管理・障害復旧の選択肢が広がるか",
        "対応環境、実行制限、復旧方法、既存構成との互換性"),
    "agent_scheduling": ("自動化・定時実行",
        r"\b(?:agents?|copilot|automation\w*|workflow\w*|actions)\b",
        r"\b(?:cron|schedul\w*|trigger\w*|recurring|background jobs?)\b",
        "常駐サーバーなしで定時処理を運用できるか",
        "実行保証、遅延、失敗時の再試行、無料枠"),
    "inference_efficiency": ("AI推論の効率化",
        r"\b(?:inference|llm|language models?|ai models?|tokens?|gpu)\b",
        r"\b(?:cost|pricing|latency|throughput|quantiz\w*|batching|efficien\w*|memory|faster|cache|caching)\b",
        "同じ品質を維持したまま推論費用や遅延を抑えられるか",
        "モデル・品質・入力長・ハードウェア・比較条件"),
    "security_monitoring": ("監視・セキュリティ検知",
        r"\b(?:security|vulnerabilit\w*|secret\w*|public monitoring|threat\w*|cve)\b",
        r"\b(?:alert\w*|monitor\w*|detect\w*|scan\w*|audit\w*)\b",
        "情報収集・公開基盤の異常を早期に検知できるか",
        "検知対象、誤検知、通知条件、権限、対応バージョン"),
    "runtime_efficiency": ("実行環境のリソース効率",
        r"\b(?:runtime|node\.js|workers?|containers?|serverless|wasm|webassembly)\b",
        r"\b(?:cpu|memory|latency|throughput|performance|efficien\w*|cold start|faster)\b",
        "小規模な実行環境で処理量を増やせるか",
        "実測値、ワークロード、制限値、コスト、互換性"),
    "edge_deployment": ("分散・エッジ実行環境",
        r"\b(?:edge|private cloud|on.premises?|data cent(?:er|re)s?|self.hosted)\b",
        r"\b(?:deploy\w*|runtime|workers?|platform|serverless|hosting)\b",
        "実行場所の選択肢が広がるか",
        "提供状況、地域、接続要件、データ保管、料金"),
}
WINDOW_DAYS = 7
MAX_CANDIDATES = 12

def matches(title, theme):
    _, a, b, _, _ = THEMES[theme]
    return bool(re.search(a,title,re.I) and re.search(b,title,re.I))

def thematic_report(report, baseline, now=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    mode=report.get("mode")
    if mode=="live":
        state,_=durable.transaction(baseline,report,now)
    elif mode=="demo":
        state,_=memory.observe(report,baseline,now)
    else:
        raise ValueError("unknown mode")
    observed=engine.timestamp(report["as_of"])
    candidates=report["candidates"]
    if len(candidates)>MAX_CANDIDATES: raise ValueError("candidate bound")
    sources=durable.sources()
    recent=observed-dt.timedelta(days=WINDOW_DAYS)
    earlier=recent-dt.timedelta(days=WINDOW_DAYS)
    themes=[]
    unmatched=[]
    for c in candidates:
        if not any(matches(c["title"], key) for key in THEMES):
            unmatched.append(c["id"])
    for key,(label,_,__,question,check) in THEMES.items():
        current=[]
        for c in candidates:
            if not matches(c["title"],key): continue
            # Require a fresh page result for current checked status. A matched title
            # is still publisher-provided evidence, not an independent observation.
            page=c.get("page_evidence",{})
            checked_at=engine.timestamp(page.get("checked_at",""))
            checked=(mode=="live" and page.get("status")=="PAGE_TITLE_AND_EXCERPT_MATCH"
                     and checked_at is not None and observed-dt.timedelta(minutes=10)<=checked_at<=now+dt.timedelta(minutes=10)
                     and allowed(page.get("url",""),sources[c["source"]])
                     and matches(page.get("page_title",""),key))
            current.append({"id":c["id"],"source":c["source"],"title":c["title"],
                            "url":c["url"] if mode=="live" else None,
                            "published":c["published"],"timestamp_basis":c.get("timestamp_basis","FEED_DATE"),"publisher_page_matched":bool(checked),
                            "new_to_memory":c["id"] not in baseline["entries"]})
        historical=[]
        for cid,r in state["entries"].items():
            first=engine.timestamp(r["first_seen"])
            if earlier<=first<=observed and matches(r["title"],key):
                historical.append((first,r["source"],cid))
        if not current and not historical: continue
        current_sources=sorted({r["source"] for r in current})
        checked_sources=sorted({r["source"] for r in current if r["publisher_page_matched"]})
        recent_records=[r for r in historical if r[0]>=recent]
        prior_records=[r for r in historical if r[0]<recent]
        if mode=="demo": level="DEMO_ONLY"
        elif len(checked_sources)>=2: level="MULTI_PUBLISHER_PAGE_MATCH"
        elif len(current_sources)>=2: level="MULTI_PUBLISHER_FEED_LEAD"
        elif len(current_sources)==1: level="SINGLE_PUBLISHER"
        else: level="HISTORY_ONLY"
        themes.append({"id":key,"label":label,"level":level,
                       "current_publishers":current_sources,"page_matched_publishers":checked_sources,
                       "current":sorted(current,key=lambda r:r["id"]),
                       "recent_first_seen":{"count":len(recent_records),"publishers":sorted({r[1] for r in recent_records})},
                       "prior_first_seen":{"count":len(prior_records),"publishers":sorted({r[1] for r in prior_records})},
                       "question":question,"counter_checks":check,"corroborated":False})
    ranks={"MULTI_PUBLISHER_PAGE_MATCH":0,"MULTI_PUBLISHER_FEED_LEAD":1,"SINGLE_PUBLISHER":2,"HISTORY_ONLY":3,"DEMO_ONLY":4}
    themes.sort(key=lambda x:(ranks[x["level"]],-len(x["current_publishers"]),x["id"]))
    return {"schema":1,"mode":mode,"as_of":report["as_of"],
            "summary":{"themes":len(themes),"cross_publisher_page_matches":sum(t["level"]=="MULTI_PUBLISHER_PAGE_MATCH" for t in themes),
                       "cross_publisher_feed_leads":sum(t["level"]=="MULTI_PUBLISHER_FEED_LEAD" for t in themes),
                       "single_publisher":sum(t["level"]=="SINGLE_PUBLISHER" for t in themes),
                       "unmatched_candidates":len(unmatched),"AI_calls":0,"published":0},
            "window_days":WINDOW_DAYS,"themes":themes,"unmatched_ids":unmatched,
            "limitations":["Counts are unique URLs first observed in the bounded lab, classified with their latest retained title; not total industry activity.",
                           "Verified publisher-page metadata is not independent fact verification. Multiple publishers may share the same upstream event.",
                           "No acceleration or causal conclusion is inferred from these counts. Feed coverage and sampling are incomplete."]}

def render(report):
    e=lambda x:html.escape(str(x),quote=True)
    names={"MULTI_PUBLISHER_PAGE_MATCH":"複数発信元・ページ照合済","MULTI_PUBLISHER_FEED_LEAD":"複数発信元・フィード候補",
           "SINGLE_PUBLISHER":"単一発信元","HISTORY_ONLY":"過去の観測のみ","DEMO_ONLY":"模擬データ"}
    sections=[]
    for t in report["themes"]:
        items=[]
        for c in t["current"]:
            title=e(c["title"])
            link=f'<a href="{e(c["url"])}" rel="noopener noreferrer">{title}</a>' if c["url"] else title
            status="ページ照合済" if c["publisher_page_matched"] else "フィード候補"
            items.append(f'<li><small>{e(c["source"])} · {status}</small>{link}</li>')
        sections.append(f'<article><small>{e(names[t["level"]])}</small><h2>{e(t["label"])}</h2><p>今回 {len(t["current"])}件 / {len(t["current_publishers"])}発信元</p><p>初回検知数：直近7日 {t["recent_first_seen"]["count"]}件 / その前7日 {t["prior_first_seen"]["count"]}件</p><ul>{"".join(items)}</ul><h3>検証したい問い</h3><p>{e(t["question"])}</p><h3>比較に必要な条件</h3><p>{e(t["counter_checks"])}</p></article>')
    s=report["summary"]
    notice="模擬データ。実際のニュースではありません。" if report["mode"]=="demo" else "今回の観測範囲内の候補です。事実の独立検証や市場全体の動向を示すものではありません。"
    return f"""<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'"><title>WORK SIGNAL / Connect</title><style>body{{margin:0;color:#e9edf0;background:#101419;font:15px/1.7 system-ui}}main{{max-width:980px;margin:auto;padding:24px}}h1{{font-size:clamp(36px,7vw,68px);letter-spacing:-.05em}}article{{border-top:1px solid #46515e;padding:18px 0}}small{{display:block;color:#d8b37c}}a{{color:#e7c38c}}li{{margin:12px 0}}h3{{font-size:14px;color:#a8b5bc}}.metrics{{display:grid;grid-template-columns:repeat(2,1fr);gap:12px;padding:16px 0}}.metric{{padding:12px;background:#1a2027}}strong{{display:block;font-size:28px}}</style></head><body><main><small>WORK SIGNAL / NEXT</small><h1>Connect</h1><p>{e(notice)}</p><div class="metrics"><div class="metric">複数発信元・ページ照合済<strong>{s["cross_publisher_page_matches"]}</strong></div><div class="metric">単一発信元候補<strong>{s["single_publisher"]}</strong></div></div><p>検知数はこのシステムの限定的な観測件数です。増減だけで加速・減速を推定しません。</p>{"".join(sections) or "<p>条件を満たすテーマなし。</p>"}</main></body></html>"""

def main():
    p=argparse.ArgumentParser();p.add_argument("--report",type=Path,required=True);p.add_argument("--baseline",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();r=thematic_report(durable.read(a.report),durable.read(a.baseline))
    engine.atomic(a.out/"connect.json",json.dumps(r,ensure_ascii=False,indent=2))
    engine.atomic(a.out/"connect.html",render(r))
    print("Connect:",json.dumps(r["summary"],ensure_ascii=False))
if __name__=="__main__":
    main()
