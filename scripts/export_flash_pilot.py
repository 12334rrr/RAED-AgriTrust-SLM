"""Verify frozen teacher receipts and export evidence-bound pilot messages."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from raed_agritrust.data_completion import binding, verify_binding, dump
from raed_agritrust.data_pipeline.contract import digest

ROOT=Path(__file__).resolve().parents[1]


def export(manifest, run_id):
    source=json.loads(manifest.read_text())
    for r in source["inputs"]+source["outputs"]:
        verify_binding(ROOT,r)
    records={r["record"]["chunk_id"]:r["record"] for r in
             (json.loads(l) for l in (manifest.parent/"sources.jsonl").open())}
    out=ROOT/"data/processed/flash-pilot-export"/run_id
    out.mkdir(parents=True,exist_ok=False)
    counts=Counter()
    questions=set()
    with (out/"messages.jsonl").open("w") as accepted,(out/"quarantine.jsonl").open("w") as rejected:
        for line in (manifest.parent/"results.jsonl").open():
            result=json.loads(line);sid=result["sample_id"];row=records[sid];reasons=[]
            if result["state"]!="model_supported_uncalibrated":
                reasons.append("upstream_rejected")
            else:
                answer=result["sample"]
                review=result["review"]
                if review.get("supported") is not True or review.get("agricultural") is not True or review.get("unsupported_claims")!=[]:
                    reasons.append("semantic_review_not_supported")
                for claim in answer["claims"]:
                    if row["text"][claim["start"]:claim["end"]]!=claim["quote"]:
                        reasons.append("citation_span_mismatch")
                for stage in ("generate","review"):
                    receipt=json.loads((manifest.parent/"receipts"/(stage+"-"+sid+".json")).read_text())
                    response=json.loads(receipt["response"]["choices"][0]["message"]["content"])
                    original=answer if stage=="generate" else review
                    # Span coordinates were computed locally after generation.
                    expected=json.loads(json.dumps(original))
                    if stage=="generate":
                        for claim in expected["claims"]:
                            claim.pop("start",None);claim.pop("end",None)
                    if response!=expected:
                        reasons.append("receipt_sample_mismatch")
                    if receipt["requested_model"]!="deepseek-flash" or not receipt.get("response_id"):
                        reasons.append("provider_receipt_missing")
                q=digest("".join(answer["question"].split()))
                if q in questions:reasons.append("duplicate_question")
                questions.add(q)
            if reasons:
                counts["quarantine"]+=1
                rejected.write(json.dumps(dict(sample_id=sid,reasons=reasons,original=result),ensure_ascii=False)+"\n")
                continue
            context=dict(chunk_id=sid,source_family=row["source_family"],doc_version=row["doc_version"],
                         text=row["text"],source_attribution=row["source_attribution"])
            text="问题："+answer["question"]+"\n证据："+json.dumps(context,ensure_ascii=False)
            sample=dict(sample_id=sid,split="train",source_family=row["source_family"],
                        source_record_sha256=digest(row),context=context,claims=answer["claims"],
                        messages=[dict(role="system",content="依据给定证据回答农业问题，保留适用范围并标引用。证据不足则澄清或拒答。"),
                                  dict(role="user",content=text),
                                  dict(role="assistant",content=answer["answer"]+" ["+sid+"]")],
                        decision=answer["decision"],review_status="model_supported_uncalibrated",
                        formal_R3_qualified=False,human_review_performed=False)
            sample["sample_sha256"]=digest(sample)
            accepted.write(json.dumps(sample,ensure_ascii=False)+"\n");counts["exported"]+=1
    report=dict(counts=counts,source_manifest=binding(ROOT,manifest),
                consumer_scope="research pilot only; same-model uncalibrated checks; formal grounding unmeasured")
    dump(out/"report.json",report)
    dump(out/"manifest.json",dict(schema_version="flash-pilot-messages-v1",
         inputs=[binding(ROOT,manifest),binding(ROOT,Path(__file__)),*source["outputs"]],
         outputs=[binding(ROOT,p) for p in sorted(out.iterdir())]))
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest",type=Path,required=True)
    p.add_argument("--run-id",required=True)
    a=p.parse_args()
    if not a.run_id.replace("-","").isalnum() or len(a.run_id)>90:p.error("invalid run ID")
    print(json.dumps(export(a.manifest.resolve(),a.run_id)))
