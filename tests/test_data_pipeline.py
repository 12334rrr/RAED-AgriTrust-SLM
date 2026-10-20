"""Regression checks for observed provenance, resume, semantic and leak risks."""
from __future__ import annotations

import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from raed_agritrust.data_pipeline.adapters import benchmark_content, iter_agris, iter_json_array, mxode_qa, upstream_identifier
from raed_agritrust.data_pipeline.contract import digest, file_hash, normalize, norm_key
from raed_agritrust.data_pipeline.inventory import classify
from raed_agritrust.data_pipeline.pipeline import canonical, chunk_stage, dedup_stage, final_record, normalize_stage, split_stage
from raed_agritrust.data_pipeline.pipeline import peak_memory_mib
from raed_agritrust.data_pipeline.quality import QualityRules, chunk_ranges
from raed_agritrust.data_pipeline.rights import Registry, purpose_decision
from raed_agritrust.data_pipeline.store import Store

REPO = Path(__file__).resolve().parents[1]
CONFIG = json.loads((REPO / "configs/data-full-unification.json").read_text(encoding="utf-8"))


class ResourceAccounting(unittest.TestCase):
    def test_posix_peak_memory_units(self):
        # Exercise both platform conventions on every host, including Windows.
        for platform, rss in (("darwin", 256 * 2**20), ("linux", 256 * 1024)):
            with self.subTest(platform=platform), \
                    patch("raed_agritrust.data_pipeline.pipeline.os.name", "posix"), \
                    patch("raed_agritrust.data_pipeline.pipeline.sys.platform", platform), \
                    patch.dict("sys.modules", {"resource": SimpleNamespace(
                        RUSAGE_SELF=0, getrusage=lambda _: SimpleNamespace(ru_maxrss=rss))}):
                self.assertEqual(peak_memory_mib(), 256.0)


class SourceParsing(unittest.TestCase):
    def test_mxode_mapping_ignores_column_order_and_rejects_missing(self):
        mapping = CONFIG["inputs"]["mxode_columns"]
        self.assertEqual(mxode_qa({"response": "answer", "id": "opaque", "prompt": "question"}, mapping), ("question", "answer", "opaque"))
        for bad in ({"instruction": "q", "output": "a"}, {"prompt": "q", "response": None, "id": "x"}):
            with self.assertRaises(ValueError):
                mxode_qa(bad, mapping)

    def test_namespace_multilingual_nested_text_and_full_abstract(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.xml"
            abstract = "soil crops cultivation. " * 300
            path.write_text('<dctypes:Dataset xmlns:dctypes="http://purl.org/dc/dcmitype/" xmlns:dc="http://purl.org/dc/elements/1.1/"><dctypes:BibliographicResource xml:id="id"><dc:title xml:lang="eng">Wheat</dc:title><dc:description xml:lang="eng">' + abstract + '<b>end</b></dc:description><dc:description xml:lang="fra">blé</dc:description></dctypes:BibliographicResource></dctypes:Dataset>', encoding="utf-8")
            records = list(iter_agris(path))
            self.assertEqual(records[0]["record_id"], "id")
            self.assertEqual(records[0]["descriptions"][0]["text"], abstract + "end")
            self.assertEqual(records[0]["descriptions"][1]["lang"], "fra")

    def test_json_array_streams_across_boundaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "a.json"
            data = [{"text": "x" * 80000}, {"other": "value"}]
            p.write_text(json.dumps(data), encoding="utf-8")
            self.assertEqual(list(iter_json_array(p)), data)
            p.write_text('[{"a":1}', encoding="utf-8")
            with self.assertRaises(ValueError):
                list(iter_json_array(p))
            for malformed in ('[1,]', '[1 2]'):
                p.write_text(malformed,encoding="utf-8")
                with self.assertRaises(ValueError):list(iter_json_array(p))

    def test_option_keys_and_multiple_correct_options_survive(self):
        c, _, _, _ = benchmark_content({"question": "小麦种植如何选择？", "options": {"A": "甲", "C": "丙", "D": "丁"}, "answer": "A+C"}, "Demo")
        self.assertEqual(c["correct_options"], ["A", "C"])
        self.assertEqual(c["answer"], "甲;丙")
        with self.assertRaisesRegex(ValueError,"unknown_option"):
            benchmark_content({"question":"小麦种植？","options":{"A":"甲"},"answer":"F"},"Demo")

    def test_null_id_is_not_a_global_none_origin(self):
        self.assertEqual(upstream_identifier({"id":None}),"")
        self.assertEqual(upstream_identifier({"id":0}),"0")

    def test_discovery_includes_non_html_extension_snapshots(self):
        e = classify(REPO / "data/raw/discovered/crawl/host/article.shtml", REPO, CONFIG)
        self.assertEqual(e["adapter"], "html")


class SemanticsAndGates(unittest.TestCase):
    def test_decimals_negation_superscripts_and_languages_are_distinct(self):
        for a, b in [("1.5", "15"), ("-2", "2"), ("不能用", "能用"), ("m²", "m2"), ("H₂O", "H2O"), ("рис", "рыба"), ("mM","mm"), ("mW","MW")]:
            self.assertNotEqual(norm_key(a), norm_key(b))
        self.assertEqual(normalize(r"C:\new\test"), r"C:\new\test")
        self.assertEqual(normalize("ＡＢＣ１２"), "ABC12")
        self.assertTrue(norm_key("বাংলা কৃষি"))

    def test_single_weak_substring_and_legal_id_not_rejected_as_placeholder(self):
        rules = QualityRules(CONFIG["quality_rules"])
        for text in ("The price of advice has risen and nothing is cultivated here.", "他吹牛后谈论电影娱乐节目和舞台表演，这些内容不涉及实际生产作业。"):
            row = rules.judge({"text": text}, {"language": "en" if text.startswith("The") else "zh"}, "document")
            self.assertEqual(row["status"], "rejected")
        row = rules.judge({"text": "Wheat cultivation experiment MOR-Y13-046 examines crop seed germination under field conditions."}, {"language": "en"}, "document")
        self.assertEqual(row["status"], "agri_candidate")

    def test_high_risk_and_unsupported_language_stay_pending(self):
        rules = QualityRules(CONFIG["quality_rules"])
        for text, lang in (("水稻种植时农药用量每亩45克，安全间隔14天，具体标签尚未审核。", "zh"), ("La culture du blé", "fr")):
            self.assertEqual(rules.judge({"text": text}, {"language": lang}, "document")["status"], "needs_review")

    def test_gate_uses_status_not_license_strings_and_conflicts_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = {"source_id": "demo", "status": "quarantine", "rights": {p: "yes" for p in ("download", "index", "train", "distill", "redistribute", "external_teacher")}, "permission_evidence_ref": "license", "contains_personal_data": False}
            for name in ("a.json", "b.json"):
                (root / name).write_text(json.dumps({"schema_version": "1", "records": [source]}), encoding="utf-8")
            self.assertFalse(Registry(root, ["a.json"] ).decisions(["demo"])["purposes"]["index"]["eligible"])
            source.update(status="approved", reviewer="test-fixture", reviewed_at="2026-10-08")
            (root / "a.json").write_text(json.dumps({"schema_version": "1", "records": [source]}), encoding="utf-8")
            self.assertFalse(Registry(root, ["a.json", "b.json"]).decisions(["demo"])["purposes"]["index"]["eligible"])

    def test_sentence_boundary_decimal_and_oversize_preserved(self):
        text = "作物需1.5克。" + "种植条件" * 800 + "。最后一段条件。"
        spans = list(chunk_ranges(text, {"target_chars": 40, "soft_max_chars": 80, "overlap_sentences": 1}))
        self.assertTrue(any(end-start > 80 for start, end in spans))
        self.assertTrue(any("1.5克" in text[start:end] for start,end in spans))
        covered = set()
        for start, end in spans:
            covered.update(range(start, end))
        self.assertEqual(covered, set(range(len(text))))


class TransactionalProcessing(unittest.TestCase):
    def prepare(self, root):
        cfg = copy.deepcopy(CONFIG)
        cfg["execution"].update(checkpoint_rows=2, min_free_disk_gib=0)
        cfg["inputs"]["additional_datasets"] = []
        path = root / "data/raw/demo.json"
        path.parent.mkdir(parents=True)
        rows = [{"id": "same", "question": "小麦栽培应如何进行合理管理？", "answer": "小麦种植应根据土壤条件合理灌溉并保持田间管理。"},
                {"id": "same", "question": "小麦栽培应如何进行合理管理？", "answer": "小麦种植应根据土壤条件合理灌溉并保持田间管理。"},
                {"id": "other", "question": "小麦栽培应如何进行合理管理？", "answer": "小麦种植应根据土壤条件合理灌溉并保持田间管理。"},
                {"id": "out", "question": "如何评价当下电影和娱乐节目？", "answer": "该节目以娱乐观众为主要目的，电影仍然在发行。"},
                {"id": "risk", "question": "水稻农药用量应该如何确定？", "answer": "每亩用量需要参照有效登记标签，不得凭猜测补全。"}]
        path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
        entry = {"path": path.relative_to(root).as_posix(), "role": "primary", "adapter": "json_array", "dataset": "Demo", "revision": "pinned", "original_split": "test", "source_url": "https://example.org/demo", "sha256": file_hash(path), "bytes": path.stat().st_size, "mtime_ns": path.stat().st_mtime_ns, "parsed_records": len(rows)}
        locations = {k: root / "data/quarantine/full-unification/test" for k in ("quarantine", "interim", "processed", "report")}
        locations["quarantine"].mkdir(parents=True)
        return cfg, {"files": [entry]}, locations

    def process(self, root, interrupted):
        cfg, manifest, locations = self.prepare(root)
        state = locations["quarantine"] / "state.sqlite"
        store = Store(state, "test")
        if interrupted:
            self.assertFalse(normalize_stage(root, cfg, manifest, store, locations, limit=2))
            store.close()
            store = Store(state, "test")
        self.assertTrue(normalize_stage(root, cfg, manifest, store, locations))
        dedup_stage(root, cfg, store)
        split_stage(cfg, store)
        chunk_stage(root, cfg, store)
        records = [final_record(store, Store.unpack(r[0])) for r in store.db.execute("SELECT payload FROM records ORDER BY rid")]
        result = {"records": records, "links": list(store.db.execute("SELECT locator_key,rid,state FROM links ORDER BY locator_key")),
                  "chunks": list(store.db.execute("SELECT * FROM chunks ORDER BY text_hash")), "near": store.get("near_metrics")}
        checks = [store.db.execute(q).fetchone()[0] for q in (
            "SELECT count(*) FROM links", "SELECT count(*) FROM records", "SELECT count(*) FROM chunks WHERE formal_index=1", "SELECT count(*) FROM chunk_links")]
        store.close()
        self.assertEqual(checks, [5, 4, 0, 1])
        self.assertFalse(any(purpose_decision(r, "train")["eligible"] for r in records))
        return result

    def test_resume_matches_single_run_and_duplicates_never_emit_chunks(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            self.assertEqual(self.process(base / "complete", False), self.process(base / "resumed", True))

    def test_checkpoint_rejects_changed_binding(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.sqlite"
            Store(path, "first").close()
            with self.assertRaisesRegex(ValueError, "binding"):
                Store(path, "changed")

    def test_empty_html_is_rejected_in_ledger_not_invalid_canonical_document(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg, manifest, locations = self.prepare(root)
            path = root / "data/raw/empty.html"
            path.write_text('<html><script>content unavailable</script></html>',encoding="utf-8")
            manifest["files"].append({"path":path.relative_to(root).as_posix(),"role":"primary","adapter":"html","dataset":"CrawledWeb","revision":"local_snapshot","original_split":"unassigned","sha256":file_hash(path),"bytes":path.stat().st_size,"mtime_ns":path.stat().st_mtime_ns,"parsed_records":1})
            store = Store(locations["quarantine"] / "state.sqlite", "test")
            try:
                normalize_stage(root,cfg,manifest,store,locations)
                self.assertEqual(store.db.execute("SELECT state FROM links WHERE source='CrawledWeb'").fetchone()[0],"rejected_content")
                self.assertEqual(store.db.execute("SELECT count(*) FROM records WHERE source='CrawledWeb'").fetchone()[0],0)
            finally:store.close()

    def test_benchmark_gate_survives_all_other_axes_approved(self):
        row = {"source_id":"fixture","rights": {"purposes": {"train": {"eligible": True, "reason_codes": []}}},
               "quality": {"status": "expert_verified"}, "evidence": {"status": "verified"},
               "metadata": {"benchmark_or_eval_origin": True}}
        verdict = purpose_decision(row, "train")
        self.assertFalse(verdict["eligible"])
        self.assertIn("benchmark_or_eval_origin_excluded", verdict["reason_codes"])

    def test_empty_actual_exports_keep_loader_failures_visible(self):
        from raed_agritrust.data_pipeline.exports import export_stage, validate_stage
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg, manifest, locations = self.prepare(root)
            locations["processed"] = root / "data/processed/full-unification/test"
            locations["interim"] = root / "data/interim/full-unification/test"
            locations["processed"].mkdir(parents=True)
            locations["interim"].mkdir(parents=True)
            (root / "docs/data").mkdir(parents=True)
            for p in (REPO / "docs/data").glob("*.schema.json"):
                shutil.copyfile(p, root / "docs/data" / p.name)
            (root / "data/eval").mkdir()
            (root / "data/eval/evaluation_set.jsonl").write_text('',encoding="utf-8")
            manifest["input_sha256"] = "fixture"
            store = Store(locations["quarantine"] / "state.sqlite", "test")
            try:
                store.set("scope", "all_existing_primary_inputs")
                normalize_stage(root, cfg, manifest, store, locations)
                dedup_stage(root, cfg, store)
                split_stage(cfg, store)
                chunk_stage(root, cfg, store)
                validate_stage(root, cfg, manifest, store, locations)
                export_stage(root, cfg, manifest, store, locations)
                summary = store.get("summary")
                self.assertEqual(summary["counts"]["formal_index_chunks"], 0)
                self.assertEqual(summary["consumer_checks"]["retrieval-eval-v1"]["error"], "语料为空")
                self.assertEqual(summary["consumer_checks"]["r4-evalset-v1"]["error"], "评测集为空。")
                self.assertTrue(summary["consumer_checks"]["training-messages"]["passed"])
                self.assertFalse((locations["processed"] / "COMPLETED").exists())
            finally:
                store.close()


if __name__ == "__main__":
    unittest.main()
