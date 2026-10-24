"""Immutable input discovery, hashes and explicit asset roles."""
from __future__ import annotations

import json
import os
import platform
import sqlite3
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from . import PIPELINE_VERSION
from .adapters import iter_agris, iter_json_array
from .contract import digest, file_hash


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def atomic_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".partial")
    with tmp.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(value, f, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def runtime():
    try:
        import pyarrow
        arrow = pyarrow.__version__
    except ImportError:
        arrow = None
    return {"python": sys.version, "executable": sys.executable, "pyarrow": arrow,
            "sqlite": sqlite3.sqlite_version, "platform": platform.platform()}


def code_state(root: Path) -> dict:
    sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True).stdout.strip()
    diff = subprocess.run(["git", "diff", "--binary", "HEAD"], cwd=root, capture_output=True, check=True).stdout
    paths = list((root / "src/raed_agritrust/data_pipeline").glob("*.py"))
    paths += [root / "src/raed_agritrust/sources.py", root / "src/raed_agritrust/cli.py", root / "src/raed_agritrust/ingestion.py",
              root / "src/raed_agritrust/evaluation.py", root / "src/raed_agritrust/evalset.py"]
    paths += list((root / "docs/data").glob("*.schema.json"))
    files = {p.relative_to(root).as_posix(): file_hash(p) for p in paths if p.exists()}
    return {"git_sha": sha, "dirty_diff_sha256": __import__("hashlib").sha256(diff).hexdigest(),
            "processing_files": files, "processing_sha256": digest(files), "version": PIPELINE_VERSION}


def classify(path: Path, root: Path, cfg: dict) -> dict:
    rel = path.relative_to(root).as_posix()
    result = {"path": rel, "role": "excluded_support_asset", "exclusion_reason": "upstream_code_license_figure_or_metadata"}
    typed = [s for s in cfg['inputs'].get('typed_inputs',[]) if s.get('path')==rel]
    if typed:
        if len(typed)!=1 or typed[0].get('adapter') not in {'wikimedia_xml', 'jats_xml'}:
            raise ValueError('unknown or duplicate typed input specification')
        return {**typed[0], 'role':'primary', 'path':rel}
    if rel.startswith(cfg["inputs"]["agris_xml_root"] + "/") and path.suffix.lower() == ".xml":
        result.update(role="primary", adapter="agris", dataset="AGRIS-ODS",
                      source_url="https://agris.fao.org/agris_ods/", revision="local_snapshot", original_split="unassigned")
    elif rel == cfg["inputs"]["mxode_parquet"]:
        result.update(role="primary", adapter="mxode", dataset="Mxode", revision="local_snapshot",
                      source_url="https://huggingface.co/datasets/Mxode/Chinese-QA-AFAF", original_split="unknown")
    elif rel.startswith(cfg["inputs"]["web_snapshots_root"] + "/"):
        result.update(role="primary", adapter="html", dataset="CrawledWeb", revision="local_snapshot", original_split="unassigned")
    else:
        for spec in cfg["inputs"]["additional_datasets"]:
            if any(path.match(pattern) for pattern in spec["patterns"]):
                result.update(spec)
                result.update(role="primary", adapter="jsonl" if path.suffix == ".jsonl" else "json_array",
                              original_split=path.stem)
                result.pop("patterns", None)
                break
        if result["role"] != "primary" and path.suffix.lower() in (".json", ".jsonl", ".xml", ".parquet"):
            if any(s in rel for s in ("/scoring_eval_pipeline/", "/train/data/")):
                result.update(role="diagnostic", exclusion_reason="upstream_derived_scoring_or_training_artifact")
            elif not any(t in path.name.lower() for t in ("schema", "api", "slots", "taxonomy", "info")):
                result.update(role="unhandled_data_asset", exclusion_reason="no_verified_source_adapter")
        if path.name.endswith(".tar.gz"):
            result.update(role="archive_duplicate", exclusion_reason="extracted_dataset_is_primary_archive_not_double_counted")
        if path.suffix.lower() in (".pdf", ".png", ".xlsx"):
            result.update(role="non_consultation_support_asset", exclusion_reason="upstream_research_figure_or_distribution_chart_no_ocr")
    if result["role"] == "primary":
        result.pop("exclusion_reason", None)
    return result


def discover(root: Path, cfg: dict):
    root = root.resolve()
    selected = cfg["inputs"].get("selected_paths")
    if selected is not None:
        # A batch binds exact raw files, never a glob or an implicit full scan.
        if (not isinstance(selected, list) or not selected or
                not all(isinstance(rel, str) for rel in selected) or len(set(selected)) != len(selected)):
            raise ValueError("selected_paths must be a nonempty unique list")
        for rel in sorted(selected):
            path = root / rel
            if (not isinstance(rel, str) or "\\" in rel or
                    not rel.startswith("data/raw/") or ".." in Path(rel).parts or
                    Path(rel).as_posix() != rel or any(p.is_symlink() for p in (path, *path.parents)) or
                    not path.resolve().is_relative_to((root / "data/raw").resolve()) or
                    not path.is_file()):
                raise ValueError("selected input must be an existing regular data/raw file: " + str(rel))
            entry = classify(path, root, cfg)
            if entry["role"] != "primary":
                raise ValueError("selected input has no verified adapter: " + rel)
            yield path, entry
        # Only configured logs and ledgers belong to a scoped batch's binding.
        for role, key in (("provenance_log", "provenance_logs"), ("source_ledger", "source_ledgers")):
            refs = cfg["inputs"].get(key, [])
            if not isinstance(refs, list) or not all(isinstance(rel, str) for rel in refs):
                raise ValueError("batch support paths must be a list of strings")
            prefix = "data/manifests/" if role == "source_ledger" else "data/interim/"
            for rel in sorted(set(refs)):
                path = root / rel
                if (not rel.startswith(prefix) or "\\" in rel or ".." in Path(rel).parts or
                        Path(rel).as_posix() != rel or not path.resolve().is_relative_to(root.resolve()) or
                        any(p.is_symlink() for p in (path, *path.parents)) or not path.is_file()):
                    raise ValueError("invalid batch support file: " + str(rel))
                yield path, {"path": rel, "role": role}
        return
    files = [p for p in (root / "data/raw").rglob("*") if p.is_file() and ".git" not in p.parts]
    extras = [root / cfg["inputs"]["benchmark_qa_pool"]]
    extras += list((root / "data/interim").glob("*.json*"))
    extras += list((root / "data/interim").glob("*.xml"))
    for directory in ("data/kb", "data/eval", "data/quarantine/first-batch", "data/processed", "data/fixtures"):
        extras += [p for p in (root / directory).rglob("*") if p.is_file() and "full-unification" not in p.parts]
    extras += [p for p in (root / "data/manifests").glob("sources.*.json") if "example" not in p.name]
    for path in sorted(set(files + [p for p in extras if p.exists()]), key=lambda p: p.as_posix()):
        rel = path.relative_to(root).as_posix()
        if rel.startswith("data/raw/"):
            entry = classify(path, root, cfg)
        else:
            entry = {"path": rel, "role": "diagnostic", "exclusion_reason": "derived_not_independent_source"}
            if rel.startswith("data/manifests/"):
                entry["role"] = "source_ledger"
            elif path.name.startswith(("crawl-log", "fetch-log")):
                entry["role"] = "provenance_log"
            elif rel.startswith("data/fixtures/"):
                entry["role"] = "synthetic_fixture"
        yield path, entry


def verify_inputs(root: Path, manifest: dict, *, rehash: bool):
    for entry in manifest["files"]:
        p = root / entry["path"]
        s = p.stat()
        if s.st_size != entry["bytes"] or s.st_mtime_ns != entry["mtime_ns"]:
            raise ValueError("input changed: " + entry["path"])
        if rehash and file_hash(p) != entry["sha256"]:
            raise ValueError("input hash changed: " + entry["path"])


def inventory(root: Path, cfg: dict, destination: Path) -> dict:
    if destination.exists():
        result = json.loads(destination.read_text(encoding="utf-8"))
        verify_inputs(root, result, rehash=True)
        return result
    files, counts = [], Counter()
    for i, (path, entry) in enumerate(discover(root, cfg)):
        before = path.stat()
        entry.update(bytes=before.st_size, mtime_ns=before.st_mtime_ns, sha256=file_hash(path))
        if entry.get('adapter') == 'jats_xml':
            from .jats import read, content
            content(read(path))
            entry['parsed_records'] = 1
        elif entry.get('adapter') == 'wikimedia_xml':
            from .mediawiki import agricultural_pages, SELECTION_VERSION
            selection_counts = {}
            entry['parsed_records'] = sum(1 for _ in agricultural_pages(path, cfg, entry['language'], selection_counts))
            entry['selection_counts'] = selection_counts
            entry['selection_version'] = SELECTION_VERSION
            entry['selection_unit'] = 'main_namespace_nonredirect_agricultural_candidates_by_body_rules'
        elif entry.get("adapter") == "agris":
            try:
                entry["parsed_records"] = sum(1 for _ in iter_agris(path))
            except Exception as exc:
                entry["inventory_parse_error"] = type(exc).__name__ + ": " + str(exc)[:200]
        elif entry.get("adapter") == "mxode":
            import pyarrow.parquet as pq
            pf = pq.ParquetFile(path)
            entry.update(parsed_records=pf.metadata.num_rows, columns=pf.schema_arrow.names)
        elif entry.get("adapter") == "html":
            entry["parsed_records"] = 1
        elif entry.get("adapter") in ("json_array", "jsonl"):
            try:
                if entry["adapter"] == "jsonl":
                    with path.open(encoding="utf-8") as f:
                        entry["parsed_records"] = sum(1 for line in f if line.strip())
                else:
                    entry["parsed_records"] = sum(1 for _ in iter_json_array(path))
            except Exception as exc:
                entry["inventory_parse_error"] = type(exc).__name__ + ": " + str(exc)[:200]
        after = path.stat()
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise ValueError("concurrent input writer: " + entry["path"])
        files.append(entry)
        counts[entry["role"]] += 1
        if i % 500 == 0:
            print(f"inventory files={i + 1}", flush=True)
    web = [e for e in files if e.get("adapter") == "html"]
    result = {"schema_version": "input-manifest-v1", "generated_at": now(), "client_date": cfg["execution"]["client_date"],
              "files": files, "asset_roles": dict(counts), "runtime": runtime(), "code": code_state(root),
              "config_sha256": digest(cfg), "seed": cfg["execution"]["seed"],
              "count_units": {"agris": "namespace_parsed_BibliographicResource", "mxode": "parquet_rows",
                              "web": "physical_snapshots_and_unique_sha256", "qa": "raw_array_or_jsonl_entries"},
              "web_physical_snapshots": len(web), "web_unique_snapshots": len({e["sha256"] for e in web})}
    result["input_sha256"] = digest([{k: e.get(k) for k in ("path", "bytes", "sha256", "role", "adapter")} for e in files])
    atomic_json(destination, result)
    print("inventory complete", dict(counts), flush=True)
    return result


def load_web_links(root: Path, manifest: dict):
    result = {}
    for entry in manifest["files"]:
        if entry["role"] != "provenance_log":
            continue
        with (root / entry["path"]).open(encoding="utf-8") as f:
            for line in f:
                row = json.loads(line)
                if row.get("snapshot"):
                    rel = row["snapshot"].replace("\\", "/")
                    result.setdefault(rel, []).append(row)
    return result
