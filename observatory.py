"""Probationary official publisher feeds. No writes to durable state, no AI."""
import argparse
import datetime as dt
import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request,build_opener
import xml.etree.ElementTree as ET

import engine

ROOT=Path(__file__).resolve().parent
MAX_FEEDS=5
MAX_BYTES=8_000_000
MAX_ENTRIES=40
MAX_CANDIDATES_PER_SOURCE=2
TIMEOUT=8

def registry():
    sources=json.loads((ROOT/"observatory_sources.json").read_text())
    if not 1<=len(sources)<=MAX_FEEDS or len({s["name"] for s in sources})!=len(sources):
        raise ValueError("registry size or duplicate")
    for s in sources:
        if not engine.valid_url(s["feed"],[s["host"]]) or s["kind"] not in {"rss","release_atom"}:
            raise ValueError("invalid feed")
        re.compile(s["article_pattern"])
    return sources

def article_url(url,source):
    if not isinstance(url,str) or not engine.valid_url(url,[source["host"]]):return False
    p=urlsplit(url)
    if p.query or p.fragment or "%" in p.path or any(x in {".",".."} for x in p.path.split("/")):
        return False
    return bool(re.fullmatch(source["article_pattern"],p.path))

def fetch(source):
    if not engine.valid_url(source["feed"],[source["host"]]):raise ValueError("feed outside allowlist")
    req=Request(source["feed"],headers={"User-Agent":"WORK-SIGNAL-Observatory/0.7 (RSS reader)","Accept":"application/rss+xml,application/atom+xml,application/xml,text/xml"})
    with build_opener(engine.NoRedirect()).open(req,timeout=TIMEOUT) as r:
        if r.getcode()!=200:raise ValueError("not 200")
        data=r.read(MAX_BYTES+1)
    if len(data)>MAX_BYTES:raise ValueError("feed size cap")
    return data

def parse(data,s,now):
    # Reject DTD/entity and alternate encodings with NUL before XML parsing.
    if len(data)>MAX_BYTES or b"\x00" in data or re.search(br"<!\s*(DOCTYPE|ENTITY)",data,re.I):
        raise ValueError("unsafe XML")
    root=ET.fromstring(data)
    if s["kind"]=="rss" and root.tag=="rss":
        nodes=root.findall("./channel/item")
    elif s["kind"]=="release_atom" and root.tag=="{http://www.w3.org/2005/Atom}feed":
        nodes=root.findall("{*}entry")
    else:raise ValueError("unexpected feed format")
    items=[];approved=0;unstable=0;dated=0
    for n in nodes[:MAX_ENTRIES]:
        def value(*names):
            for name in names:
                x=n.find("{*}"+name)
                if x is not None and x.text:return x.text
            return ""
        link=value("link")
        if not link:
            for el in n.findall("{*}link"):
                if el.get("rel","alternate")=="alternate" and el.get("href"):
                    link=el.get("href");break
        if not link and s["kind"]=="rss":
            guid=n.find("guid")
            if guid is not None and guid.get("isPermaLink","").lower()=="true":link=guid.text or ""
        # For release channels, count unstable versions separately. Google nightlies
        # and previews may dominate Atom; don't treat them as stable product launches.
        if s["kind"]=="release_atom" and engine.valid_url(link,[s["host"]]):
            tag=urlsplit(link).path.rsplit("/",1)[-1]
            if re.search(r"(?:^|[-_.])(?:nightly|preview|alpha|beta|rc|pre)(?:[-_.0-9]|$)",tag,re.I):
                if urlsplit(link).path.startswith(urlsplit(s["feed"]).path.removesuffix(".atom")+"/tag/"):
                    unstable+=1
                continue
        if not article_url(link,s):continue
        title=engine.clean(value("title"),240)
        if not title:continue
        approved+=1
        published=value("pubDate","published")
        basis="PUBLISHED" if published else "UPDATED"
        date=engine.timestamp(published or value("updated"))
        if not date or date>now+dt.timedelta(minutes=10):continue
        dated+=1
        if now-date>dt.timedelta(days=14):continue
        desc=engine.clean(value("description","summary","content"),1600)
        items.append({"source":s["name"],"category":s["category"],"url":engine.canonical(link),
                      "title":title,"published":date.isoformat(),"timestamp_basis":basis,
                      "description":desc})
    if not nodes:raise ValueError("empty feed; cannot establish source health")
    if not dated and not unstable:raise ValueError("no dated allowlisted records")
    if not dated and approved:raise ValueError("dated record validation failed")
    return items,{"sampled":min(len(nodes),MAX_ENTRIES),"approved_dated":dated,
                  "unstable_skipped":unstable,"recent":len(items)}

def scan(now=None,transport=None,sources=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    sources=registry() if sources is None else sources
    checks=[];candidates=[]
    for s in sources:
        check={"source":s["name"],"channel":s["channel"],"feed":s["feed"],"lane":"PROBATION"}
        try:
            data=(transport or fetch)(s)
            items,counts=parse(data,s,now)
            cs=engine.evaluate(items,now,set())[:MAX_CANDIDATES_PER_SOURCE]
            for c in cs:
                c["editorial_status"]="SOURCE_TRIAL_REVIEW_ONLY"
                c["source_channel"]=s["channel"]
                c["page_evidence"]={"status":"NOT_CHECKED_SOURCE_TRIAL"}
            candidates.extend(cs)
            check.update(counts,state="OK",candidates=len(cs))
        except (ValueError,TypeError,OSError,ET.ParseError) as exc:
            check.update(state="HOLD",error=type(exc).__name__,candidates=0)
        checks.append(check)
    return {"schema":1,"mode":"source_trial","as_of":now.isoformat(),"checks":checks,"candidates":candidates,
            "summary":{"configured":len(checks),"healthy":sum(x["state"]=="OK" for x in checks),
                       "held":sum(x["state"]=="HOLD" for x in checks),"candidates":len(candidates),
                       "AI_calls":0,"published":0,"durable_writes":0},
            "note":"Raw acquisition records do not directly enter memory, trend counts, or editor; admission occurs separately. Release update timestamps are not necessarily release publication times."}

def render(r):
    e=lambda x:html.escape(str(x),quote=True)
    rows="".join(f'<tr><td>{e(x["source"])}<small>{e(x["channel"])}</small></td><td>{e(x["state"])}</td><td>{x.get("recent","—")}</td><td>{x["candidates"]}</td></tr>' for x in r["checks"])
    cs="".join(f'<li><small>{e(c["source"])} · {e(c["timestamp_basis"])}</small><a href="{e(c["url"])}" rel="noopener noreferrer">{e(c["title"])}</a></li>' for c in r["candidates"])
    s=r["summary"]
    return f"""<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'"><title>WORK SIGNAL / Observatory</title><style>body{{background:#101419;color:#e9edf0;margin:0;font:15px/1.65 system-ui}}main{{max-width:980px;margin:auto;padding:24px}}h1{{font-size:clamp(36px,7vw,68px);letter-spacing:-.05em}}small{{display:block;color:#a8b5bc}}a{{color:#e7c38c}}table{{width:100%;border-collapse:collapse}}td,th{{text-align:left;border-bottom:1px solid #46515e;padding:12px}}li{{margin:12px 0}}section{{overflow-x:auto}}strong{{color:#e7c38c;font-size:24px}}</style></head><body><main><small>WORK SIGNAL / NEXT</small><h1>Observatory</h1><p>追加情報源の接続・取得結果。統合前の記録です。正式採用状況は統合レポートで確認してください。</p><p><strong>{s["healthy"]}/{s["configured"]}</strong> 接続正常 · {s["held"]} 保留 · {s["candidates"]} 検証候補</p><section><table><thead><tr><th>発信元</th><th>状態</th><th>直近14日</th><th>候補</th></tr></thead><tbody>{rows}</tbody></table></section><h2>Review queue</h2><ul>{cs or "<li>候補なし</li>"}</ul><small>リリースの更新日時は公開日時と一致しない場合があります。発信元確認のみで、記事の内容は未検証です。</small></main></body></html>"""

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    result=scan()
    engine.atomic(a.out/"observatory.json",json.dumps(result,ensure_ascii=False,indent=2))
    engine.atomic(a.out/"observatory.html",render(result))
    print("Observatory:",json.dumps(result["summary"],ensure_ascii=False))
    for check in result["checks"]:print("Source trial:",json.dumps(check,ensure_ascii=False))
if __name__=="__main__":main()
