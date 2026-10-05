"""Deterministic lexical tokenization for Chinese-language retrieval.

This is a lexical baseline only. It is NOT a Chinese word segmenter: it has no
dictionary, knows nothing about agricultural terms, pesticide names, formulation
codes or units, and deliberately defers unit-aware numeric handling to the
structured field layer described in the architecture notes. Its identifier is
recorded in every evaluation report so that results stay reproducible when the
scheme changes.
"""

from __future__ import annotations

import unicodedata
from typing import Protocol

TOKENIZER_ID = "cjk-bigram-v1"

_CJK_RANGES = (
    (0x3400, 0x4DBF),  # CJK Unified Ideographs Extension A
    (0x4E00, 0x9FFF),  # CJK Unified Ideographs
    (0xF900, 0xFAFF),  # CJK Compatibility Ideographs
)


def _is_cjk(char: str) -> bool:
    code = ord(char)
    return any(low <= code <= high for low, high in _CJK_RANGES)


def _is_ascii_alnum(char: str) -> bool:
    return ("a" <= char <= "z") or ("0" <= char <= "9")


class Tokenizer(Protocol):
    """Minimal interface every lexical scorer depends on."""

    tokenizer_id: str

    def tokenize(self, text: str) -> list[str]:
        ...


class CjkBigramTokenizer:
    """Han characters as unigrams and adjacent bigrams; ASCII as lowercase word runs.

    Compatibility characters are folded with NFKC first, so fullwidth Latin
    letters and digits compare equal to their ASCII forms.
    """

    tokenizer_id = TOKENIZER_ID

    def __init__(self, *, include_unigrams: bool = True) -> None:
        self.include_unigrams = include_unigrams

    def tokenize(self, text: str) -> list[str]:
        normalized = unicodedata.normalize("NFKC", text).lower()
        tokens: list[str] = []
        index = 0
        length = len(normalized)
        while index < length:
            char = normalized[index]
            if _is_cjk(char):
                start = index
                while index < length and _is_cjk(normalized[index]):
                    index += 1
                tokens.extend(self._cjk_tokens(normalized[start:index]))
                continue
            if _is_ascii_alnum(char):
                start = index
                while index < length and _is_ascii_alnum(normalized[index]):
                    index += 1
                tokens.append(normalized[start:index])
                continue
            index += 1
        return tokens

    def _cjk_tokens(self, run: str) -> list[str]:
        tokens: list[str] = list(run) if self.include_unigrams else []
        tokens.extend(run[position:position + 2] for position in range(len(run) - 1))
        return tokens
