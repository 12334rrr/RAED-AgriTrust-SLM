"""Build and serve a local agricultural statistics and food reference library."""
from __future__ import annotations

from collections import Counter
from contextlib import closing
import csv
from decimal import Decimal
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

from .acquisition import lease
from .archives import zip_members
from .auto_release.index_v2 import ShardedBM25Index, build_sharded_index
from .dashboard.pipeline_download import build_plan
from .dashboard.raw_display import excluded_name, file_type, scope_label, source_family
from .dashboard.registration import raw_path
from .data_pipeline.contract import digest, file_hash, normalize
from .data_pipeline.inventory import atomic_json
from .statistics_assets import build_table, query_table


SCHEMA = "project-knowledge-v1"
BASE = Path("data/processed/project-knowledge")
POLICY = Path("configs/data/project-knowledge.json")
RUN = re.compile(r"[a-z0-9][a-z0-9-]{2,80}")
ZIP_BUDGET = 1 << 30
STAT_FIELDS = {"area": "Area", "item": "Item", "element": "Element", "year": "Year"}
NOTICE = "本机统计与食品成分参考。保留发布机构、版本、原始行、单位和标记。下游训练暂未纳入。"


def _write(stream, row):
    stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")


def _assets(root, matrix):
    seen = set()
    for entry in matrix["sources"]:
        for object_id in entry["objects"]:
            _, plan = build_plan(root, entry["source"], object_id)
            [obj] = plan["objects"]
            if (obj["path"] in seen or obj["format"] != "zip" or not obj.get("expected_sha256")
                    or not obj.get("expected_bytes")):
                raise ValueError("knowledge inputs require unique, frozen ZIP sources")
            seen.add(obj["path"])
            yield {"id": object_id, "adapter": entry["adapter"], "path": obj["path"],
                   "title": obj["dataset"].split(" [", 1)[0], "source_url": obj["url"],
                   "version": obj["dashboard_version"], "sha256": obj["expected_sha256"],
                   "bytes": obj["expected_bytes"], **{k: entry[k] for k in ("publisher", "licence", "licence_url")}}


def source_policy(root):
    matrix = json.loads((root / POLICY).read_text())
    if matrix.get("schema") != "project-knowledge-inputs-v1":
        raise ValueError("unsupported knowledge source policy")
    return matrix


def _foundation(db, path, asset, progress):
    with ZipFile(path) as archive:
        files = [entry for entry in zip_members(archive, 32 << 20) if entry.filename.endswith(".json")]
        if len(files) != 1:
            raise ValueError("expected one Foundation Foods JSON member")
        member = files[0].filename
        progress({"phase": "normalizing", "member": member, "rows": 0})
        rows = json.loads(archive.read(files[0]), parse_float=Decimal)["FoundationFoods"]
    counts = Counter()
    for position, row in enumerate(rows):
        if row is None:
            counts["empty_source_rows"] += 1
            continue
        description = normalize(row["description"])
        if not description or type(row["fdcId"]) is not int or row.get("dataType") != "Foundation":
            raise ValueError("invalid Foundation Foods identity")
        nutrients = []
        for item in row["foodNutrients"]:
            nutrient, amount = item.get("nutrient", {}), item.get("amount")
            if (not nutrient.get("name") or not nutrient.get("unitName")
                    or type(amount) not in (int, Decimal) or not Decimal(amount).is_finite()):
                counts["unusable_nutrient_rows"] += 1
                continue
            nutrients.append({"id": nutrient.get("id"), "name": normalize(nutrient["name"]),
                              "amount": str(amount), "unit": nutrient["unitName"]})
        record = {"fdc_id": row["fdcId"], "description": description,
                  "publication_date": row.get("publicationDate"), "nutrients": nutrients,
                  "upstream_locator": {"path": asset["path"], "member": member,
                                       "json_pointer": f"/FoundationFoods/{position}"}}
        db.execute("INSERT INTO foods VALUES (?,?,?)", (asset["id"], row["fdcId"], json.dumps(record, ensure_ascii=False)))
        counts["foods"] += 1
        counts["nutrients"] += len(nutrients)
    progress({"phase": "normalizing", "member": member, "rows": len(rows)})
    return dict(counts)


def _inventory(root, directory, outcomes):
    counts = Counter()
    sources = {}
    raw = root / "data/raw"
    with (directory / "inventory.jsonl").open("w", encoding="utf-8") as stream:
        for folder, dirs, names in os.walk(raw):
            dirs.sort()
            for filename in sorted(names):
                path = Path(folder) / filename
                try:
                    info = path.lstat()
                except FileNotFoundError:
                    continue
                if not stat.S_ISREG(info.st_mode):
                    continue
                rel = path.relative_to(root).as_posix()
                family = source_family(path.relative_to(raw))
                state = outcomes.get(rel)
                if state is None:
                    if excluded_name(filename):
                        state = "temporary_or_partial"
                    elif scope_label(family, "") == "评测侧":
                        state = "evaluation_only"
                    else:
                        state = "awaiting_source_review_or_adapter"
                counts[state] += 1
                sources.setdefault(family, Counter())[state] += 1
                _write(stream, {"path": rel, "bytes": info.st_size, "family": family,
                                "type": file_type(path), "status": state})
    return dict(counts), sources


def _publish(root, stage, matrix, run_id, progress):
    published, rejected, outcomes = {}, [], {}
    assets = list(_assets(root, matrix))

    def emit(phase, completed, **fields):
        progress({"phase": phase, "completed": completed, "total": len(assets),
                  "accepted": len(published), "rejected": len(rejected), **fields})

    with closing(sqlite3.connect(stage / "reference.sqlite")) as db:
        db.execute("CREATE TABLE foods (edition TEXT, id INTEGER, payload TEXT, PRIMARY KEY (edition,id))")
        db.execute("CREATE TABLE cards (cid TEXT PRIMARY KEY, payload TEXT)")
        for offset, asset in enumerate(assets):
            key = asset["id"]
            emit("checking", offset, asset=key)

            def member_progress(event):
                emit(event["phase"], offset, asset=key, **{k: v for k, v in event.items() if k != "phase"})
            if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]{1,80}", key):
                raise ValueError("invalid approved knowledge object ID")
            path = raw_path(root, asset["path"])
            if not path.is_file():
                rejected.append({"id": key, "reason": "not_downloaded"})
                continue
            if path.stat().st_size != asset["bytes"] or file_hash(path) != asset["sha256"]:
                rejected.append({"id": key, "reason": "source_fingerprint_mismatch"})
                outcomes[asset["path"]] = "source_fingerprint_mismatch"
                continue
            print(f"[clean] {key}", flush=True)
            if asset["adapter"] not in {"faostat", "foundation"}:
                raise ValueError("unknown knowledge adapter")
            table = stage / f"faostat-{key}.sqlite"
            db.execute("SAVEPOINT source")
            try:
                if asset["adapter"] == "faostat":
                    result = build_table(path, table, expanded_max=ZIP_BUDGET, progress=member_progress)
                    if result["invalid_numeric_values"]:
                        raise ValueError(f"non-numeric observations in {key}")
                    asset.update(table=table.name, observations=result["observation_rows"], rows=result["rows"],
                                 invalid_numeric_values=result["invalid_numeric_values"])
                else:
                    asset.update(_foundation(db, path, asset, member_progress))
            except (ValueError, KeyError, TypeError, BadZipFile, csv.Error, sqlite3.IntegrityError) as error:
                db.execute("ROLLBACK TO source")
                db.execute("RELEASE source")
                table.unlink(missing_ok=True)
                table.with_suffix(".sqlite.part").unlink(missing_ok=True)
                rejected.append({"id": key, "reason": "source_failed_cleaning", "detail": type(error).__name__})
                outcomes[asset["path"]] = "source_failed_cleaning"
                continue
            db.execute("RELEASE source")
            if file_hash(path) != asset["sha256"]:
                raise ValueError("source changed while cleaning")
            published[key] = asset
            outcomes[asset["path"]] = "published"
        if not published:
            emit("checking", len(assets))
            raise ValueError("no approved and byte-verified source files are available")
        emit("indexing", len(assets))
        editions = sorted(key for key, asset in published.items() if asset["adapter"] == "foundation")
        current = editions[-1] if editions else ""
        with (stage / "knowledge.jsonl").open("w", encoding="utf-8") as stream:
            for key, asset in published.items():
                if asset["adapter"] == "faostat":
                    _card(db, stream, key, asset["title"], asset, {"dataset": key})
            for food_id, payload in db.execute("SELECT id,payload FROM foods WHERE edition=? ORDER BY id", (current,)):
                food = json.loads(payload)
                text = f"{food['description']} — USDA Foundation Foods (FDC {food_id})"
                _card(db, stream, f"food-{food_id}", text, published[current],
                      {"dataset": current, "fdc_id": food_id, "upstream_locator": food["upstream_locator"]})
        db.commit()
        card_count = db.execute("SELECT count(*) FROM cards").fetchone()[0]
    corpus = stage / "knowledge.jsonl"
    build_sharded_index(corpus, stage / "index", corpus_sha256=file_hash(corpus), n_shards=4, log=lambda _: None)
    emit("inventory", len(assets))
    states, families = _inventory(root, stage, outcomes)
    emit("verifying", len(assets))
    outputs = {p.relative_to(stage).as_posix(): {"bytes": p.stat().st_size, "mtime_ns": p.stat().st_mtime_ns, "sha256": file_hash(p)}
               for p in sorted(stage.rglob("*")) if p.is_file()}
    report = {"schema": SCHEMA, "run_id": run_id, "status": "ready", "notice": NOTICE,
              "inputs": published, "skipped_inputs": rejected, "inventory_status": states, "families": families,
              "reference_cards": card_count, "latest_foundation": current,
              "statistical_observations": sum(c.get("observations", 0) for c in published.values()),
              "index_scope": "local_reference_reading_and_retrieval", "train": "unknown", "formal_R1": 0,
              "policy_sha256": file_hash(root / POLICY), "outputs": outputs}
    atomic_json(stage / "manifest.json", report)
    return report


def _card(db, stream, source_id, title, source, fields):
    cid = digest([source_id, source["sha256"]])
    item = {"chunk_id": cid, "source_id": source_id, "text": title, "licence": source["licence"],
            "publisher": source["publisher"], "source_url": source["source_url"], "version": source["version"],
            "source_hash": source["sha256"], "raw_path": source["path"], **fields}
    db.execute("INSERT INTO cards VALUES (?,?)", (cid, json.dumps(item, ensure_ascii=False)))
    _write(stream, item)


def build(root, run_id, *, progress=lambda event: None):
    if not RUN.fullmatch(run_id):
        raise ValueError("invalid release version")
    root = Path(root).resolve()
    base = root / BASE
    with lease(root / "data/interim/project-knowledge/_build.lock"):
        base.mkdir(parents=True, exist_ok=True)
        destination = base / run_id
        if destination.exists():
            raise FileExistsError("release already exists; use a new run ID")
        matrix = source_policy(root)
        with TemporaryDirectory(dir=base, prefix=".building-") as pending:
            stage = Path(pending) / run_id
            stage.mkdir()
            report = _publish(root, stage, matrix, run_id, progress)
            stage.rename(destination)
        progress({"phase": "publishing"})
        atomic_json(base / "active.json", {"run_id": run_id, "sha256": file_hash(destination / "manifest.json")})
    return report


class Knowledge:
    def __init__(self, root):
        base = Path(root).resolve() / BASE
        pointer = json.loads((base / "active.json").read_text())
        if not RUN.fullmatch(pointer["run_id"]):
            raise ValueError("invalid release pointer")
        self.base = base / pointer["run_id"]
        manifest = self.base / "manifest.json"
        if file_hash(manifest) != pointer["sha256"]:
            raise ValueError("knowledge release manifest was modified")
        self.manifest = json.loads(manifest.read_text())
        if (self.manifest["schema"] != SCHEMA or self.manifest["run_id"] != pointer["run_id"]
                or self.manifest["status"] != "ready"):
            raise ValueError("unsupported knowledge release")

    def summary(self):
        return {k: v for k, v in self.manifest.items() if k != "outputs"}

    def verify(self):
        for relative, expected in self.manifest["outputs"].items():
            path = self.base / relative
            if not path.resolve().is_relative_to(self.base) or (path.stat().st_size, file_hash(path)) != (expected["bytes"], expected["sha256"]):
                raise ValueError(f"knowledge output failed verification: {relative}")
        return len(self.manifest["outputs"])

    def _output(self, relative):
        expected = self.manifest["outputs"][relative]
        path = self.base / relative
        info = path.stat()
        if (not path.resolve().is_relative_to(self.base) or info.st_size != expected["bytes"]
                or ("mtime_ns" in expected and info.st_mtime_ns != expected["mtime_ns"])):
            raise ValueError("knowledge output changed; verify or rebuild the release")
        return path

    def query(self, q, limit=10):
        if not 1 <= limit <= 20 or len(q) > 200:
            raise ValueError("invalid query or limit")
        with closing(sqlite3.connect(self._output("reference.sqlite").as_uri() + "?mode=ro", uri=True)) as db:
            if not q.strip():
                rows = db.execute("SELECT payload FROM cards ORDER BY rowid LIMIT ?", (limit,))
                return [json.loads(row[0]) for row in rows]
            for relative in self.manifest["outputs"]:
                if relative.startswith("index/"):
                    self._output(relative)
            with closing(ShardedBM25Index(self.base / "index")) as index:
                return [{**json.loads(db.execute("SELECT payload FROM cards WHERE cid=?", (hit.chunk_id,)).fetchone()[0]),
                         "score": hit.score} for hit in index.search(q, limit)]

    def statistics(self, dataset, filters, limit=10):
        asset = self.manifest["inputs"].get(dataset, {})
        if asset.get("adapter") != "faostat" or set(filters) - STAT_FIELDS.keys():
            raise ValueError("unknown dataset or statistic field")
        result = query_table(self._output(asset["table"]), filters={STAT_FIELDS[k]: v for k, v in filters.items() if v},
                             limit=limit, observations_only=True)
        return {"source": asset, "items": result["records"]}

    def food(self, food_id, edition=""):
        edition = edition or self.manifest["latest_foundation"]
        asset = self.manifest["inputs"].get(edition, {})
        if asset.get("adapter") != "foundation":
            raise ValueError("unknown Foundation Foods edition")
        with closing(sqlite3.connect(self._output("reference.sqlite").as_uri() + "?mode=ro", uri=True)) as db:
            result = db.execute("SELECT payload FROM foods WHERE edition=? AND id=?", (edition, food_id)).fetchone()
        if not result:
            raise ValueError("unknown food ID in this edition")
        return {"source": asset, "item": json.loads(result[0])}
