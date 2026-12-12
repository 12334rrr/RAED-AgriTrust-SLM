"""Normalize approved-scope JATS prose for subsequent source-split review."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache, partial
import hashlib
from itertools import islice
import json
from pathlib import Path
import os
import re
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree as ET

from .acquisition import lease
from .auto_release.licensed_articles import license_uri, URLS
from .auto_release.protocol import high_risk_text, quality_v2_codes_for_text
from .dashboard.raw_display import pmc_fields
from .dashboard.registration import raw_path
from .data_pipeline.contract import file_hash, normalize
from .data_pipeline.inventory import atomic_json
from .data_pipeline.jats import XLINK
from .evaluation_reservations import load_active
from .raw_recovery import pmc_objects
from .project_knowledge import RUN, _write


BASE = Path("data/processed/project-documents")
OMIT = {"fig", "fig-group", "table-wrap", "graphic", "media", "supplementary-material", "permissions",
        "ref-list", "boxed-text", "disp-formula", "inline-formula", "math", "xref", "ext-link"}
RESTRICTED = re.compile(r"all rights reserved|non[- ]commercial|no[- ]derivatives?|\bdata(?:sets?)? only\b", re.I)


@lru_cache(maxsize=1024)
def _check_directory(root, parent):
    raw_path(root, parent + "/.inventory-probe")


def _read(root, pin):
    if not pin:
        raise ValueError("paired_fingerprint_missing")
    rel = pin["path"]
    _check_directory(root, str(Path(rel).parent))
    path = root / rel
    if path.is_symlink() or path.stat().st_size != pin["expected_bytes"]:
        raise ValueError("source_size_or_symlink")
    with path.open("rb") as handle:
        content = handle.read(pin["expected_bytes"] + 1)
    if hashlib.sha256(content).hexdigest() != pin["expected_sha256"]:
        raise ValueError("source_hash_mismatch")
    return content


def _document(xml, metadata, pin):
    fields = pmc_fields(metadata, Path(pin["path"]).with_suffix(".json"), include_title=True)
    record = json.loads(metadata)
    locator = urlsplit(record.get("xml_url", ""))
    if (fields["license_code"] != pin["license_name"] or locator.scheme != "s3"
            or locator.netloc != "pmc-oa-opendata" or locator.path != urlsplit(pin["url"]).path
            or parse_qs(locator.query).get("md5") != [pin["expected_md5"]]):
        raise ValueError("metadata_object_or_license_mismatch")
    if re.search(rb"<!\s*ENTITY|<!DOCTYPE[^>]*\[", xml, re.I):
        raise ValueError("unsafe_xml_declaration")
    article = ET.fromstring(xml)
    if article.tag != "article" or article.get("article-type") not in {"research-article", "review-article", "brief-report"}:
        raise ValueError("out_of_scope_article_type")
    info = article.find("./front/article-meta")
    if info is None:
        raise ValueError("missing_article_metadata")
    ids = {node.get("pub-id-type"): normalize("".join(node.itertext())) for node in info.findall("./article-id")}
    pmcid = fields["pmcid"]
    local_id = ids.get("pmcid") or ids.get("pmc") or ""
    if (local_id.removeprefix("PMC") != pmcid.removeprefix("PMC")
            or (ids.get("doi") and record.get("doi") and ids["doi"].lower() != record["doi"].lower())):
        raise ValueError("article_identity_mismatch")
    declarations = info.findall("./permissions/license")
    if len(declarations) != 1 or declarations != article.findall(".//permissions/license"):
        raise ValueError("mixed_or_missing_article_permissions")
    licence = declarations[0]
    statement = normalize(" ".join(licence.itertext()))
    urls = re.findall(r"https?://[^\s<>\"\)\]]+", statement)
    urls.extend(node.get(XLINK) for node in licence.iter() if node.get(XLINK))
    labels = {license_uri(url.rstrip(".,;")) for url in urls if urlsplit(url.rstrip(".,;")).hostname == "creativecommons.org"}
    if RESTRICTED.search(statement) or len(labels) != 1 or None in labels:
        raise ValueError("unconfirmed_primary_article_license")
    label = labels.pop()
    if label.startswith("CC-BY-") != (fields["license_code"] == "CC BY"):
        raise ValueError("article_and_inventory_license_disagree")
    body = article.find("./body")
    if body is None:
        raise ValueError("missing_body")
    return pmcid, fields, label, body


def _paragraphs(node, path):
    if node.tag in OMIT:
        return
    if node.tag == "p":
        if any(child.tag.split("}")[-1] in (OMIT - {"xref", "ext-link"}) for child in node.iter()):
            return
        text = normalize("".join(node.itertext()))
        if not quality_v2_codes_for_text(text) and not high_risk_text(text):
            yield path, text
        return
    counts = Counter()
    for child in node:
        counts[child.tag] += 1
        yield from _paragraphs(child, f"{path}/{child.tag}[{counts[child.tag]}]")


def _screen(root, pair):
    obj, metadata = pair
    try:
        pmcid, fields, label, body = _document(_read(root, obj), _read(root, metadata), obj)
        return obj, metadata, (pmcid, fields, label, list(_paragraphs(body, "/article/body"))), ""
    except FileNotFoundError:
        reason = "missing_article_or_paired_metadata"
    except (ET.ParseError, UnicodeError, KeyError, TypeError):
        reason = "malformed_or_incomplete_document"
    except ValueError as error:
        reason = str(error) if re.fullmatch(r"[a-z_]+", str(error)) else "unconfirmed_metadata_or_rights"
    return obj, metadata, None, reason


def _reviewed_documents(root, objects, pins):
    def pairs():
        for obj in objects:
            if obj["format"] == "jats":
                path = Path(obj["path"])
                metadata = (path.parent.parent / "metadata" / path.with_suffix(".json").name).as_posix()
                yield obj, pins.get(metadata)

    worker = partial(_screen, root)
    pending = pairs()
    with ProcessPoolExecutor(max_workers=min(os.cpu_count() or 1, 6)) as pool:
        while batch := list(islice(pending, 120)):
            yield from pool.map(worker, batch, chunksize=5)


def prepare_documents(root, run_id, *, progress=lambda event: None):
    if not RUN.fullmatch(run_id):
        raise ValueError("invalid document release version")
    root = Path(root).resolve()
    base = root / BASE
    with lease(root / "data/interim/project-knowledge/_docs.lock"):
        base.mkdir(parents=True, exist_ok=True)
        destination = base / run_id
        if destination.exists():
            raise FileExistsError("document release already exists")
        try:
            load_active(root)
            split_status = "document_families_require_split_binding"
        except (OSError, ValueError, KeyError):
            split_status = "evaluation_reservations_unavailable"
        _, objects = pmc_objects(root, check_local_paths=False)
        pins = {obj["path"]: obj for obj in objects}
        total = sum(obj["format"] == "jats" for obj in objects)
        counts, reasons, identities = Counter(), Counter(), set()
        with TemporaryDirectory(dir=base, prefix=".building-") as pending:
            stage = Path(pending) / run_id
            stage.mkdir()
            with (stage / "paragraphs.jsonl").open("w", encoding="utf-8") as corpus, (stage / "decisions.jsonl").open("w", encoding="utf-8") as audit:
                for obj, metadata, document, reason in _reviewed_documents(root, objects, pins):
                    counts["source_objects"] += 1
                    rel = obj["path"]
                    if document:
                        pmcid, fields, label, paragraphs = document
                        key = (pmcid, fields["version"])
                        if key not in identities and paragraphs:
                            hashes = set()
                            for xpath, text in paragraphs:
                                text_sha = hashlib.sha256(text.encode()).hexdigest()
                                if text_sha in hashes:
                                    counts["duplicate_paragraphs"] += 1
                                    continue
                                hashes.add(text_sha)
                                _write(corpus, {"pmcid": pmcid, "version": fields["version"], "title": fields.get("title"),
                                    "text": text, "text_sha256": text_sha, "licence": label, "licence_url": URLS[label],
                                    "source_url": f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/", "source_hash": obj["expected_sha256"],
                                    "metadata_sha256": metadata["expected_sha256"],
                                    "upstream_locator": {"path": rel, "xpath": xpath}, "state": split_status})
                            counts["clean_documents"] += 1
                            counts["clean_paragraphs"] += len(hashes)
                            identities.add(key)
                            reason = split_status
                        else:
                            reason = "duplicate_version" if key in identities else "no_admissible_paragraphs"
                    reasons[reason] += 1
                    _write(audit, {"path": rel, "state": reason})
                    if counts["source_objects"] % 100 == 0 or counts["source_objects"] == total:
                        progress({"phase": "documents", "completed": counts["source_objects"], "total": total,
                                  "accepted": counts["clean_documents"], "rows": counts["clean_paragraphs"]})
                    if counts["source_objects"] % 5000 == 0:
                        print(f"[documents] {counts['source_objects']} reviewed", flush=True)
            progress({"phase": "verifying", "completed": total, "total": total})
            report = {"run_id": run_id, "status": split_status, "counts": counts, "dispositions": reasons,
                      "indexed": 0, "formal_R1": 0, "outputs": {p.name: file_hash(p) for p in stage.iterdir()}}
            atomic_json(stage / "manifest.json", report)
            stage.rename(destination)
    return report
