"""Bounded primary-page inspection, no AI and no publication."""
import argparse
import datetime as dt
import hashlib
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, build_opener
from engine import NoRedirect, atomic, valid_url, timestamp

ROOT=Path(__file__).resolve().parent
MAX_PAGE_BYTES=2_000_000
MAX_PAGES=3
MAX_EXTENSION_PAGES=3
MAX_REDIRECTS=2
MAX_PARAGRAPHS=80
MAX_EXCERPT_WORDS=12
MAX_EXCERPT_CHARS=120
PREFIXES={"Cloudflare":("/changelog/post/",),"GitHub":("/changelog/",),"Node.js":("/en/blog/",)}
VOID={"area","base","br","col","embed","hr","img","input","link","meta","param","source","track","wbr"}
SKIP={"script","style","nav","footer","aside","form","svg","noscript","template","button"}
STOP={"the","and","for","with","from","now","more","adds","new","this","that","into","has","are","you","your","can"}

def norm(value): return re.sub(r"\s+"," ",value).strip()
def tokens(s): return set(re.findall(r"[a-z0-9]+",s.casefold()))-STOP
def allowed(url,source):
    if source.get("tier")=="EXTENSION":
        from observatory import article_url
        return article_url(url,source)
    if not valid_url(url,source["hosts"]): return False
    p=urlsplit(url)
    return (not p.query and not p.fragment and not "%" in p.path and
            ".." not in p.path.split("/") and
            any(p.path.startswith(pref) and len(p.path)>len(pref) for pref in PREFIXES.get(source["name"],())))

class ArticleParser(HTMLParser):
    def __init__(self,release=False):
        self.release=release
        super().__init__(convert_charrefs=True)
        self.stack=[];self.capture=None;self.parts=[];self.headings=[];self.paragraphs=[]
    def handle_starttag(self,tag,attrs):
        if tag in VOID: return
        self.stack.append(tag)
        if (tag=="h1" or (tag=="h2" and any(t in {"main","article"} for t in self.stack))) and not any(t in SKIP for t in self.stack):
            self.capture=tag;self.parts=[]
        elif (tag=="p" or (self.release and tag=="li")) and any(t in {"main","article"} for t in self.stack) and not any(t in SKIP for t in self.stack):
            self.capture=tag;self.parts=[]
    def handle_endtag(self,tag):
        if self.capture==tag:
            value=norm("".join(self.parts))
            if value:
                if tag in {"h1","h2"}: self.headings.append(value[:300])
                elif len(self.paragraphs)<MAX_PARAGRAPHS: self.paragraphs.append(value[:1800])
            self.capture=None;self.parts=[]
        if tag in self.stack:
            self.stack=self.stack[:len(self.stack)-1-self.stack[::-1].index(tag)]
    def handle_data(self,data):
        if self.capture and not any(t in SKIP for t in self.stack):
            self.parts.append(data)
    def handle_startendtag(self,tag,attrs):
        pass

def retrieve(url, source, transport=None):
    opener=transport or build_opener(NoRedirect()).open
    seen=set()
    for hop in range(MAX_REDIRECTS+1):
        if not allowed(url,source) or url in seen: raise ValueError("unapproved article path or redirect loop")
        seen.add(url)
        try:
            with opener(Request(url,headers={"User-Agent":"WORK-SIGNAL-Next/0.3 (publisher evidence check)","Accept":"text/html"}),timeout=12) as res:
                if res.getcode()!=200 or "text/html" not in res.headers.get("Content-Type","").lower():
                    raise ValueError("not an HTML article")
                data=res.read(MAX_PAGE_BYTES+1)
            if len(data)>MAX_PAGE_BYTES: raise ValueError("article exceeds byte cap")
            return url,data,hop
        except HTTPError as e:
            if e.code not in (301,302,303,307,308) or not e.headers.get("Location") or hop>=MAX_REDIRECTS:
                raise
            url=urljoin(url,e.headers["Location"])
    raise ValueError("redirect limit")

def excerpt(paragraphs,title,min_overlap=1):
    target=tokens(title)
    eligible=[p for p in paragraphs if 35<=len(p)<=1800 and not re.search(r"subscribe|cookie|privacy policy|sign in|javascript|newsletter",p,re.I)]
    matches=[(len(target&tokens(p)),i,p) for i,p in enumerate(eligible)]
    if not matches: return ""
    score,_,p=max(matches,key=lambda x:(x[0],-x[1]))
    if score<min_overlap: return ""
    short=" ".join(p.split()[:MAX_EXCERPT_WORDS])
    if len(short)>MAX_EXCERPT_CHARS:
        short=short[:MAX_EXCERPT_CHARS].rsplit(" ",1)[0]
    if len(short)<24 or re.search(r"https?://|www\.|<|>|[\x00-\x1f]",short,re.I): return ""
    return short

def inspect_page(candidate,source,now,transport=None):
    url,data,hops=retrieve(candidate["url"],source,transport)
    release=source.get("kind")=="release_atom"
    parser=ArticleParser(release);parser.feed(data.decode("utf-8","replace"))
    target=tokens(candidate["title"])
    if not target: raise ValueError("invalid feed title")
    best=max(parser.headings,key=lambda h:len(tokens(h)&target),default="")
    overlap=len(tokens(best)&target)/len(target)
    if overlap<0.7: raise ValueError("page title does not match feed")
    if release:
        tag=urlsplit(url).path.rstrip("/").rsplit("/",1)[-1]
        if not re.search(r"(?<![A-Za-z0-9.])"+re.escape(tag)+r"(?![A-Za-z0-9.])",best,re.I):
            raise ValueError("release tag not confirmed by heading")
    snippet=excerpt(parser.paragraphs,candidate.get("evidence_excerpt","") if release else candidate["title"],2 if release else 1)
    if not snippet: raise ValueError("no matching article paragraph")
    return {"status":"PAGE_TITLE_AND_EXCERPT_MATCH","checked_at":now.isoformat(),
            "url":url,"page_title":best,"excerpt":snippet,"sha256":hashlib.sha256(data).hexdigest(),
            "redirects":hops,"verification":"publisher page reachable and title matched; factual claims not independently verified"}

def enrich(report,now=None,transport=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    if report.get("schema")!=1 or report.get("mode")!="live": raise ValueError("requires live feed report")
    at=timestamp(report.get("as_of",""))
    if not at or at>now+dt.timedelta(minutes=10) or now-at>dt.timedelta(hours=24): raise ValueError("stale report")
    from source_registry import sources as registry
    sources=registry()
    result=json.loads(json.dumps(report))
    attempts={"CORE":0,"EXTENSION":0}
    for c in result["candidates"]:
        tier=sources[c["source"]]["tier"]
        if attempts[tier]>=(MAX_PAGES if tier=="CORE" else MAX_EXTENSION_PAGES):
            c["page_evidence"]={"status":"NOT_CHECKED_LIMIT"}
            continue
        attempts[tier]+=1
        try:
            c["page_evidence"]=inspect_page(c,sources[c["source"]],now,transport)
        except (ValueError,OSError,KeyError,TypeError) as e:
            c["page_evidence"]={"status":"HOLD","reason":type(e).__name__}
    result["page_checks"]={"attempted":sum(attempts.values()),"by_tier":attempts,
                            "matched":sum(c.get("page_evidence",{}).get("status")=="PAGE_TITLE_AND_EXCERPT_MATCH" for c in result["candidates"]),
                            "checked_at":now.isoformat()}
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument("--report",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();r=enrich(json.loads(a.report.read_text()))
    atomic(a.out,json.dumps(r,ensure_ascii=False,indent=2))
    print(json.dumps(r["page_checks"],ensure_ascii=False))
if __name__=="__main__":
    try: main()
    except (ValueError,KeyError,TypeError,OSError) as exc:
        print("Source check stopped:",type(exc).__name__,file=sys.stderr);sys.exit(1)
