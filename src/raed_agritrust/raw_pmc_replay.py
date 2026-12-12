"""Bounded parallel replay for the public PMC object bucket."""
from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
from http.client import HTTPSConnection, HTTPException
import json
from pathlib import Path
from threading import Event
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import build_opener, getproxies, proxy_bypass
from xml.etree.ElementTree import ParseError

from .acquisition import Queue, Redirect, ResourceLimit, checked_url, lease, retry_after
from .data_pipeline.contract import digest
from .data_pipeline.inventory import atomic_json

PMC_HOST = "pmc-oa-opendata.s3.amazonaws.com"
LANES = 12
STOP_CODES = {401, 403, 429, 503}


class BucketConnection:
    def __init__(self, timeout: float):
        self.connection = HTTPSConnection(PMC_HOST, timeout=timeout)
        self.proxy = build_opener(Redirect([PMC_HOST])) if (
            getproxies().get("https") and not proxy_bypass(PMC_HOST)) else None

    @contextmanager
    def open(self, request, timeout):
        url = checked_url(request.full_url, [PMC_HOST])
        if self.proxy:
            with self.proxy.open(request, timeout=timeout) as response:
                yield response
            return
        target = urlsplit(url)
        resource = target.path + ("?" + target.query if target.query else "")
        self.connection.request(request.get_method(), resource, headers=dict(request.header_items()))
        response = self.connection.getresponse()
        with response:
            if response.status >= 400:
                raise HTTPError(url, response.status, response.reason, response.headers, None)
            response.url = url
            yield response

    def close(self):
        self.connection.close()


class LimitedBucket:
    def __init__(self, connection: BucketConnection, stopped: Event):
        self.connection = connection
        self.stopped = stopped
        self.requested = False

    @contextmanager
    def open(self, request, timeout):
        if self.stopped.is_set():
            raise InterruptedError("PMC source is paused")
        self.requested = True
        with self.connection.open(request, timeout) as response:
            yield response


def _worker(root, plan, objects, stopped, lane) -> Counter:
    worker = Queue(root, plan)
    connection = BucketConnection(plan["timeout_seconds"])
    opener = LimitedBucket(connection, stopped)
    counts = Counter()
    try:
        with (worker.directory / f"_attempts-{lane:02d}.jsonl").open("a", buffering=1, encoding="utf-8") as log:
            for spec in objects:
                if stopped.is_set():
                    break
                key = hashlib.sha256(spec["path"].encode()).hexdigest()
                lock = root / f"data/interim/acquisition-target-locks/_{key}.lock"
                with lease(lock, wait=True):
                    for attempt in range(1, 3):
                        if stopped.is_set():
                            break
                        opener.requested = False
                        row = {"path": spec["path"], "attempt": attempt}
                        retry = False
                        try:
                            result = worker.download(spec, opener, spec["expected_bytes"])
                            row.update(result, state="matched")
                        except HTTPError as exc:
                            connection.close()
                            row.update(state="http_error", http=exc.code, retry_after=exc.headers.get("Retry-After"))
                            if exc.code in STOP_CODES:
                                stopped.set()
                            if exc.code in {429, 503}:
                                row["retry_at"] = retry_after(row["retry_after"])
                        except ResourceLimit as exc:
                            stopped.set()
                            row.update(state="resource_limit", error=str(exc))
                        except (ValueError, ParseError) as exc:
                            connection.close()
                            row.update(state="version_or_format_mismatch", error=str(exc))
                        except (OSError, EOFError, HTTPException) as exc:
                            connection.close()
                            row.update(state="transport_error", error=type(exc).__name__)
                            retry = attempt == 1
                        counts[row["state"]] += 1
                        log.write(json.dumps(row, ensure_ascii=False) + "\n")
                        if opener.requested:
                            stopped.wait(2 if retry else 0.4)
                        if not retry:
                            break
    finally:
        connection.close()
    return counts


def replay_pmc(root: Path, plan: dict, objects: list[dict]) -> dict:
    if any(obj["allowed_hosts"] != [PMC_HOST] or obj["rights"]["download"] != "yes"
           or not obj.get("expected_sha256") or not obj.get("expected_bytes") for obj in objects):
        raise ValueError("PMC replay requires individually pinned, authorized bucket objects")
    for spec in objects:
        checked_url(spec["url"], [PMC_HOST])
    bound = {**plan, "objects": objects}
    run_id = f"raw-pmc-{digest(bound)[:20]}"
    run = root / "data/interim" / run_id
    bucket = root / "data/interim/raw-pmc"
    pause = bucket / "_retry.json"
    stopped = Event()
    counts = Counter()
    with lease(bucket / "_worker.lock"), ThreadPoolExecutor(max_workers=LANES) as pool:
        if pause.exists():
            retry_at = json.loads(pause.read_text(encoding="utf-8"))["retry_at"]
            if time.time() < retry_at:
                result = {"run_id": run_id, "targets": len(objects), "paused": True, "retry_at": retry_at}
                print(json.dumps(result), flush=True)
                return result
        run.mkdir(parents=True, exist_ok=True)
        print(json.dumps({"phase": "pmc_replay", "objects": len(objects), "run_id": run_id}), flush=True)
        worker_plan = {**bound, "run_id": run_id, "timeout_seconds": min(plan["timeout_seconds"], 20)}
        futures = [pool.submit(_worker, root, worker_plan, objects[lane::LANES], stopped, lane)
                   for lane in range(min(len(objects), LANES))]
        for future in futures:
            counts.update(future.result())
        result = {"run_id": run_id, "targets": len(objects), "attempts": counts, "paused": stopped.is_set()}
        if counts["http_error"] and stopped.is_set():
            retry_at = 0
            for log in run.glob("_attempts-*.jsonl"):
                with log.open(encoding="utf-8") as stream:
                    for line in stream:
                        retry_at = max(retry_at, json.loads(line).get("retry_at", 0))
            if retry_at > time.time():
                atomic_json(pause, {"retry_at": retry_at})
                result["retry_at"] = retry_at
        atomic_json(run / "_summary.json", result)
        print(json.dumps(result), flush=True)
    return result
