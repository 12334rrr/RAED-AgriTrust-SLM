"""Local catalogue classification and narrow, version-bound display rules."""
from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess

DISPLAY_MANIFEST = "data/manifests/dashboard-raw-display.json"
DISPLAY_SCHEMA = "dashboard-raw-display-v1"
MAX_METADATA_BYTES = 32768

_TYPE_SUFFIXES = {
    "json": {".json", ".jsonl", ".ndjson"},
    "xml": {".xml", ".rdf", ".owl", ".nt", ".ttl", ".n3"},
    "web": {".html", ".htm", ".shtml", ".php", ".jsp"},
    "table": {".csv", ".tsv", ".xlsx", ".xls", ".ods", ".parquet"},
    "document": {".pdf", ".doc", ".docx", ".odt", ".rtf", ".epub", ".pptx"},
    "image": {".png", ".jpg", ".jpeg", ".webp", ".gif", ".tif", ".tiff", ".svg"},
    "archive": {".zip", ".gz", ".bz2", ".xz", ".tar", ".tgz", ".rar", ".7z", ".zst"},
    "text": {".txt", ".md", ".log", ".text"},
    "code": {".py", ".sh", ".js", ".css", ".ini", ".cfg", ".yaml", ".yml", ".toml"},
}
_TYPE_BY_SUFFIX = {suffix: kind for kind, suffixes in _TYPE_SUFFIXES.items() for suffix in suffixes}
_BENCHMARKS = (
    ("AgMMU", "agmmu"), ("AgriEval", "agrieval"), ("YanPioneer-", "agrieval"),
    ("The_Crop", "the-crop"), ("RenqiChen-", "the-crop"),
    ("LIVED", "lived"), ("llmlivestock-", "lived"),
)
_RESTRICTED_FAMILIES = {
    "agmmu", "agrieval", "agribench", "the-crop", "lived", "hf", "peqqs-15631486",
    "discovered", "hse", "standards", "chinapesticide", "openstd", "cropdp-kg",
    "mxode-chinese-qa-afaf.parquet",
}


def source_family(path: Path) -> str:
    first, *remaining = path.parts
    if first == "external" and remaining:
        return remaining[0].split("-2026", 1)[0]
    if first == "pipeline-download" and remaining:
        return "hse" if remaining[0].startswith("hse-") else remaining[0]
    for prefix, family in _BENCHMARKS:
        if first.startswith(prefix):
            return family
    return first


def file_type(path: Path) -> str:
    if path.name.upper().startswith(("LICENSE", "COPYING", "NOTICE")):
        return "text"
    return _TYPE_BY_SUFFIX.get(path.suffix.lower(), "other")


def excluded_name(name: str) -> bool:
    return (name in {".DS_Store", "Thumbs.db", "desktop.ini"}
            or name.endswith((".part", ".tmp", ".lock", ".partial", "-partial", ".part.json")))


def scope_label(family: str, dataset: str) -> str:
    if "[隔离" in dataset:
        return "隔离"
    if "[评测" in dataset or family in {"agmmu", "agrieval", "agribench", "the-crop", "lived", "peqqs-15631486"}:
        return "评测侧"
    return "用途待核" if family in _RESTRICTED_FAMILIES else ""


def historical_entries(root: Path, *, preview_paths=()) -> dict:
    manifest = root / "data/manifests/dashboard-raw-extensions.json"
    command = ["git", "show", "HEAD:data/manifests/dashboard-raw-extensions.json"]
    if not manifest.is_file():
        payload = subprocess.check_output(command, cwd=root, stderr=subprocess.DEVNULL, timeout=10)
        return {entry["path"]: entry for entry in json.loads(payload)["files"]}
    entries = {entry["path"]: entry for entry in json.loads(manifest.read_bytes())["files"]}
    missing = set(preview_paths).difference(entries)
    if missing:
        # An append after local manifest cleanup can leave a small runtime
        # manifest. Preserve the committed proof for already approved previews.
        try:
            frozen = subprocess.check_output(command, cwd=root, stderr=subprocess.DEVNULL, timeout=10)
            entries.update((entry["path"], entry) for entry in json.loads(frozen)["files"]
                           if entry["path"] in missing)
        except (OSError, ValueError, KeyError, subprocess.SubprocessError):
            pass
    return entries


def pmc_fields(body: bytes, path: Path) -> dict:
    """Return only licensed public identifiers/version fields from one S3 record."""
    if len(body) > MAX_METADATA_BYTES:
        raise ValueError("PMC 元数据超出大小限制。")
    row = json.loads(body)
    if not isinstance(row, dict):
        raise ValueError("PMC 元数据类型不符。")
    pmcid, version = row.get("pmcid"), row.get("version")
    if (not isinstance(pmcid, str) or not re.fullmatch(r"PMC[0-9]{1,12}", pmcid)
            or type(version) is not int or version < 1 or path.name != f"{pmcid}.{version}.json"
            or row.get("is_pmc_openaccess") is not True or row.get("is_retracted") is not False
            or row.get("license_code") not in {"CC BY", "CC0"}):
        raise ValueError("PMC 元数据未满足身份、许可和撤稿检查。")
    result = {key: row[key] for key in ("pmcid", "version", "license_code", "is_pmc_openaccess", "is_retracted")}
    for key, pattern in (("pmid", r"[0-9]{1,12}"), ("doi", r"10\.[0-9]{4,9}/[^\s<>]{1,180}")):
        value = row.get(key)
        if isinstance(value, str) and re.fullmatch(pattern, value):
            result[key] = value
    return result
