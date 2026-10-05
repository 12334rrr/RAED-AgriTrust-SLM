"""Credentials and HTTP access for optional external providers.

Three providers are supported: SiliconFlow for embeddings, Tavily for source
discovery, and DeepSeek as the distillation teacher. All of them are paid
services, so this module is built around three rules:

* Nothing is contacted unless the caller passes credentials. Importing this
  module performs no I/O and the core project runtime keeps zero third-party
  dependencies - the HTTP client is ``urllib`` from the standard library.
* A credential is never logged, never echoed in an exception, and never written
  anywhere. It travels only in an ``Authorization`` header.
* Network access is always a deliberate act: every entry point here requires the
  caller to hand over the key explicitly.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

DEFAULT_TIMEOUT_SECONDS = 60.0
RETRYABLE_STATUS = (429, 500, 502, 503, 504)


class ProviderError(RuntimeError):
    """Raised when a provider call fails. Never includes the credential."""


def load_env(path: str | Path) -> dict[str, str]:
    """Parse a ``.env`` file into a flat dictionary.

    Supports ``KEY=VALUE`` lines, ``#`` comments, blank lines and an optional
    ``export `` prefix. Values keep their interior whitespace and are not
    quote-stripped beyond a matching surrounding pair.
    """
    values: dict[str, str] = {}
    for number, raw in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        if "=" not in line:
            raise ProviderError(f"{path}:{number}: expected KEY=VALUE, got {line!r}")
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("\"", "'"):
            value = value[1:-1]
        if not key:
            raise ProviderError(f"{path}:{number}: empty variable name")
        values[key] = value
    return values


def require_env(values: dict[str, str], name: str) -> str:
    """Fetch a required variable or raise an actionable error."""
    value = values.get(name, "").strip()
    if not value:
        raise ProviderError(
            f"Missing required environment variable {name}. "
            f"Copy .env.example to .env and fill it in; never commit that file."
        )
    return value


def _request(
    url: str,
    *,
    token: str,
    payload: dict | None,
    timeout: float,
    max_retries: int,
) -> dict:
    """POST (or GET when there is no payload) and decode a JSON response.

    Retries only on rate limits and transient server errors, with a capped
    backoff. Client errors (4xx other than 429) are surfaced immediately
    because retrying them cannot succeed.
    """
    if max_retries < 0:
        raise ValueError("max_retries must not be negative")
    attempt = 0
    while True:
        request = urllib.request.Request(url, method="POST" if payload is not None else "GET")
        request.add_header("Authorization", f"Bearer {token}")
        request.add_header("Content-Type", "application/json")
        request.add_header("Accept", "application/json")
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        try:
            with urllib.request.urlopen(request, data=data, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")[:400]
            if error.code in RETRYABLE_STATUS and attempt < max_retries:
                time.sleep(min(2.0 * (2 ** attempt), 15.0))
                attempt += 1
                continue
            raise ProviderError(
                f"{url} returned HTTP {error.code}: {detail}"
            ) from error
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
            if attempt < max_retries:
                time.sleep(min(2.0 * (2 ** attempt), 15.0))
                attempt += 1
                continue
            raise ProviderError(f"{url} failed after {attempt + 1} attempt(s): {error}") from error


@dataclass(frozen=True)
class SearchResult:
    """One Tavily hit. ``content`` is a short excerpt, never a full document."""

    title: str
    url: str
    content: str
    score: float


class SiliconFlowEmbedder:
    """Embeddings via SiliconFlow's OpenAI-compatible ``/embeddings`` endpoint.

    This is what makes a real dense baseline possible without downloading the
    BGE-M3 weights: the model runs on the provider's hardware and this project
    only sends text. That has a compliance consequence worth stating plainly -
    text sent to the provider leaves the project's controlled environment, so
    this embedder must never be pointed at unpublished or personal material.
    """

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        model: str,
        dimensions: int = 1024,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        max_retries: int = 3,
    ) -> None:
        if not api_key:
            raise ProviderError("SiliconFlowEmbedder requires an API key")
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.dimensions = dimensions
        self.timeout = timeout
        self.max_retries = max_retries
        self.embedder_id = f"siliconflow:{model}"
        self.provider = "siliconflow"
        self.network = True

    def encode(self, texts, *, batch_size: int = 16) -> list[list[float]]:
        """Embed texts in batches, preserving input order."""
        if batch_size < 1:
            raise ValueError("batch_size must be at least 1")
        vectors: list[list[float]] = []
        for start in range(0, len(texts), batch_size):
            batch = list(texts[start:start + batch_size])
            body = _request(
                f"{self.base_url}/embeddings",
                token=self.api_key,
                payload={"model": self.model, "input": batch},
                timeout=self.timeout,
                max_retries=self.max_retries,
            )
            rows = body.get("data") or []
            if len(rows) != len(batch):
                raise ProviderError(
                    f"expected {len(batch)} embedding(s), provider returned {len(rows)}"
                )
            ordered = sorted(rows, key=lambda item: item.get("index", 0))
            for row in ordered:
                vector = [float(value) for value in row["embedding"]]
                if len(vector) != self.dimensions:
                    raise ProviderError(
                        f"expected {self.dimensions} dimensions, got {len(vector)}"
                    )
                vectors.append(vector)
        return vectors


class TavilyClient:
    """Source discovery through Tavily's search endpoint.

    Search results are metadata for the source ledger: a URL, a title and a
    short excerpt. They are never ingested as corpus text - discovery and
    ingestion are separate steps with separate authorisation gates.
    """

    def __init__(
        self,
        *,
        api_key: str,
        timeout: float = 30.0,
        max_retries: int = 2,
    ) -> None:
        if not api_key:
            raise ProviderError("TavilyClient requires an API key")
        self.api_key = api_key
        self.timeout = timeout
        self.max_retries = max_retries

    def search(
        self,
        query: str,
        *,
        max_results: int = 5,
        search_depth: str = "basic",
        include_domains: list[str] | None = None,
    ) -> list[SearchResult]:
        if not 1 <= max_results <= 20:
            raise ValueError("max_results must be between 1 and 20")
        if search_depth not in ("basic", "advanced"):
            raise ValueError("search_depth must be 'basic' or 'advanced'")
        payload: dict = {
            "query": query,
            "max_results": max_results,
            "search_depth": search_depth,
        }
        if include_domains:
            payload["include_domains"] = list(include_domains)
        body = _request(
            "https://api.tavily.com/search",
            token=self.api_key,
            payload=payload,
            timeout=self.timeout,
            max_retries=self.max_retries,
        )
        results = []
        for row in body.get("results", []):
            results.append(
                SearchResult(
                    title=str(row.get("title", "")),
                    url=str(row.get("url", "")),
                    content=str(row.get("content", ""))[:1000],
                    score=float(row.get("score", 0.0)),
                )
            )
        return results


class DeepSeekClient:
    """DeepSeek chat-completions client for the distillation teacher.

    Construction succeeds without sending anything; the first real generation
    call is blocked until the teacher is explicitly enabled, because teacher
    terms, data-outbound rights and cost are still unconfirmed for this project.
    """

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        model: str,
        teacher_enabled: bool = False,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        max_retries: int = 2,
    ) -> None:
        if not api_key:
            raise ProviderError("DeepSeekClient requires an API key")
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.teacher_enabled = teacher_enabled
        self.timeout = timeout
        self.max_retries = max_retries

    def list_models(self) -> list[str]:
        """List model ids. This is a free metadata call, used for health checks."""
        body = _request(
            f"{self.base_url}/models",
            token=self.api_key,
            payload=None,
            timeout=self.timeout,
            max_retries=self.max_retries,
        )
        return [str(row.get("id", "")) for row in body.get("data", [])]

    def complete(self, system: str, user: str, *, temperature: float = 0.0) -> str:
        """Generate one completion; refuses while the teacher is disabled."""
        if not self.teacher_enabled:
            raise ProviderError(
                "Teacher generation is disabled (RAED_TEACHER_ENABLED=false). "
                "Enable it only after the provider terms, data-outbound rights "
                "and a cost ceiling have been reviewed and recorded. / "
                "教师生成处于禁用状态；须先完成服务条款、数据外发权限与费用上限审核后才能启用。"
            )
        body = _request(
            f"{self.base_url}/chat/completions",
            token=self.api_key,
            payload={
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "temperature": temperature,
            },
            timeout=self.timeout,
            max_retries=self.max_retries,
        )
        choices = body.get("choices") or []
        if not choices:
            raise ProviderError("provider returned no choices")
        return str(choices[0].get("message", {}).get("content", ""))
