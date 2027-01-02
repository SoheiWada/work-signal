"""Evidence-gated, deterministic impact hypotheses and editorial research questions.

Templates are questions and conditional mechanisms, not reported facts or AI output.
No external retrieval or publication. The ordinary ranked observation remains intact.
"""
import argparse
import datetime as dt
import html
import json
from pathlib import Path

import durable_memory as durable
import engine
import signal_score as score

# Each lens is intentionally qualitative and testable. No ROI, job-loss, market
# share, time-to-adoption or other estimates are manufactured from announcements.
LENSES={
    "agent_runtime":{
        "stakeholders":["業務システム担当","自動化を利用する現場"],
        "condition":"対象環境で状態保存・中断復旧が仕様どおり動作し、運用負荷が許容範囲なら",
        "mechanism":"複数段階の処理を途中から再開できるかを比較できる。",
        "organization":"手動による復旧や監視の負荷が減る可能性がある。",
        "people":"例外対応に充てる時間が変わる可能性がある。",
        "risk":"外部API障害、重複実行、権限や状態の漏えい。",
        "test":"同じ非機密タスクを現行方式と候補方式で実行し、中断後の復旧、重複処理、作業時間を比較。",
        "falsifier":"復旧の再現性が低い、または監視・運用の負担が現行方式より増える場合。",
        "broader_question":"状態を持つ自動化が普及するには、どのような責任分担や監査が必要か。"},
    "agent_scheduling":{
        "stakeholders":["定時処理の運用担当","情報更新を利用する現場"],
        "condition":"指定間隔と失敗時の再実行が保証範囲内で動き、費用と権限を管理できるなら",
        "mechanism":"既存の定時処理を、常駐サーバーの要否を含めて比較できる。",
        "organization":"運用担当者の監視負荷や更新遅延を抑えられる可能性がある。",
        "people":"繰り返しの手動実行を減らし、判断や例外対応へ時間を振り向けられる可能性がある。",
        "risk":"スケジュール遅延、重複起動、無料枠超過、停止を見逃すこと。",
        "test":"非公開の定時ジョブを現行方式と比較し、開始遅延、成功率、再実行、使用量を記録。",
        "falsifier":"許容遅延を超える、重複処理が起きる、または総運用負担が増える場合。",
        "broader_question":"定時自動化の普及が業務担当者の確認責任をどう変えるか。"},
    "inference_efficiency":{
        "stakeholders":["AI導入担当","AIを日常利用する業務担当"],
        "condition":"同じ品質水準・データ条件で推論費用や遅延が改善するなら",
        "mechanism":"候補方式と現行方式の品質と資源消費を同条件で比較できる。",
        "organization":"予算内で扱える処理の選択肢が広がる可能性がある。",
        "people":"待ち時間や修正作業が減る可能性がある。",
        "risk":"精度低下、特定モデルへの依存、追加のインフラ費用。",
        "test":"固定した非機密評価セットで品質、応答時間、入出力使用量、再作業率を比較。",
        "falsifier":"品質基準を下回る、または費用・待ち時間の改善が再現しない場合。",
        "broader_question":"効率化の恩恵が小規模組織にも届く条件は何か。"},
    "security_monitoring":{
        "stakeholders":["情報管理・セキュリティ担当","通知を受けて対応する現場"],
        "condition":"対象システムで検知範囲と通知条件が明示され、適切に運用できるなら",
        "mechanism":"異常の把握から確認・対応までの運用を比較できる。",
        "organization":"早期確認の選択肢が増える可能性がある。",
        "people":"通知の過不足に応じ、対応の負担が増減する可能性がある。",
        "risk":"誤検知、見逃し、通知疲れ、機密情報を含むログの管理。",
        "test":"許可されたテスト環境の無害な模擬事象で検知率、誤通知、確認所要時間を比較。",
        "falsifier":"見逃しや誤通知が許容水準を超える、または確認負担が増える場合。",
        "broader_question":"自動検知と人による確認の役割をどう分担するべきか。"},
    "runtime_efficiency":{
        "stakeholders":["インフラ・開発担当","サービス運用担当"],
        "condition":"同一ワークロードで性能と資源消費の改善が再現し、互換性を維持できるなら",
        "mechanism":"処理量、遅延、資源使用量を従来方式と比較できる。",
        "organization":"運用コストや必要な設備を見直せる可能性がある。",
        "people":"サービス待ち時間や障害対応への影響を検証できる。",
        "risk":"互換性の問題、負荷集中時の性能低下、移行コスト。",
        "test":"同条件の負荷試験でCPU・メモリ使用量、遅延、エラー率、移行工数を測る。",
        "falsifier":"通常時だけ改善し、ピーク時や移行後の総負担が改善しない場合。",
        "broader_question":"効率化が小規模な運用体制の維持に役立つ条件は何か。"},
    "edge_deployment":{
        "stakeholders":["インフラ担当","データ管理責任者"],
        "condition":"実行場所、データ保管、接続、契約条件が実際の要件を満たすなら",
        "mechanism":"中央集約型と分散型の構成を、用途ごとに比較できる。",
        "organization":"データ管理や実行場所の選択肢が増える可能性がある。",
        "people":"接続環境による作業上の制約が変わる可能性がある。",
        "risk":"構成の複雑化、障害範囲、データ移動、運用費用。",
        "test":"非機密の検証環境で接続断、遅延、データ保持、復旧手順、運用工数を比較。",
        "falsifier":"必要な地域・接続・データ保管条件を満たせない場合。",
        "broader_question":"分散実行を採用する組織に必要な統治や標準化は何か。"},
    "model_security":{
        "stakeholders":["防御側のセキュリティ担当","AI利用の管理責任者"],
        "condition":"許可された防御用途の独立評価で有用性と安全性が確認できるなら",
        "mechanism":"人による確認を残しつつ防御側の分析支援を比較できる。",
        "organization":"防御業務の評価・確認手順を見直せる可能性がある。",
        "people":"分析支援と人の最終判断の分担が変わる可能性がある。",
        "risk":"誤った助言、機密情報の扱い、利用範囲と権限の管理。",
        "test":"許可済みの非機密・無害な模擬防御タスクで正確性、誤り、監督工数を比較。",
        "falsifier":"誤りや機密管理の負担が増える、または独立評価で改善が再現しない場合。",
        "broader_question":"高能力なAIを防御用途に使うための責任・管理基準は何か。"},
    "world_model":{
        "stakeholders":["制作・設計担当","体験やシミュレーションを企画する担当"],
        "condition":"対象用途で制御性、再現性、利用権限、計算資源が要件を満たすなら",
        "mechanism":"既存の制作・検証工程と生成を含む工程を比較できる。",
        "organization":"企画と試作の進め方を見直せる可能性がある。",
        "people":"反復試作や確認に必要な作業が変わる可能性がある。",
        "risk":"制御の難しさ、再現性不足、権利関係、追加費用。",
        "test":"許諾済みの素材・固定条件で試作し、意図との一致、再現性、制作時間、必要資源を比較。",
        "falsifier":"再現性や権利条件を満たさず、修正負担が増える場合。",
        "broader_question":"生成による試作の普及にはどのような品質管理が必要か。"},
}
MAX_DOSSIERS=12
MAX_LENSES=2

def build(report,baseline,now=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    ranking,ranked,_=score.rank(report,baseline,now)
    if len(ranking["items"])>MAX_DOSSIERS:raise ValueError("dossier bound")
    by_id={c["id"]:c for c in ranked["candidates"]}
    items=[];queue=[]
    for item in ranking["items"]:
        c=by_id[item["id"]]
        page=c.get("page_evidence",{})
        checked=score.page_ready(c,report,now)
        common={"id":item["id"],"title":item["title"],"source":item["source"],"priority":item["score"],
                "url":page.get("url") if checked else item["url"],"lenses":[],"corroborated":False}
        if report["mode"]=="demo":status="DEMO_ONLY"
        elif not checked:status="HOLD_PAGE"
        elif item["readiness"]=="DRAFT_READY_ALREADY":status="ALREADY_ANALYZED"
        else:
            keys=item["title_themes"]+item["checked_excerpt_themes"]
            status="HYPOTHESIS_READY" if keys else "NEEDS_CONTEXT"
            for key in keys[:MAX_LENSES]:
                # Only theme anchors from the already checked, bounded title/excerpt.
                anchor_kind="TITLE" if key in item["title_themes"] else "CHECKED_EXCERPT"
                anchor=c["title"] if anchor_kind=="TITLE" else page["excerpt"]
                if key not in score.themes(anchor):raise ValueError("unmatched impact anchor")
                lens=LENSES[key]
                common["lenses"].append({"theme":key,"label":score.THEMES[key][0],"anchor_kind":anchor_kind,
                    "anchor":anchor,"page_digest":page["sha256"],"checked_at":page["checked_at"],
                    "hypothesis_status":"CONDITIONAL_UNTESTED","assumptions":lens["condition"],
                    "mechanism":lens["mechanism"],"organization":lens["organization"],"people":lens["people"],
                    "stakeholders":lens["stakeholders"],"risk":lens["risk"],"validation":lens["test"],
                    "falsifier":lens["falsifier"],"broader_question":lens["broader_question"]})
            if status=="HYPOTHESIS_READY":
                first=common["lenses"][0]
                # Work on the first selected lens. Questions are original templates,
                # not source statements. Do not overwrite the observed report.
                questions=[score.THEMES[first["theme"]][3],
                           "比較検証："+first["validation"],
                           "採用を見送る条件："+first["falsifier"]]
                queue.append(dict(c,questions=questions))
        common["status"]=status
        items.append(common)
    result={"schema":1,"mode":report["mode"],"as_of":report["as_of"],"items":items,
            "summary":{"candidates":len(items),"hypothesis_ready":sum(x["status"]=="HYPOTHESIS_READY" for x in items),
                       "needs_context":sum(x["status"]=="NEEDS_CONTEXT" for x in items),
                       "held":sum(x["status"]=="HOLD_PAGE" for x in items),
                       "editorial_queue":len(queue),"lenses":sum(len(x["lenses"]) for x in items),
                       "AI_calls":0,"published":0},
            "note":"Deterministic research hypotheses, not source claims, proven effects, predictions, or independent corroboration."}
    return result,dict(ranked,candidates=queue)

def render(result):
    e=lambda x:html.escape(str(x),quote=True)
    state={"HYPOTHESIS_READY":"検証仮説","NEEDS_CONTEXT":"追加情報が必要","HOLD_PAGE":"一次情報照合保留","ALREADY_ANALYZED":"分析済み","DEMO_ONLY":"模擬データ"}
    rows=[]
    for x in result["items"]:
        title=e(x["title"])
        if x["url"]:title=f'<a href="{e(x["url"])}" rel="noopener noreferrer">{title}</a>'
        sections=[]
        for l in x["lenses"]:
            sections.append(f'<section><h3>{e(l["label"])}</h3><small>参照箇所 · {e(l["anchor_kind"])}</small><blockquote>{e(l["anchor"])}</blockquote><dl><dt>成立条件</dt><dd>{e(l["assumptions"])}</dd><dt>検証する仕組み</dt><dd>{e(l["mechanism"])}</dd><dt>企業活動への仮説</dt><dd>{e(l["organization"])}</dd><dt>働く人への仮説</dt><dd>{e(l["people"])}</dd><dt>リスク</dt><dd>{e(l["risk"])}</dd><dt>検証方法</dt><dd>{e(l["validation"])}</dd><dt>反証条件</dt><dd>{e(l["falsifier"])}</dd><dt>社会的な検討課題</dt><dd>{e(l["broader_question"])}</dd></dl></section>')
        rows.append(f'<article><small>{e(x["source"])} · {e(state[x["status"]])} · 優先度 {x["priority"]}/100</small><h2>{title}</h2>{"".join(sections)}</article>')
    s=result["summary"]
    return f"""<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'"><title>WORK SIGNAL / Impact</title><style>body{{margin:0;background:#101419;color:#e9edf0;font:15px/1.7 system-ui}}main{{max-width:980px;margin:auto;padding:24px}}h1{{font-size:clamp(36px,7vw,68px);letter-spacing:-.05em}}article{{border-top:1px solid #46515e;padding:18px 0}}section{{background:#1a2027;padding:16px;margin:14px 0}}small,dt{{color:#a8b5bc}}a{{color:#e7c38c}}dd{{margin:0 0 12px}}blockquote{{margin:8px 0;padding-left:12px;border-left:2px solid #d8b37c}}strong{{color:#e7c38c;font-size:26px}}</style></head><body><main><small>WORK SIGNAL / NEXT</small><h1>Impact</h1><p>一次情報の参照箇所に結び付けた未検証の条件付き仮説です。自動生成した事実・予測ではありません。</p><p><strong>{s["hypothesis_ready"]}</strong> 検証仮説 / {s["needs_context"]} 追加情報待ち / {s["held"]} 照合保留</p>{"".join(rows) or "<p>候補なし</p>"}</main></body></html>"""

def main():
    p=argparse.ArgumentParser();p.add_argument("--report",type=Path,required=True);p.add_argument("--baseline",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    result,queue=build(durable.read(a.report),durable.read(a.baseline))
    engine.atomic(a.out/"impact.json",json.dumps(result,ensure_ascii=False,indent=2))
    engine.atomic(a.out/"impact.html",render(result))
    engine.atomic(a.out/"impact-ranked.json",json.dumps(queue,ensure_ascii=False,indent=2))
    print("Impact:",json.dumps(result["summary"],ensure_ascii=False))
    print("Impact topics:",json.dumps([{"source":x["source"],"status":x["status"],"themes":[l["theme"] for l in x["lenses"]]} for x in result["items"]],ensure_ascii=False))
if __name__=="__main__":main()
