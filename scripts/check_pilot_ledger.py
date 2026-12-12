"""Check the live pilot against canonical task targets and local evidence."""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]
OPENER = build_opener(ProxyHandler({}))


def read(origin, path, expected=200, **query):
    url = origin + path + ("?" + urlencode(query) if query else "")
    try:
        response = OPENER.open(url, timeout=6)
    except HTTPError as error:
        response = error
    with response:
        if response.status != expected:
            raise AssertionError(f"{path}: HTTP {response.status}, expected {expected}")
        assert response.headers.get("Cache-Control") == "no-store", path
        return json.load(response)


def check(origin):
    baseline = json.loads((ROOT / "configs/baseline.json").read_text(encoding="utf-8"))
    active = read(origin, "/api/project-knowledge")
    raw = read(origin, "/api/raw/overview")
    ledger = read(origin, "/api/pilot/ledger")
    pilot = read(origin, "/api/pilot/overview")
    assert ledger["rows"] == pilot["rows"], "驾驶舱与台账数据不一致"
    settings = json.loads((ROOT / "configs/pilot-ledger.json").read_text(encoding="utf-8"))
    assert len(ledger["rows"]) == 9
    for row, configured in zip(ledger["rows"], settings["rows"]):
        assert all(row[key] == value for key, value in configured.items()), row["id"]
        for key in ("evidence", "target_evidence"):
            evidence = row[key]
            file = ROOT / evidence["path"]
            assert hashlib.sha256(file.read_bytes()).hexdigest() == evidence["sha256"], row["id"]
    r1, r2, r3, r4, *rest = ledger["rows"]
    assert [r1["current"], r2["current"], r3["current"], r4["current"]] == [active["formal_R1"], "未测", 0, 0]
    limits = baseline["acceptance"]
    assert [r1["numeric_target"], r3["numeric_target"], r4["numeric_target"]] == [
        limits["unique_eligible_chunks_min"], limits["accepted_distillation_samples_min"], limits["evaluation_samples_min"],
    ]
    assets = {row["label"]: row["value"] for row in pilot["metrics"]}
    assert assets["本机原始文件"] == raw["files"]
    assert assets["参考卡片"] == active["reference_cards"]
    assert assets["FAOSTAT 观测"] == active["statistical_observations"]
    for question, decision in zip(settings_examples(), ["answer"] * 4 + ["abstain", "clarify", "abstain"]):
        response = read(origin, "/api/pilot/consult", q=question["question"])
        assert response["decision"] == decision, question["label"]
        assert len(response["steps"]) == 6 and response["trace_id"].startswith("c-")
        if response["reason"] == "pesticide_safety":
            assert not response["evidence"] and not any(char.isdigit() for char in response["conclusion"])
    read(origin, "/api/status", expected=503)
    read(origin, "/api/summary", expected=503)
    assert read(origin, "/api/historical-charts")["run_id"]
    print(json.dumps({"rows": len(ledger["rows"]), "assets": assets, "pilot_cases": 7,
                      "snapshot_status": 503, "snapshot_summary": 503}, ensure_ascii=False))


def settings_examples():
    return json.loads((ROOT / "configs/pilot-demo-lexicon.json").read_text(encoding="utf-8"))["examples"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--origin", default="http://127.0.0.1:8767")
    options = parser.parse_args()
    target = urlsplit(options.origin)
    if target.scheme != "http" or target.hostname not in {"127.0.0.1", "localhost"}:
        parser.error("验证只接受本机 HTTP 数据看板。")
    check(options.origin.rstrip("/"))
