"""Deterministic identifiers, loss-aware text normalization and contract checks."""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from pathlib import Path

SCHEMA_VERSION = "unified-agri-v1"
HEX = re.compile(r"[0-9a-f]{64}\Z")
SPACE = re.compile(r"[ \t\r\f\v]+")
WIDTH_TABLE = {i: i - 0xFEE0 for i in range(0xFF01, 0xFF5F)} | {0x3000: 0x20}


def dumps(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value: object) -> str:
    return hashlib.sha256(dumps(value).encode("utf-8")).hexdigest()


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def file_hash(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def normalize(text: str) -> str:
    # Preserve superscripts/subscripts and mathematical glyphs: NFKC alone
    # conflates m²/m2 and H₂O/H2O. Width folding is limited to width variants.
    text = text.translate(WIDTH_TABLE)
    text = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")
    return re.sub(r"\n{3,}", "\n\n", SPACE.sub(" ", text)).strip()


def norm_key(text: str) -> str:
    # Punctuation, Unicode scripts, decimals, signs and negation are semantic.
    # Unit/symbol case is semantic: mM != mm, mW != MW, pH != PH.
    return normalize(text)


def question_key(text: str) -> str:
    """Whitespace and terminal punctuation variants only, never decimal erasure."""
    return re.sub(r"[。.!！?？]+$", "", "".join(normalize(text).split()))


def row_hash(row: dict) -> str:
    return digest({k: v for k, v in row.items() if k != "row_sha256"})


def seal(row: dict) -> dict:
    row["row_sha256"] = row_hash(row)
    return row


def schema_check(value: object, schema: dict, where: str = "$", root: dict | None = None) -> None:
    """Evaluate the JSON Schema subset used by the checked-in v1 schemas.

    No third-party validator or network resolution. Unknown schema keywords
    are rejected when schemas are loaded, rather than silently bypassed.
    """
    root = root or schema
    if "$ref" in schema:
        target = root
        for part in schema["$ref"].removeprefix("#/").split("/"):
            target = target[part]
        schema_check(value, target, where, root)
        return
    types = schema.get("type", [])
    types = [types] if isinstance(types, str) else types
    valid = {"object": isinstance(value, dict), "array": isinstance(value, list),
             "string": isinstance(value, str), "null": value is None,
             "boolean": isinstance(value, bool),
             "integer": isinstance(value, int) and not isinstance(value, bool),
             "number": isinstance(value, (int, float)) and not isinstance(value, bool)}
    if types and not any(valid.get(t, False) for t in types):
        raise ValueError(f"{where}: expected {types}")
    if "enum" in schema and value not in schema["enum"]:
        raise ValueError(f"{where}: invalid enum")
    if "const" in schema and value != schema["const"]:
        raise ValueError(f"{where}: invalid constant")
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            raise ValueError(f"{where}: too short")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            raise ValueError(f"{where}: invalid pattern")
    if isinstance(value, dict):
        missing = set(schema.get("required", [])) - value.keys()
        if missing:
            raise ValueError(f"{where}: missing {sorted(missing)}")
        for key, item in value.items():
            prop = schema.get("properties", {}).get(key)
            if prop is not None:
                schema_check(item, prop, f"{where}.{key}", root)
            elif schema.get("additionalProperties") is False:
                raise ValueError(f"{where}: unknown field {key}")
            elif isinstance(schema.get("additionalProperties"), dict):
                schema_check(item, schema["additionalProperties"], f"{where}.{key}", root)
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            raise ValueError(f"{where}: too few items")
        for i, item in enumerate(value):
            if "items" in schema:
                schema_check(item, schema["items"], f"{where}[{i}]", root)


def load_schema(path: Path) -> dict:
    schema = json.loads(path.read_text(encoding="utf-8"))
    supported = {"$schema", "$defs", "$ref", "title", "description", "type", "required", "properties",
                 "additionalProperties", "enum", "const", "pattern", "items", "minLength", "minItems"}
    def check(node):
        if set(node) - supported:
            raise ValueError("unsupported Schema keywords: " + str(sorted(set(node) - supported)))
        for group in ("properties", "$defs"):
            for child in node.get(group, {}).values():
                check(child)
        for key in ("items", "additionalProperties"):
            if isinstance(node.get(key), dict):
                check(node[key])
    check(schema)
    return schema


def validate_record(row: dict, schema: dict | None = None) -> None:
    if schema is not None:
        schema_check(row, schema)
    for field in ("record_id", "doc_id", "snapshot_id", "source_hash", "original_text_hash", "row_sha256"):
        if not HEX.fullmatch(row.get(field, "")):
            raise ValueError(f"invalid {field}")
    if row.get("schema_version") != SCHEMA_VERSION or row_hash(row) != row["row_sha256"]:
        raise ValueError("contract version or row hash mismatch")
    content, kind = row["content"], row["record_type"]
    if kind == "qa" and not all(content.get(k, "").strip() for k in ("question", "answer")):
        raise ValueError("qa requires nonempty question and answer")
    if kind == "document" and not content.get("text", "").strip():
        raise ValueError("document requires text")
    if kind == "metadata" and not (content.get("title") or row["metadata"].get("identifiers")):
        raise ValueError("metadata requires title or identifiers")
    if row["quality"]["status"] == "expert_verified" and not row["quality"].get("review_refs"):
        raise ValueError("expert_verified requires review evidence")


def validate_chunk(chunk: dict, record: dict, schema: dict | None = None) -> None:
    if schema is not None:
        schema_check(chunk, schema)
    text = record["content"]["text"]
    start, end = chunk["char_start"], chunk["char_end"]
    if not (0 <= start < end <= len(text)) or text[start:end] != chunk["text"]:
        raise ValueError("chunk range/text mismatch")
    if chunk["text_sha256"] != text_hash(chunk["text"]):
        raise ValueError("chunk text hash mismatch")
    expected = digest([record["doc_id"], text_hash(text), chunk["chunker_version"], start, end, chunk["text_sha256"]])
    if expected != chunk["chunk_id"] or chunk["split"] != record["split"]:
        raise ValueError("chunk identity or inherited split mismatch")
