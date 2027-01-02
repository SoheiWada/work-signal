"""Conditional research scenarios with explicit evidence and coverage gates.

A watch is a question, not a forecast. A scenario is only a conditional review
candidate, never a prediction of probability, date, adoption, or market impact.
"""
import argparse
import datetime as dt
import html
import json
from pathlib import Path
import durable_memory as durable
import engine
import signal_score as score
import trend_history
from impact import LENSES

SCENARIOS={
    "resilient_automation":{
        "label":"自律的な定時業務の実用化",
        "themes":("agent_runtime","agent_scheduling"),
        "question":"状態を保持するエージェントと定時実行の組み合わせは、手動監視なしで安定運用できるか。",
        "condition":"両技術が同じ用途で互換性を持ち、復旧・重複防止・費用上限が実測で確認できるなら",
        "path":"定時処理の設計候補として、現行方式とエージェント方式を比較する価値がある。",
        "alternative":"互換性や実行保証が得られなければ、従来の定時処理と手動監督を残す方が適切な場合がある。",
        "watch":"状態保存、再実行、実行保証、予算管理、独立した運用事例。"},
    "governed_security":{
        "label":"AIによる防御支援と監視の連携",
        "themes":("model_security","security_monitoring"),
        "question":"防御支援向けAIと監視技術は、人による確認を残した安全な運用につながるか。",
        "condition":"許可された防御用途の独立評価で正確性・誤通知・監督工数・機密管理が要件を満たすなら",
        "path":"監視後の確認手順を、人の判断を保った支援方式と現行方式で比較する価値がある。",
        "alternative":"見逃しや誤通知、機密の扱いに課題が残れば、既存の人による確認を維持する必要がある。",
        "watch":"防御用途の評価、誤通知、監督工数、権限、データ管理。"},
    "efficient_inference":{
        "label":"推論・実行環境の低負荷化",
        "themes":("inference_efficiency","runtime_efficiency"),
        "question":"推論と実行環境の双方の改善は、同一品質で総運用負担を抑えられるか。",
        "condition":"同一モデル・品質・負荷条件で、双方を組み合わせた総費用と遅延が改善するなら",
        "path":"小規模な実行環境でも扱える処理の範囲を検証する価値がある。",
        "alternative":"片側の改善が他方の負担や品質低下に転嫁されるなら、現行構成を維持する選択肢が残る。",
        "watch":"品質、推論費用、資源使用量、遅延、総運用費、比較条件。"},
    "distributed_runtime":{
        "label":"分散実行とリソース効率",
        "themes":("edge_deployment","runtime_efficiency"),
        "question":"分散実行の配置選択とランタイム効率化を組み合わせると要件を満たしやすくなるか。",
        "condition":"データ管理・接続・互換性・障害復旧の条件を満たし、総費用が許容範囲なら",
        "path":"中央集約と分散実行を用途別に比較し、構成を選ぶ余地が生まれる可能性がある。",
        "alternative":"データ管理や障害復旧の負担が増える場合は、中央集約方式を継続する選択肢が残る。",
        "watch":"地域・データ条件、実行制限、互換性、復旧、総費用。"},
    "creative_prototyping":{
        "label":"生成・シミュレーションによる試作",
        "themes":("world_model","inference_efficiency"),
        "question":"生成・シミュレーションの制御性と推論効率が同時に改善した場合、試作の工程は変わるか。",
        "condition":"許諾済みの用途で品質、制御性、再現性、費用が比較可能な状態で改善するなら",
        "path":"既存の試作工程に生成による検討を加える選択肢を評価する価値がある。",
        "alternative":"意図との一致や権利条件、修正工数を満たさなければ、既存工程の方が適切な場合がある。",
        "watch":"制御性、権利、再現性、修正工数、品質、推論費用。"},
}
MAX_SCENARIOS=5

def anchors(report,ranking,now):
    by_id={c["id"]:c for c in report["candidates"]}
    out={key:[] for key in score.THEMES}
    for item in ranking["items"]:
        c=by_id[item["id"]]
        if not score.page_ready(c,report,now):continue
        page=c["page_evidence"]
        for key in item["title_themes"]+item["checked_excerpt_themes"]:
            kind="TITLE" if key in item["title_themes"] else "CHECKED_EXCERPT"
            anchor=c["title"] if kind=="TITLE" else page["excerpt"]
            if key not in score.themes(anchor):raise ValueError("anchor mismatch")
            out[key].append({"id":c["id"],"source":c["source"],"url":page["url"],
                "title":c["title"],"theme":key,"anchor_kind":kind,"anchor":anchor,
                "page_digest":page["sha256"],"checked_at":page["checked_at"],
                "priority":item["score"]})
    return out

def pair_for(groups,required):
    a,b=required
    pairs=[(x,y) for x in groups[a] for y in groups[b] if x["source"]!=y["source"] and x["id"]!=y["id"]]
    if not pairs:return []
    chosen=sorted(pairs,key=lambda p:(-p[0]["priority"]-p[1]["priority"],p[0]["id"],p[1]["id"]))[0]
    return list(chosen)

def build(report,baseline,journal,now=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    if report.get("mode")!="live":raise ValueError("scenario assessment requires live data")
    ranking,_,state=score.rank(report,baseline,now)
    _,trend=trend_history.update(journal,report,state,now)
    groups=anchors(report,ranking,now)
    current_coverage=(report["status"]=="OK" and report.get("coverage",{}).get("dropped_by_cap")==0)
    comparable=trend["status"]=="COMPARABLE_SAMPLED_WINDOWS" and trend["complete_days"]==14
    rising={x["theme"] for x in trend["themes"] if x["status"]=="OBSERVATION_INCREASE"}
    out=[]
    for key,template in SCENARIOS.items():
        required=template["themes"]
        pair=pair_for(groups,required)
        covered=[t for t in required if groups[t]]
        if not covered:continue # no output unsupported by current evidence
        observed_rise=sorted(set(required)&rising)
        checks={"current_full_sample":current_coverage,"distinct_page_matched_publishers":bool(pair),
                "fourteen_prior_qualifying_days":comparable,"sampled_increase_in_related_theme":bool(observed_rise)}
        ready=all(checks.values())
        status="CONDITIONAL_REVIEW" if ready else "WATCH" if pair else "INSUFFICIENT_CURRENT_EVIDENCE"
        observed=pair if pair else [groups[t][0] for t in covered]
        missing=[k for k,v in checks.items() if not v]
        item={"id":key,"title":template["label"],"status":status,
              "question":template["question"],"required_themes":list(required),
              "observed_themes":covered,"evidence":observed,
              "gates":checks,"missing_gates":missing,"sampled_increase_themes":observed_rise,
              "watch_indicators":template["watch"],"review_interval_days":7,
              "tests":[{"theme":t,"comparison":LENSES[t]["test"],"disconfirmation":LENSES[t]["falsifier"]} for t in required],
              "corroborated":False,"publication_allowed":False,"scenario":None}
        # No directional scenario is emitted on insufficient gates. Even in the
        # conditional-review stage, implementation assumptions remain untested.
        if ready:item["scenario"]={"status":"UNTESTED_CONDITIONAL","conditions":template["condition"],
                                  "possible_path":template["path"],"alternative_path":template["alternative"],
                                  "review_interval_days":7,"interval_meaning":"Review cadence, not event timing."}
        out.append(item)
    order={"CONDITIONAL_REVIEW":0,"WATCH":1,"INSUFFICIENT_CURRENT_EVIDENCE":2}
    out.sort(key=lambda x:(order[x["status"]],x["id"]))
    if len(out)>MAX_SCENARIOS:raise ValueError("scenario cap")
    return {"schema":1,"mode":"live","as_of":report["as_of"],"items":out,
            "summary":{"watch":sum(x["status"]=="WATCH" for x in out),
                       "conditional_review":sum(x["status"]=="CONDITIONAL_REVIEW" for x in out),
                       "insufficient_current":sum(x["status"]=="INSUFFICIENT_CURRENT_EVIDENCE" for x in out),
                       "prior_qualifying_days":trend["complete_days"],"today_full_sample":current_coverage,
                       "AI_calls":0,"published":0},
            "note":"Watch questions and gated conditional hypotheses only. Publisher diversity and sampled increases do not establish independent corroboration or future outcomes. Review interval is not a forecast deadline."}

def render(result):
    e=lambda x:html.escape(str(x),quote=True)
    labels={"current_full_sample":"今回の全情報源取得","distinct_page_matched_publishers":"異なる発信元の一次ページ2件",
            "fourteen_prior_qualifying_days":"過去14日の比較可能な観測","sampled_increase_in_related_theme":"関連テーマの観測増加"}
    names={"WATCH":"継続観測","INSUFFICIENT_CURRENT_EVIDENCE":"現在の根拠不足","CONDITIONAL_REVIEW":"条件付きシナリオ・要レビュー"}
    rows=[]
    for x in result["items"]:
        gates="".join(f'<li>{("成立" if v else "未成立")} · {e(labels[k])}</li>' for k,v in x["gates"].items())
        sources="".join(f'<li><small>{e(a["source"])} · {e(a["anchor_kind"])}</small><a href="{e(a["url"])}" rel="noopener noreferrer">{e(a["title"])}</a></li>' for a in x["evidence"])
        tests="".join(f'<li>{e(score.THEMES[t["theme"]][0])}：{e(t["comparison"])}<small>反証：{e(t["disconfirmation"])}</small></li>' for t in x["tests"])
        scenario=x["scenario"]
        paths="" if not scenario else f'<h3>条件付きシナリオ（未検証）</h3><p>{e(scenario["conditions"])}</p><p>{e(scenario["possible_path"])}</p><h3>代替経路</h3><p>{e(scenario["alternative_path"])}</p>'
        rows.append(f'<article><small>{e(names[x["status"]])}</small><h2>{e(x["title"])}</h2><p>{e(x["question"])}</p><h3>現在の根拠</h3><ul>{sources}</ul><h3>成立条件</h3><ul>{gates}</ul>{paths}<h3>観測指標</h3><p>{e(x["watch_indicators"])}</p><h3>検証と反証</h3><ul>{tests}</ul></article>')
    s=result["summary"]
    return f"""<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'"><title>WORK SIGNAL / Anticipate</title><style>body{{margin:0;background:#101419;color:#e9edf0;font:15px/1.7 system-ui}}main{{max-width:980px;margin:auto;padding:24px}}h1{{font-size:clamp(36px,7vw,68px);letter-spacing:-.05em}}article{{border-top:1px solid #46515e;padding:16px 0}}small{{display:block;color:#a8b5bc}}a,strong{{color:#e7c38c}}strong{{font-size:26px}}li{{margin:8px 0}}</style></head><body><main><small>WORK SIGNAL / NEXT</small><h1>Anticipate</h1><p>未検証の観測課題と条件付きシナリオ。発生確率や実現時期の予測ではありません。</p><p><strong>{s["watch"]}</strong> 継続観測 · <strong>{s["conditional_review"]}</strong> 条件付き検討 · 過去の比較可能日数 {s["prior_qualifying_days"]}/14</p>{"".join(rows) or "<p>現在の観測対象なし</p>"}</main></body></html>"""

def main():
    p=argparse.ArgumentParser();p.add_argument("--report",type=Path,required=True);p.add_argument("--baseline",type=Path,required=True);p.add_argument("--history",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    r=build(durable.read(a.report),durable.read(a.baseline),durable.read(a.history))
    engine.atomic(a.out/"anticipate.json",json.dumps(r,ensure_ascii=False,indent=2))
    engine.atomic(a.out/"anticipate.html",render(r))
    print("Anticipate:",json.dumps(r["summary"],ensure_ascii=False))
    print("Scenario gates:",json.dumps([{"id":x["id"],"status":x["status"],"sources":[e["source"] for e in x["evidence"]],"missing":x["missing_gates"]} for x in r["items"]],ensure_ascii=False))
if __name__=="__main__":main()
