"""WORK SIGNAL / Next: bounded, dependency-free candidate pipeline."""
import argparse, datetime as dt, email.utils, hashlib, html, json, re, sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

ROOT = Path(__file__).resolve().parent
MAX_BYTES = 8_000_000
MAX_ENTRIES = 30
MAX_CANDIDATES = 12
TOPICS = {
    "AI": r"\b(ai|agent|model|inference|llm|gemma|mcp)\b",
    "SECURITY": r"\b(security|vulnerability|cve|patch|auth|encryption)\b",
    "INFRASTRUCTURE": r"\b(worker|workers|cloud|runtime|node\.js|database|serverless|deploy|container|actions)\b",
    "EFFICIENCY": r"\b(free|pricing|latency|performance|cost|memory|cpu|faster)\b",
}
IMPACT = {
    "AI": "実行コスト・モデル品質・自動化範囲への影響を検証する。",
    "SECURITY": "影響範囲・修正済みバージョン・移行要否を確認する。",
    "INFRASTRUCTURE": "既存構成からの移行条件・無料枠・運用負荷を確認する。",
    "EFFICIENCY": "計測条件・従来比・実運用での費用を確認する。",
}
class Plain(HTMLParser):
    def __init__(self): super().__init__(convert_charrefs=True); self.parts=[]
    def handle_data(self,data): self.parts.append(data)
def clean(s, n=1600):
    p=Plain(); p.feed(s or ""); return re.sub(r"\s+"," "," ".join(p.parts)).strip()[:n]
def valid_url(url, hosts):
    try:
        p=urlsplit(url)
        return p.scheme=="https" and p.hostname in hosts and p.port in (None,443) and not p.username and not p.password
    except ValueError: return False
def canonical(url):
    p=urlsplit(url)
    return urlunsplit((p.scheme,p.netloc.lower(),p.path.rstrip("/") or "/",urlencode(sorted((k,v) for k,v in parse_qsl(p.query) if not k.lower().startswith("utm_") and k not in {"ref","fbclid","gclid"})),""))
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*a,**k): return None
def download(source):
    url=source["feed"]
    if not valid_url(url,source["hosts"]): raise ValueError("unapproved feed")
    with build_opener(NoRedirect()).open(Request(url,headers={"User-Agent":"WORK-SIGNAL-Next/0.1 (RSS reader)","Accept":"application/rss+xml,application/atom+xml,application/xml,text/xml"}),timeout=12) as res:
        data=res.read(MAX_BYTES+1)
    if len(data)>MAX_BYTES: raise ValueError("feed too large")
    return data
def timestamp(s):
    try:
        d=dt.datetime.fromisoformat(s.replace("Z","+00:00"))
    except (ValueError,AttributeError):
        try: d=email.utils.parsedate_to_datetime(s)
        except (ValueError,TypeError,OverflowError): return None
    if d.tzinfo is None: return None
    return d.astimezone(dt.timezone.utc)
def parse(data,source,now):
    if len(data)>MAX_BYTES or re.search(br"<!\s*(DOCTYPE|ENTITY)",data,re.I): raise ValueError("unsafe XML")
    root=ET.fromstring(data)
    nodes=root.findall("./channel/item") or root.findall("{*}entry")
    out=[]
    for node in nodes[:MAX_ENTRIES]:
        def val(*names):
            for name in names:
                x=node.find("{*}"+name)
                if x is not None and x.text: return x.text
            return ""
        link=val("link")
        if not link:
            for element in node.findall("{*}link"):
                if element.get("rel","alternate")=="alternate":
                    link=element.get("href",""); break
        title=clean(val("title"),240)
        published=timestamp(val("pubDate","published","updated"))
        if not title or not published or not valid_url(link,source["hosts"]): continue
        if published>now+dt.timedelta(minutes=10) or now-published>dt.timedelta(days=14): continue
        description=clean(val("description","summary","content"),1600)
        out.append({"source":source["name"],"category":source["category"],"url":canonical(link),"title":title,"published":published.isoformat(),"description":description})
    return out
def evaluate(items,now,seen):
    candidates=[]; urls=set(); titles=set()
    for item in sorted(items,key=lambda x:x["published"],reverse=True):
        url=item["url"]; key=hashlib.sha256(url.encode()).hexdigest()[:20]
        title=(item["source"],re.sub(r"[^\w]","",item["title"].casefold()))
        if key in seen or url in urls or title in titles: continue
        urls.add(url); titles.add(title)
        topics=[k for k,v in TOPICS.items() if re.search(v,item["title"]+" "+item["description"],re.I)]
        if not topics: continue
        age=(now-timestamp(item["published"])).total_seconds()/3600
        score=min(100,35+12*len(topics)+(15 if age<=48 else 5)+(10 if item["description"] else 0))
        if score<60: continue
        candidates.append({k:v for k,v in item.items() if k!="description"} | {
            "id":key,"score":score,"topics":topics,"type":"DEEP DIVE candidate" if score>=85 else "DAILY SIGNAL candidate",
            "evidence_excerpt":" ".join(item["description"].split()[:12])[:120],
            "evidence_status":"PRIMARY_FEED_ONLY","editorial_status":"REVIEW_REQUIRED",
            "questions":[IMPACT[t] for t in topics],"evidence":[{"id":"E1","url":url,"source":item["source"],"kind":"publisher feed metadata"}]})
    return sorted(candidates,key=lambda x:(x["score"],x["published"]),reverse=True)[:MAX_CANDIDATES]
def atomic(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+".tmp"); tmp.write_text(data,encoding="utf-8"); tmp.replace(path)
def build(mode,out,state=None,now=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    sources=json.loads((ROOT/"sources.json").read_text())
    seen=set()
    if state and state.exists(): seen=set(json.loads(state.read_text())["seen"])
    items=[]; statuses=[]
    for source in sources:
        try:
            data=(fixture(source,now) if mode=="demo" else download(source))
            parsed=parse(data,source,now); items.extend(parsed)
            statuses.append({"source":source["name"],"state":"OK","items":len(parsed)})
        except Exception as e:
            statuses.append({"source":source["name"],"state":"ERROR","error":type(e).__name__,"items":0})
    candidates=evaluate(items,now,seen)
    report={"schema":1,"mode":mode,"as_of":now.isoformat(),"AI_calls":0,"published":0,"sources":statuses,"candidates":candidates,"status":"OK" if all(s["state"]=="OK" for s in statuses) else "DEGRADED"}
    if mode=="live" and not any(s["state"]=="OK" for s in statuses):
        # Do not erase the last good output when all sources are unavailable.
        atomic(out/"failure.json",json.dumps(report,ensure_ascii=False,indent=2)); return report
    atomic(out/"report.json",json.dumps(report,ensure_ascii=False,indent=2))
    atomic(out/"index.html",render(report))
    if state and mode=="live":
        atomic(state,json.dumps({"seen":sorted(seen|{c["id"] for c in candidates})}))
    return report
def fixture(source,now):
    # Synthetic, intentionally not real announcements. No outbound requests.
    titles={"Cloudflare":"Demo: AI workers runtime improves CPU performance","GitHub":"Demo: Actions security patch and free runtime","Node.js":"Demo: Runtime memory performance release"}
    url="https://"+source["hosts"][0]+"/__work_signal_demo__/sample"
    return ('<rss version="2.0"><channel><item><title>'+titles[source["name"]]+'</title><link>'+url+'</link><pubDate>'+email.utils.format_datetime(now)+'</pubDate><description>Mock AI security performance details.</description></item></channel></rss>').encode()
def render(report):
    e=lambda s:html.escape(str(s),quote=True)
    demo=report["mode"]=="demo"
    cards=[]
    for c in report["candidates"]:
        link='<span>模擬データ・リンクなし</span>' if demo else f'<a href="{e(c["url"])}" rel="noopener noreferrer">一次情報を確認 ↗</a>'
        questions="".join(f"<li>{e(q)}</li>" for q in c["questions"])
        cards.append(f'<article><div class="meta">{e(c["source"])} · {e(c["type"])} <b>{c["score"]}/100</b></div><h2>{e(c["title"])}</h2><p class="tag">{e(" / ".join(c["topics"]))}</p><p>検証課題</p><ul>{questions}</ul><div class="foot">{link}<span>要レビュー</span></div></article>')
    statuses="".join(f'<li>{e(s["source"])} <strong>{e(s["state"])} · {s["items"]}</strong></li>' for s in report["sources"])
    return f"""<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"><title>WORK SIGNAL / Intelligence Lab</title><style>
    *{{box-sizing:border-box}}body{{margin:0;background:#101419;color:#e9edf0;font:15px/1.65 system-ui,sans-serif}}main{{max-width:1100px;margin:auto;padding:36px 24px}}header{{border-bottom:1px solid #39424a;padding-bottom:32px}}.brand{{font-weight:800;letter-spacing:.18em;color:#d8a450}}h1{{font-size:clamp(34px,6vw,68px);line-height:1.05;letter-spacing:-.06em;margin:15px 0}}h2{{font-size:20px;line-height:1.35}}.sub,.meta,.foot,small{{color:#a8b5bc}}.notice{{background:#2b2418;border-left:3px solid #d8a450;padding:12px;margin:20px 0}}.metrics{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:24px 0}}.metric,article,aside{{background:#1a2027;border:1px solid #333e48;padding:18px}}.metric strong{{display:block;font-size:28px;color:#d8a450}}.layout{{display:grid;grid-template-columns:2fr 1fr;gap:20px}}article{{margin-bottom:12px}}.meta,.foot{{display:flex;justify-content:space-between;gap:12px;font-size:12px}}.tag,a{{color:#e1b76c}}aside ul{{list-style:none;padding:0}}aside li{{padding:8px 0;border-bottom:1px solid #333e48}}aside strong{{float:right}}@media(max-width:720px){{.layout{{grid-template-columns:1fr}}.metric{{padding:10px}}}}
    </style></head><body><main><header><div class="brand">WORK SIGNAL / NEXT</div><h1>Intelligence Lab</h1><div class="sub">Information is everywhere. Intelligence is not.</div></header><div class="notice">{'模擬データによる検証版。実際のニュースではありません。' if demo else '一次情報フィードから抽出した未検証の分析候補。公開記事ではありません。'}</div><section class="metrics"><div class="metric"><small>分析候補</small><strong>{len(report["candidates"])}</strong></div><div class="metric"><small>AI呼出</small><strong>{report["AI_calls"]}</strong></div><div class="metric"><small>公開</small><strong>0</strong></div></section><div class="layout"><section><h2>Signal queue</h2>{''.join(cards) or '<p>条件を満たす新規候補なし。</p>'}</section><aside><h2>Source health</h2><ul>{statuses}</ul><small>{e(report["as_of"])} UTC<br>評価点は関連性の試験値。事実の正確さを保証しません。</small></aside></div></main></body></html>"""
def main():
    p=argparse.ArgumentParser(); p.add_argument("--mode",choices=["demo","live"],required=True); p.add_argument("--out",type=Path,default=Path("dist")); p.add_argument("--state",type=Path)
    a=p.parse_args(); r=build(a.mode,a.out,a.state)
    print(json.dumps({k:v for k,v in r.items() if k!="candidates"},ensure_ascii=False)); print("Candidates:",len(r["candidates"]))
    return 1 if a.mode=="live" and not any(s["state"]=="OK" for s in r["sources"]) else 0
if __name__=="__main__": sys.exit(main())
