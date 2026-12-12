import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from raed_agritrust.project_documents import _document, _paragraphs
from raed_agritrust.project_knowledge import Knowledge, POLICY, build
from raed_agritrust.project_tasks import audit, status


class ProjectKnowledgeTests(unittest.TestCase):
    def test_zip_audit_keeps_structural_and_review_dispositions_separate(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            raw = root / "data/raw/external/faostat"
            raw.mkdir(parents=True)
            with ZipFile(raw / "valid.zip", "w") as archive:
                archive.writestr("records.csv", "Item,Value\nWheat,10\n")
            with ZipFile(raw / "unsafe.zip", "w") as archive:
                archive.writestr("../outside.csv", "Item,Value\nWheat,10\n")
            events = []
            with patch("raed_agritrust.project_tasks.source_policy", return_value={"sources": []}):
                result = audit(root, events.append)
            self.assertEqual(result["counts"], {"pending_review": 1, "inspection_failed": 1})
            self.assertEqual(result["items"][1]["kinds"], {".csv": 1})
            self.assertEqual((events[-1]["completed"], events[-1]["total"]), (2, 2))
            self.assertEqual(status(root)["state"], "idle")

    def test_build_preserves_units_precision_and_provenance(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            raw = root / "data/raw/external/faostat"
            raw.mkdir(parents=True)
            path = raw / "RL.zip"
            with ZipFile(path, "w") as archive:
                archive.writestr("data.csv", "Area,Item,Element,Year,Unit,Value,Flag\nBrazil,Country area,Area,2020,1000 ha,123.400,A\n")
                archive.writestr("areas.csv", "Area,Area Code\nBrazil,21\n")
            item = {"path": path.relative_to(root).as_posix(), "format": "zip", "dataset": "FAOSTAT Land Use",
                    "url": "https://example.org/source.zip", "dashboard_version": "frozen-test",
                    "expected_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "expected_bytes": path.stat().st_size}
            (root / POLICY).parent.mkdir(parents=True)
            (root / POLICY).write_text(json.dumps({"schema": "project-knowledge-inputs-v1", "sources": [
                {"source": "faostat-test", "adapter": "faostat", "objects": ["RL"],
                 "publisher": "FAO", "licence": "CC BY 4.0", "licence_url": "https://example.org/terms"}]}))
            events = []
            with patch("raed_agritrust.project_knowledge.build_plan", return_value=(None, {"objects": [item]})):
                report = build(root, "test-run", progress=events.append)
            self.assertEqual({event["phase"] for event in events}, {"checking", "normalizing", "indexing", "inventory", "verifying", "publishing"})
            of_csv = [event for event in events if event["phase"] == "normalizing"]
            self.assertEqual(of_csv[-1]["bytes"], of_csv[-1]["total_bytes"])
            knowledge = Knowledge(root)
            self.assertEqual(report["statistical_observations"], 1)
            self.assertEqual(report["inventory_status"], {"published": 1})
            self.assertEqual(knowledge.query("land")[0]["source_hash"], item["expected_sha256"])
            result = knowledge.statistics("RL", {"area": "Brazil"})
            self.assertEqual(result["items"][0]["fields"]["Value"], "123.400")
            self.assertEqual(result["items"][0]["fields"]["Unit"], "1000 ha")
            self.assertEqual(result["items"][0]["record_number"], 1)
            self.assertEqual(knowledge.verify(), len(report["outputs"]))
            with (knowledge.base / "faostat-RL.sqlite").open("ab") as stream:
                stream.write(b"changed")
            with self.assertRaises(ValueError):
                knowledge.statistics("RL", {})

    def test_pmc_extracts_only_allowed_narrative_with_source_nodes(self):
        metadata = json.dumps({"pmcid": "PMC123", "version": 1, "license_code": "CC BY", "is_pmc_openaccess": True,
                               "is_retracted": False, "xml_url": "s3://pmc-oa-opendata/PMC123.1/PMC123.1.xml?md5=123"}).encode()
        pin = {"path": "data/raw/external/pmc/batch/xml/PMC123.1.xml", "license_name": "CC BY", "expected_md5": "123",
               "url": "https://pmc-oa-opendata.s3.amazonaws.com/PMC123.1/PMC123.1.xml"}
        xml = (b'<article article-type="research-article"><front><article-meta><article-id pub-id-type="pmc">123</article-id>'
               b'<permissions><license><p>https://creativecommons.org/licenses/by/4.0/</p></license></permissions>'
               b'</article-meta></front><body><sec><p>Long-term trial records show variation in cassava availability across farms and seasons.</p>'
               b'<table-wrap><p>Tables should stay in the original document and should not become separate prose.</p></table-wrap>'
               b'<p><inline-formula>Formula text can change meaning if its structure is lost.</inline-formula></p></sec></body></article>')
        pmcid, _, label, body = _document(xml, metadata, pin)
        self.assertEqual((pmcid, label), ("PMC123", "CC-BY-4.0"))
        [(xpath, text)] = list(_paragraphs(body, "/article/body"))
        self.assertEqual(xpath, "/article/body/sec[1]/p[1]")
        self.assertIn("cassava", text)
        with self.assertRaises(ValueError):
            _document(xml.replace(b"/by/", b"/by-nc/"), metadata, pin)
