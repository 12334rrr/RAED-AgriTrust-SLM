"""Origin-specific streaming parsers. Documents remain untrusted data."""
from __future__ import annotations

import json
import re
from html.parser import HTMLParser
import xml.etree.ElementTree as ET
from pathlib import Path

from ..ingestion import extract_blocks
from .contract import dumps, digest, normalize, text_hash

DC = "http://purl.org/dc/elements/1.1/"
DCT = "http://purl.org/dc/terms/"
RESOURCE = "{http://purl.org/dc/dcmitype/}BibliographicResource"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"


def iter_json_array(path: Path):
    """Incremental JSON array decoder, retaining at most one item + 64 KiB.

    Other JSON roots are rejected; no arbitrary upstream code is executed.
    """
    decoder = json.JSONDecoder()
    with path.open(encoding="utf-8-sig") as f:
        buf, eof, state = "", False, "open"
        while True:
            buf = buf.lstrip()
            if not buf and not eof:
                block = f.read(65536)
                buf += block
                eof = not block
            buf = buf.lstrip()
            if state == "open":
                if not buf.startswith("["):
                    raise ValueError("expected JSON array")
                buf, state = buf[1:].lstrip(), "first"
                continue
            if state in ("first", "delimiter") and buf.startswith("]"):
                tail = buf[1:]
                while True:
                    if tail.strip():
                        raise ValueError("trailing JSON data")
                    tail = f.read(65536)
                    if not tail:
                        return
            if state == "delimiter":
                if not buf:
                    if eof:
                        raise ValueError("missing closing array")
                    continue
                if not buf.startswith(","):
                    raise ValueError("missing comma")
                buf, state = buf[1:].lstrip(), "value"
                continue
            if buf.startswith("]"):
                raise ValueError("trailing comma in JSON array")
            try:
                value, end = decoder.raw_decode(buf)
            except json.JSONDecodeError:
                if eof:
                    raise ValueError("truncated or invalid JSON array")
                block = f.read(65536)
                buf += block
                eof = not block
                continue
            yield value
            buf, state = buf[end:].lstrip(), "delimiter"


def iter_agris(path: Path, wanted_ids: set[str] | None = None):
    """Namespace checked per-resource yield; completed children are removed."""
    stack, headers, ordinal = [], {}, 0
    with path.open("rb") as handle:
        for event, elem in ET.iterparse(handle, events=("start", "end")):
            if event == "start":
                stack.append(elem)
                continue
            if elem.tag == RESOURCE:
                current_ordinal = ordinal
                ordinal += 1
                if wanted_ids is not None and elem.get(XML_ID, "") not in wanted_ids:
                    elem.clear()
                    stack[-2].remove(elem)
                    stack.pop()
                    continue
                rec = {"record_id": elem.get(XML_ID, ""), "titles": [], "descriptions": [],
                       "languages": [], "identifiers": [], "dates": [], "creators": [],
                       "publishers": [], "rights": [], "subjects": []}
                mapping = {"title": "titles", "description": "descriptions", "language": "languages",
                           "identifier": "identifiers", "date": "dates", "issued": "dates",
                           "creator": "creators", "publisher": "publishers", "rights": "rights",
                           "license": "rights", "subject": "subjects"}
                for child in elem.iter():
                    if not (child.tag.startswith("{" + DC) or child.tag.startswith("{" + DCT)):
                        continue
                    name = child.tag.split("}")[-1]
                    value = "".join(child.itertext()).strip()
                    if value and name in mapping:
                        field = mapping[name]
                        rec[field].append({"text": value, "lang": child.get(XML_LANG)}
                                          if field in ("titles", "descriptions") else value)
                rec["dataset_header"] = dict(headers)
                rec["_source_ordinal"] = current_ordinal
                yield rec
                elem.clear()
                if len(stack) > 1:
                    stack[-2].remove(elem)
            elif len(stack) == 2 and elem.tag != RESOURCE:
                value = "".join(elem.itertext()).strip()
                if value:
                    headers.setdefault(elem.tag.split("}")[-1], []).append(value)
                elem.clear()
                stack[-2].remove(elem)
            stack.pop()


def agris_content(rec: dict) -> tuple[dict, dict, str, str]:
    titles, abstracts = rec["titles"], rec["descriptions"]
    title = titles[0]["text"] if titles else ""
    # Every language and every abstract is preserved, not just the longest.
    text = "\n\n".join(([title] if title else []) + [r["text"] for r in abstracts])
    content = {"title": normalize(title), "text": normalize(text), "question": "", "answer": "",
               "options": {}, "correct_options": []}
    lang = next((a["lang"] for a in abstracts if a.get("lang")), None)
    lang = lang or (rec["languages"][0] if rec["languages"] else None)
    meta = {"language": lang, "language_fields": [{"field": "description", "ordinal": i, "language": a["lang"]}
                                                for i, a in enumerate(abstracts)],
            "titles": titles, "abstracts": abstracts, "dates": rec["dates"],
            "identifiers": rec["identifiers"], "creators": rec["creators"],
            "publisher": rec["publishers"] or rec["dataset_header"].get("publisher", []),
            "license_declarations": rec["rights"] + rec["dataset_header"].get("license", []),
            "dataset_header": rec["dataset_header"], "subjects": rec["subjects"],
            "evidence_class": "research_abstract" if abstracts else "bibliographic_metadata"}
    return content, meta, "document" if abstracts else "metadata", text


def mxode_qa(row: dict, columns: dict) -> tuple[str, str, str]:
    for key in ("question", "answer", "upstream_id"):
        column = columns[key]
        if column not in row or not isinstance(row[column], str):
            raise ValueError(f"mxode missing/nonstring column {column}")
    return row[columns["question"]], row[columns["answer"]], row[columns["upstream_id"]]


def option_map(row: dict) -> dict[str, str]:
    options = row.get("options")
    if isinstance(options, dict):
        return {str(k): normalize(str(v)) for k, v in options.items() if v is not None}
    if isinstance(options, list):
        return {chr(65 + i): normalize(str(v)) for i, v in enumerate(options) if v is not None}
    return {c: normalize(str(row.get(f"Option {c}", row.get(c))))
            for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if row.get(f"Option {c}", row.get(c)) is not None}


def benchmark_content(row: dict, dataset: str) -> tuple[dict, dict, str, str]:
    if not isinstance(row, dict):
        raise ValueError("QA row must be object")
    if dataset == "KrishokChat" and "harmful_prompt" in row:
        q, a = row["harmful_prompt"], row.get("safe_response", "")
    elif dataset == "KrishokChat" and "incomplete_query" in row:
        q, a = row["incomplete_query"], row.get("requery_response", "")
    else:
        q = row.get("question", row.get("Question", ""))
        a = row.get("answer", row.get("Answer", row.get("answers", row.get("gold_answer", row.get("ground_truth", "")))))
    if isinstance(a, list):
        a = "；".join(str(v) for v in a)
    if not isinstance(q, str) or not isinstance(a, str) or not q.strip() or not a.strip():
        raise ValueError("missing/nonstring/empty QA text")
    options = option_map(row)
    raw_gold = a
    probe = re.sub(r"[\s,+&、，;；]", "", a).upper()
    keys = list(probe) if options and re.fullmatch(r"[A-Z]+", probe) else []
    correct = keys if keys and all(k in options for k in keys) else []
    if correct:
        a = "；".join(options[k] for k in correct)
    elif options and re.fullmatch(r"[A-H]{1,4}", probe) and not any(v == normalize(a) for v in options.values()):
        raise ValueError("mcq_gold_unknown_option_key")
    content = {"title": "", "question": normalize(q), "answer": normalize(a),
               "options": options, "correct_options": correct,
               "text": normalize("问：" + q + "\n答：" + a)}
    meta = {"raw_gold": raw_gold, "dataset": dataset, "benchmark_or_eval_origin": True,
            "requires_image": bool(row.get("images") or row.get("attachments")) or dataset.startswith("AgMMU"),
            "language": "bn" if dataset == "KrishokChat" else None,
            "upstream_metadata": row.get("metadata", {}), "qtype": row.get("qtype", row.get("question_type")),
            "evidence_class": "unverified_qa"}
    meta["crop"] = [row["source_crop"]] if isinstance(row.get("source_crop"), str) and row["source_crop"].strip() else []
    meta["region"] = [row[k] for k in ("state", "county") if isinstance(row.get(k), str) and row[k].strip()]
    meta["growth_stage"] = []
    return content, meta, "qa", "问：" + q + "\n答：" + raw_gold


class _XinjiangArticle(HTMLParser):
    """Exact CMS container with offsets into the untouched HTML snapshot."""
    def __init__(self, raw):
        super().__init__(convert_charrefs=False)
        self.offsets, self.depth, self.spans, self.meta = [0], 0, [], {}
        self.offsets.extend(m.end() for m in re.finditer("\n", raw))
        self.raw = raw

    def _absolute_offset(self):
        line, column = self.getpos()
        return self.offsets[line - 1] + column

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta" and (attrs.get("name") or "").lower() in ("articletitle", "pubdate", "contentsource"):
            self.meta[attrs["name"].lower()] = attrs.get("content")
        if tag == "div":
            if self.depth:
                self.depth += 1
            elif "detail-content" in (attrs.get("class") or "").split():
                self.depth = 1
                self.start = self._absolute_offset() + len(self.get_starttag_text())

    def handle_endtag(self, tag):
        if tag == "div" and self.depth:
            self.depth -= 1
            if not self.depth:
                self.spans.append((self.start, self._absolute_offset()))

    def article(self):
        self.feed(self.raw)
        self.close()
        if self.depth or len(self.spans) != 1:
            raise ValueError("xinjiang_article_container_missing_ambiguous_or_unclosed")
        start, end = self.spans[0]
        return self.raw[start:end], {"parser_profile": "xinjiang-gov-article-v1",
                                    "html_body_span": {"start": start, "end": end,
                                                       "coordinate_system": "original_html_unicode_characters"},
                                    "published_at": self.meta.get("pubdate"),
                                    "publisher": self.meta.get("contentsource"),
                                    "article_title": self.meta.get("articletitle")}


def html_content(path: Path, url: str | None, fetched_at: str | None, *, profile=None):
    raw_bytes = path.read_bytes()
    # Crawl snapshots are UTF-8; a non-UTF8 document needs an explicit decoder.
    raw = raw_bytes.decode("utf-8")
    extra, body = {}, raw
    if profile is not None:
        if profile != "xinjiang-gov-article-v1":
            raise ValueError("unsupported_html_parser_profile")
        body, extra = _XinjiangArticle(raw).article()
    doc = extract_blocks(body, doc_id=text_hash(raw), source_url=url or "unresolved-local-snapshot",
                         fetched_at=fetched_at or "unknown", min_chars=1, skip_chrome=profile is None)
    if profile:
        doc.title = extra.get("article_title") or doc.title
    blocks, offset = [], 0
    for b in doc.blocks:
        t = normalize(b.text)
        if not t:
            continue
        blocks.append({"start": offset, "end": offset + len(t), "title_path": list(b.title_path),
                       "paragraph": b.order})
        offset += len(t) + 1
    text = "\n".join(normalize(b.text) for b in doc.blocks if normalize(b.text))
    content = {"title": doc.title, "text": text, "question": "", "answer": "",
               "options": {}, "correct_options": []}
    meta = {"canonical_url": url, "fetched_at": fetched_at, "publisher": None, **extra,
            "blocks": blocks, "trace_status": "traceable" if url else "trace_pending",
            "evidence_class": "unreviewed_web_document"}
    return content, meta, "document", raw


def work_keys(content: dict, meta: dict, upstream_id: str, dataset: str) -> list[str]:
    keys = []
    for identifier in meta.get("identifiers", []):
        match = re.search(r"10\.\d{4,9}/\S+", identifier, re.I)
        if match:
            keys.append("doi:" + match.group().rstrip(".,)").lower())
    if meta.get("canonical_url"):
        keys.append("url:" + meta["canonical_url"].split("#", 1)[0])
    if content.get("question"):
        keys.append("question:" + text_hash(normalize(content["question"]).casefold()))
    elif content.get("title") and len(content["title"]) >= 20:
        keys.append("title:" + text_hash(normalize(content["title"]).casefold()))
    if upstream_id:
        keys.append("origin:" + dataset + ":" + upstream_id)
    return sorted(set(keys)) or ["content:" + digest(content)]


def upstream_identifier(row: dict) -> str:
    for field in ("id", "item_id", "row_id", "faq-id", "safety_id"):
        value = row.get(field)
        if isinstance(value, (str, int)) and not isinstance(value, bool) and str(value).strip():
            return str(value)
    return ""


def iter_source(root: Path, entry: dict, cfg: dict, web_links: dict, selected_xml_ids=None):
    path = root / entry["path"]
    adapter, dataset = entry["adapter"], entry.get("dataset", entry["adapter"])
    if adapter == 'jats_xml':
        from .jats import read, content
        r = read(path)
        yield 0, r, r['ids'].get('doi') or r['ids'].get('pmc') or r['ids'].get('pmcid'), content
    elif adapter == "wikimedia_xml":
        from functools import partial
        from .mediawiki import agricultural_pages, content
        for i, r in enumerate(agricultural_pages(path, cfg, entry['language'])):
            yield i, r, r['page_id'], partial(content, language=entry['language'])
    elif adapter == "agris":
        for r in iter_agris(path, selected_xml_ids):
            yield r["_source_ordinal"], r, r["record_id"], agris_content
    elif adapter == "mxode":
        import pyarrow.parquet as pq
        cols = cfg["inputs"]["mxode_columns"]
        pf = pq.ParquetFile(path)
        if not set(cols.values()) <= set(pf.schema_arrow.names):
            raise ValueError("Mxode schema missing required columns")
        i = 0
        for batch in pf.iter_batches(batch_size=cfg["execution"]["parquet_batch_rows"], columns=list(cols.values()), use_threads=False):
            for r in batch.to_pylist():
                yield i, r, str(r.get(cols["upstream_id"], "")), None
                i += 1
    elif adapter == "html":
        yield 0, web_links.get(entry["path"], []), entry["sha256"], None
    elif adapter == "json_array":
        for i, r in enumerate(iter_json_array(path)):
            yield i, r, upstream_identifier(r) if isinstance(r, dict) else "", None
    elif adapter == "jsonl":
        with path.open(encoding="utf-8-sig") as handle:
            for i, line in enumerate(handle):
                if not line.strip():
                    continue
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    r = {"__parse_error__": "invalid_json_line", "raw_line": line}
                yield i, r, upstream_identifier(r) if isinstance(r, dict) else "", None
    else:
        raise ValueError(f"unsupported adapter {adapter}")
