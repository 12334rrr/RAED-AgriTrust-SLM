"""Deterministic queries over the verified local reference release."""
from collections import Counter, deque
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import json
import re
import sqlite3
from time import monotonic
from unicodedata import normalize
from urllib.parse import urlencode
from uuid import uuid4

from ..project_knowledge import Knowledge
from ..text import CjkBigramTokenizer

DATASETS = ("QCL", "PP", "FBS", "QI", "QV", "RL", "TCLI")
SLOTS = ("crop", "area", "year", "element")
FIELDS = ('"_record_number", "Area", "Item", "Element", "Year", "Unit", "Value", "Flag", "Note"')
SERIES = ' FROM data_0 WHERE "Area" = ? AND "Item" = ? AND "Element" = ?'
POINT_SQL = 'SELECT ' + FIELDS + SERIES + ' AND "Year" = ? LIMIT 5'
CHINA_TIME = timezone(timedelta(hours=8))
TRACE_STEPS = ("问题规范化", "槽位识别", "检索与查询", "证据过滤", "答案组装", "安全校验")
TRACES = deque(maxlen=50)
TOKENIZER = CjkBigramTokenizer()


class PilotUnavailable(Exception):
    """The read-only evidence required for this view is unavailable."""


def cleaned(value):
    return normalize("NFKC", value).strip().casefold()


@contextmanager
def readonly(path, *, deadline):
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.2)) as db:
            deadline = min(deadline, monotonic() + 2)
            db.set_progress_handler(lambda: monotonic() >= deadline, 1000)
            db.execute("PRAGMA query_only = ON")
            yield db
    except sqlite3.OperationalError as error:
        if getattr(error, "sqlite_errorcode", None) == sqlite3.SQLITE_INTERRUPT:
            raise PilotUnavailable("timeout") from error
        raise PilotUnavailable("local_evidence_unavailable") from error


def raw_link(path):
    return "/#raw?" + urlencode({"path": path.removeprefix("data/raw/")})


def citation(asset, *, grade, label=None, locator=None):
    path = asset.get("raw_path", asset.get("path", ""))
    return {
        "grade": grade, "title": label or asset.get("title") or asset.get("text"),
        "text": asset.get("text"), "family": asset["publisher"], "version": asset["version"],
        "licence": asset["licence"], "licence_url": asset.get("licence_url"),
        "source_url": asset["source_url"], "path": path,
        "sha256": asset.get("source_hash", asset.get("sha256")),
        "url": raw_link(path), "locator": locator,
    }


class Reference:
    def __init__(self, root, deadline):
        try:
            self.release = Knowledge(root)
        except (OSError, ValueError, TypeError, KeyError) as error:
            raise PilotUnavailable("local_evidence_unavailable") from error
        self.deadline = deadline

    def database(self, name):
        try:
            path = self.release._output(name)
        except (OSError, ValueError, KeyError) as error:
            raise PilotUnavailable("local_evidence_unavailable") from error
        return readonly(path, deadline=self.deadline)

    def search(self, query, limit=5, dataset=None):
        terms = set(TOKENIZER.tokenize(query))
        if not terms:
            return []
        results = []
        with self.database("reference.sqlite") as db:
            for (payload,) in db.execute("SELECT payload FROM cards LIMIT 5000"):
                card = json.loads(payload)
                if dataset is not None and card.get("dataset") != dataset:
                    continue
                tokens = TOKENIZER.tokenize(card["text"])
                matched = sorted(terms & set(tokens))
                if not matched:
                    continue
                frequencies = Counter(tokens)
                normalization = (1 + len(tokens)) ** -0.5
                score = sum(frequencies[term] for term in matched) * normalization
                evidence = citation(card, grade="pilot", locator={"chunk_id": card["chunk_id"]})
                evidence["match"] = {
                    "terms": matched, "length_normalization": normalization, "source_weight": 1,
                    "score": score, "grade": "pilot",
                }
                results.append(evidence)
        return sorted(results, key=lambda item: (-item["match"]["score"], item["locator"]["chunk_id"]))[:limit]

    def dataset(self, name):
        if name not in DATASETS:
            raise ValueError("请选择已知的 FAOSTAT 数据集。")
        asset = self.release.manifest["inputs"].get(name)
        if not asset or asset.get("adapter") != "faostat":
            raise PilotUnavailable("dataset_unavailable")
        if asset.get("table") != f"faostat-{name}.sqlite":
            raise PilotUnavailable("local_evidence_unavailable")
        return asset

    def indicators(self, name):
        asset = self.dataset(name)
        with self.database(asset["table"]) as db:
            columns = {row[1] for row in db.execute("PRAGMA table_info(data_2)")}
            if "Element" in columns:
                return [row[0] for row in db.execute('SELECT DISTINCT "Element" FROM data_2 ORDER BY "Element" LIMIT 32')]
        return []

    def fao(self, dataset, *, area, item, element, year):
        asset = self.dataset(dataset)
        params = (area, item, element, str(year))
        evidence = citation(asset, grade="measured")
        with self.database(asset["table"]) as db:
            columns = {row[1] for row in db.execute("PRAGMA table_info(data_0)")}
            if not {"Area", "Item", "Element", "Year", "Unit", "Value", "Flag", "Note"} <= columns:
                raise PilotUnavailable("dataset_dimensions_unavailable")
            rows = db.execute(POINT_SQL, params).fetchall()
            descriptions = {}
            for name, header in db.execute("SELECT table_name, headers FROM members"):
                labels = [field.strip().lower() for field in json.loads(header)]
                if re.fullmatch(r"data_[0-9]+", name) and "flag" in labels and "description" in labels and "value" not in labels:
                    for row in db.execute("SELECT * FROM " + name + " LIMIT 50"):
                        descriptions[row[labels.index("flag") + 1]] = row[labels.index("description") + 1]
            nearby = []
            if not rows:
                for relation, direction in (("<", "DESC"), (">", "ASC")):
                    sql = 'SELECT "Year", "Unit"' + SERIES + f' AND "Year" {relation} ? ORDER BY "Year" {direction} LIMIT 1'
                    row = db.execute(sql, params).fetchone()
                    if row:
                        nearby.append({"year": row[0], "unit": row[1]})
        values = []
        for record, area, item, element, year, unit, value, flag, note in rows:
            try:
                if not unit or not Decimal(value).is_finite() or flag == "M":
                    continue
            except InvalidOperation:
                continue
            values.append({
                "area": area, "item": item, "element": element, "year": year,
                "unit": unit, "value": value, "flag": flag,
                "flag_description": descriptions.get(flag), "note": note, "record": record,
            })
        return {
            "dataset": dataset, "version": asset["version"], "items": values, "nearby": nearby,
            "sql": POINT_SQL, "parameters": params, "evidence": evidence,
            "conflicting": len(rows) > 1 or (bool(rows) and not values),
        }

    def tomato(self):
        manifest = self.release.manifest
        edition = manifest["latest_foundation"]
        asset = manifest["inputs"][edition]
        with self.database("reference.sqlite") as db:
            rows = db.execute("SELECT id, payload FROM foods WHERE edition=? AND id IN (?,?) ORDER BY id",
                              (edition, 321360, 1999634)).fetchall()
        result = []
        for food_id, payload in rows:
            food = json.loads(payload)
            nutrient = next((nutrient for nutrient in food["nutrients"]
                             if nutrient["id"] == 1162 and nutrient.get("amount") is not None), None)
            if nutrient:
                evidence = citation(asset, grade="measured", label=food["description"],
                                    locator={"edition": edition, "food_id": food_id, "nutrient": nutrient["id"]})
                evidence["url"] = "/api/project-knowledge?" + urlencode({"dataset": edition, "food": food_id})
                result.append({"food": food["description"], "value": nutrient["amount"],
                               "unit": nutrient["unit"], "per_grams": 100, "evidence": evidence})
        return result


def find_values(question, lexicon):
    # Prefer the longer term where aliases overlap, then retain distinct mentions.
    matches = []
    for key, value in sorted(lexicon.items(), key=lambda entry: -len(entry[0])):
        pattern = r"(?<![a-z0-9])" + re.escape(cleaned(key)) + r"(?![a-z0-9])" if key.isascii() else re.escape(cleaned(key))
        if re.search(pattern, question):
            matches.append(value)
            question = re.sub(pattern, " ", question)
    return list(dict.fromkeys(matches))


def parse_slots(question, overrides, config, today):
    maps = dict(zip(SLOTS, (config["items"], config["areas"], None, config["elements"])))
    values, conflicts = {}, []
    for slot, terms in maps.items():
        supplied = cleaned(overrides.get(slot, ""))
        if slot == "year":
            matches = re.findall(r"(?<!\d)(?:19|20)\d{2}(?!\d)", question)
            matches += [str(today.year - offset) for word, offset in (("今年", 0), ("去年", 1)) if word in question]
            lookup = {supplied: supplied} if re.fullmatch(r"(?:19|20)\d{2}", supplied) else {}
        else:
            matches = find_values(question, terms)
            lookup = {cleaned(term): value for term, value in terms.items()}
            lookup.update((cleaned(value), value) for value in terms.values())
        matches = list(dict.fromkeys(matches))
        preference = lookup.get(supplied)
        if supplied and preference is None:
            raise ValueError("槽位参数不在已登记选项中。")
        if len(matches) > 1 and not preference:
            conflicts.append(slot)
        values[slot] = preference or (matches[0] if len(matches) == 1 else None)
    return values, conflicts


def safety_match(question, config):
    compact = re.sub(r"\s+", "", question)
    return any(re.search(r"(?<![a-z])" + re.escape(word) + r"(?![a-z])", question)
               if word.isascii() and word.isalpha() else word in compact for word in config["safety"])


def consult(root, query, overrides, config, *, deadline):
    started = previous = monotonic()
    steps = []

    def tick(detail):
        nonlocal previous
        now = monotonic()
        steps.append({"name": TRACE_STEPS[len(steps)], "ms": round((now - previous) * 1000, 3), "detail": detail})
        previous = now

    def finish(decision, reason, conclusion, **fields):
        while len(steps) < 4:
            steps.append({"name": TRACE_STEPS[len(steps)], "ms": None, "detail": "本路径未执行"})
        tick("按固定模板返回" if decision == "answer" else "返回判定与下一步")
        tick("剂量拦截已执行" if reason == "pesticide_safety" else "仅使用已选定的本机资料")
        trace = "c-" + uuid4().hex
        result = {"decision": decision, "reason": reason, "conclusion": conclusion,
                  "evidence": fields.pop("evidence", []), "trace_id": trace,
                  "steps": steps, "elapsed_ms": round((monotonic() - started) * 1000, 3), **fields}
        TRACES.append({key: result[key] for key in ("trace_id", "decision", "reason", "elapsed_ms", "steps")})
        return result

    question = cleaned(query)
    if not question:
        raise ValueError("请输入咨询问题。")
    tick("统一字符宽度、大小写和空白")
    if safety_match(question, config):
        tick("安全拦截优先于槽位识别")
        return finish("abstain", "pesticide_safety", "农药剂量涉及人身与环境安全。请核对现行登记标签，并咨询当地植保机构。",
                      next_href="/pilot/eval")

    slots, conflicts = parse_slots(question, overrides, config, datetime.now(CHINA_TIME).date())
    tick("槽位一致性已核对" if not conflicts else "检测到冲突槽位")
    if conflicts:
        return finish("clarify", "conflicting_slots", "请选择一组一致的作物、地区、年份和指标。", missing=conflicts, slots=slots)
    if any(term in question for term in ("预测", "明天", "明年", "将会", "forecast")):
        return finish("abstain", "no_evidence", "本机参考库没有支持该预测的证据。", attempted=["适用范围检查"])
    if slots["element"] or any(overrides.get(slot) for slot in SLOTS) or (slots["crop"] and (slots["area"] or slots["year"])):
        missing = [key for key in SLOTS if not slots[key]]
        if missing:
            return finish("clarify", "missing_slots", "补齐所列条件后可查询同口径的统计观测。", missing=missing, slots=slots)
        reference = Reference(root, deadline)
        data = reference.fao("QCL", area=slots["area"], item=slots["crop"], element=slots["element"], year=slots["year"])
        tick("执行带参数的 FAOSTAT 精确查询")
        if data["conflicting"] or data["nearby"]:
            tick("精确可用观测不唯一或缺失，保留原始口径")
            return finish("clarify", "non_unique_or_nearby", "请核对年份或统计口径。", nearby=data["nearby"], slots=slots,
                          evidence=[data["evidence"]])
        if data["items"]:
            observation = data["items"][0]
            tick("采用唯一的有限数值和原始单位")
            evidence = {**data["evidence"], "locator": {"table": "data_0", "record": observation["record"]}}
            return finish("answer", "fao_point", "查询条件对应的 FAOSTAT 统计观测如下。",
                          slots=slots, inferred_year=not overrides.get("year") and any(x in question for x in ("今年", "去年")),
                          observation=observation, dataset=data["dataset"], sql=data["sql"],
                          parameters=data["parameters"], evidence=[evidence])
        return finish("abstain", "no_evidence", "本机 FAOSTAT 没有符合条件的可用观测。", attempted=["FAOSTAT QCL"], slots=slots)

    if slots["crop"] == "Tomatoes" and re.search(r"维生素\s*c|vitamin\s+c", question):
        foods = Reference(root, deadline).tomato()
        tick("按食品版本和成分编号读取 USDA 参考记录")
        if foods:
            tick("保留各食品条目的名称和单位")
            return finish("answer", "food_reference", "不同番茄样品的维生素 C 参考值如下。",
                          foods=foods, evidence=[item["evidence"] for item in foods])
    else:
        dataset = next((name for name in DATASETS if re.search(rf"\b{name.lower()}\b", question)), None)
        if dataset and any(word in question for word in ("指标", "数据集", "是什么", "dataset", "indicator")):
            reference = Reference(root, deadline)
            cards = reference.search("FAOSTAT " + dataset, dataset=dataset)
            tick("检索指定数据集的参考卡片")
            if cards:
                indicators = reference.indicators(dataset)
                tick("仅引用指定数据集及其登记的指标")
                return finish("answer", "reference_card", cards[0]["text"], indicators=indicators, evidence=cards)
    return finish("abstain", "no_evidence", "本机资料没有支持该结论的证据。请补充查询对象或核对权威来源。",
                  attempted=["FAOSTAT 统计观测", "参考卡片", "USDA 食品成分"])
