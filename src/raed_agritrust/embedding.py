"""Dense embedding interfaces for the retrieval baseline.

Two implementations live here:

* ``HashingEmbedder`` - a dependency-free deterministic stand-in used ONLY to
  exercise the dense code path in tests and harness plumbing. It is a feature
  hashing vectoriser, not a semantic model, and must never be presented as a
  retrieval quality result.
* ``BgeM3Embedder`` - an adapter for the locally fetched BAAI/bge-m3 weights.
  The ML stack (torch / FlagEmbedding) is imported lazily inside ``__init__`` so
  that importing this module never requires any third-party package. The core
  runtime of this project stays standard-library only; the ML stack is validated
  separately inside the approved Linux/WSL2 container.

The hashing scheme in ``HashingEmbedder`` is deliberately implemented locally
instead of importing from :mod:`raed_agritrust.text`, so this module has zero
intra-package coupling.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path
from typing import Protocol, Sequence

_HASHING_EMBEDDER_ID = "hashing-embedder-v1-not-a-semantic-model"
_BGE_M3_EMBEDDER_ID_PREFIX = "bge-m3@"
_BGE_M3_UNLOCKED_ID = _BGE_M3_EMBEDDER_ID_PREFIX + "revision-not-locked"
BGE_M3_DIMENSIONS = 1024
_HASH_DIGEST_SIZE = 8

_REVISION_PATTERN = "^[0-9a-f]{40}$"


class Embedder(Protocol):
    """Everything the retrieval harness is allowed to call on an embedder."""

    embedder_id: str
    dimensions: int

    def encode(self, texts: Sequence[str], *, batch_size: int = 8) -> list[list[float]]:
        ...


def _word_features(text: str) -> list[str]:
    """Split text into lowercase alphanumeric word runs.

    A tiny local tokenizer kept inside this module on purpose: the hashing
    stand-in must not couple to any other package module. CJK text therefore
    becomes one feature per contiguous run, which is fine for a plumbing
    stand-in that makes no semantic claim.
    """
    features: list[str] = []
    current: list[str] = []
    for char in text.lower():
        if char.isalnum():
            current.append(char)
        elif current:
            features.append("".join(current))
            current = []
    if current:
        features.append("".join(current))
    return features


class HashingEmbedder:
    """Dependency-free deterministic stand-in used ONLY to exercise the dense code path.

    Each word feature is hashed with ``hashlib.blake2b`` (fixed digest size of
    8 bytes): the first 4 bytes select the bucket index, byte 4 selects the
    accumulator sign, and the resulting count vector is L2-normalised. Texts
    with no alphanumeric content produce the all-zero vector, which downstream
    :func:`cosine_similarity` rejects instead of scoring silently.

    The embedder is stateless, so results cannot depend on ``batch_size``;
    the parameter exists to match the :class:`Embedder` calling convention.
    """

    def __init__(self, *, dimensions: int = 64) -> None:
        if dimensions < 1:
            raise ValueError("dimensions must be a positive integer")
        self.embedder_id = _HASHING_EMBEDDER_ID
        self.dimensions = dimensions

    def encode(self, texts: Sequence[str], *, batch_size: int = 8) -> list[list[float]]:
        if batch_size < 1:
            raise ValueError("batch_size must be a positive integer")
        return [self._encode_one(text) for text in texts]

    def _encode_one(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        for feature in _word_features(text):
            digest = hashlib.blake2b(
                feature.encode("utf-8"), digest_size=_HASH_DIGEST_SIZE
            ).digest()
            index = int.from_bytes(digest[:4], "big") % self.dimensions
            sign = 1.0 if digest[4] & 1 else -1.0
            vector[index] += sign
        norm = math.sqrt(math.fsum(value * value for value in vector))
        if norm > 0.0:
            vector = [value / norm for value in vector]
        return vector


class BgeM3Embedder:
    """Adapter for locally fetched BAAI/bge-m3 weights.

    The ML stack is imported lazily inside ``__init__``: importing this module
    never requires torch, transformers or FlagEmbedding. Construction fails
    loudly (``RuntimeError`` with an actionable bilingual message) when the
    stack, the local weights or the expected configuration is missing.

    Nothing is downloaded at runtime: ``model_path`` must already be populated
    by ``scripts/fetch_model.py`` at a locked revision. Vectors are returned as
    plain ``list[float]`` via ``.tolist()`` so callers never hold tensors.
    """

    def __init__(
        self,
        *,
        model_path: str,
        revision: str | None = None,
        device: str = "cpu",
        max_length: int = 8192,
    ) -> None:
        if revision is not None and not re.fullmatch(_REVISION_PATTERN, revision):
            raise ValueError(
                "revision must be a 40-character lowercase hex commit SHA "
                f"(pattern {_REVISION_PATTERN}); floating refs such as main or "
                "latest are forbidden by project policy / "
                "项目禁止使用 main/latest 等可浮动引用，revision 必须是 40 位十六进制 commit"
            )
        path = Path(model_path)
        if not path.exists():
            raise RuntimeError(
                f"Model path does not exist: {path}\n"
                "Fetch the weights first with scripts/fetch_model.py at a locked "
                "revision, then point model_path at that directory.\n"
                f"模型路径不存在：{path}\n"
                "请先用 scripts/fetch_model.py 在受控外部目录按锁定 revision 下载权重，"
                "并将 model_path 指向该目录；详见 docs/compliance/model-fetch.md。"
            )
        config_path = path / "config.json"
        if not config_path.is_file():
            raise RuntimeError(
                f"config.json not found under {path}; the directory must already "
                "contain the fetched model files (no download happens here).\n"
                f"路径 {path} 下缺少 config.json；该目录必须已包含下载完成的模型文件，"
                "本类不会在运行时下载任何内容。"
            )
        config = json.loads(config_path.read_text(encoding="utf-8"))
        hidden_size = config.get("hidden_size")
        if hidden_size != BGE_M3_DIMENSIONS:
            raise RuntimeError(
                f"config.json reports hidden_size={hidden_size!r}, expected "
                f"{BGE_M3_DIMENSIONS} for BAAI/bge-m3; refusing to construct "
                "against an unexpected architecture.\n"
                f"config.json 的 hidden_size={hidden_size!r}，与锁定配置的 "
                f"{BGE_M3_DIMENSIONS} 不一致，拒绝构造。"
            )
        try:
            from FlagEmbedding import BGEM3FlagModel  # lazy ML-stack import
        except ImportError as error:
            raise RuntimeError(
                "BgeM3Embedder requires the FlagEmbedding loader and PyTorch, "
                "which are not installed in this environment. The core runtime "
                "of this project stays standard-library only; install the vetted "
                "ML stack inside the approved Linux/WSL2 container "
                "(for example: pip install FlagEmbedding), then retry.\n"
                "BgeM3Embedder 需要 FlagEmbedding 与 PyTorch，当前环境未安装。"
                "本项目核心运行时保持零第三方依赖；请在项目批准的 Linux/WSL2 容器内"
                "安装经核验的 ML 栈（例如 pip install FlagEmbedding）后重试。"
            ) from error
        try:
            engine = BGEM3FlagModel(str(path), use_fp16=False, devices=device)
        except TypeError:
            # Newer FlagEmbedding releases may have changed the keyword set;
            # retry without ``devices`` rather than guessing silently.
            engine = BGEM3FlagModel(str(path), use_fp16=False)
        inner_model = getattr(engine, "model", None)
        if inner_model is not None and hasattr(inner_model, "eval"):
            inner_model.eval()
        self.model_path = path
        self.revision = revision
        self.device = device
        self.max_length = max_length
        self.embedder_id = (
            f"{_BGE_M3_EMBEDDER_ID_PREFIX}{revision}"
            if revision is not None
            else _BGE_M3_UNLOCKED_ID
        )
        self.dimensions = BGE_M3_DIMENSIONS
        self._engine = engine

    def encode(self, texts: Sequence[str], *, batch_size: int = 8) -> list[list[float]]:
        if batch_size < 1:
            raise ValueError("batch_size must be a positive integer")
        import torch  # lazy ML-stack import, cached by the interpreter

        vectors: list[list[float]] = []
        for start in range(0, len(texts), batch_size):
            batch = list(texts[start : start + batch_size])
            with torch.no_grad():
                output = self._engine.encode(
                    batch,
                    batch_size=batch_size,
                    max_length=self.max_length,
                    return_dense=True,
                    return_sparse=False,
                    return_colbert_vecs=False,
                )
            dense = output.get("dense_vecs") if isinstance(output, dict) else None
            if dense is None:
                raise RuntimeError(
                    "FlagEmbedding returned no dense vectors for the batch; "
                    "check the installed FlagEmbedding version against the "
                    "recorded loader code.\n"
                    "FlagEmbedding 未返回稠密向量，请核对已安装版本与登记的 loader 代码版本。"
                )
            vectors.extend(dense.tolist())
        return vectors


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Pure-Python cosine similarity; rejects mismatched or zero-norm vectors."""
    if len(a) != len(b):
        raise ValueError(f"Vector length mismatch: {len(a)} != {len(b)}")
    norm_a = math.sqrt(math.fsum(value * value for value in a))
    norm_b = math.sqrt(math.fsum(value * value for value in b))
    if norm_a == 0.0 or norm_b == 0.0:
        raise ValueError(
            "Zero-norm vector has no direction; cosine similarity is undefined"
        )
    dot = math.fsum(x * y for x, y in zip(a, b))
    # Clamp to absorb floating-point drift slightly outside [-1, 1].
    return max(-1.0, min(1.0, dot / (norm_a * norm_b)))
