"""OCR accuracy metrics: word error rate (WER) and character error rate (CER).

    error rate = (substitutions + deletions + insertions) / length of the reference

computed with Levenshtein edit distance. Both texts are normalised first
(lower-case, whitespace collapsed) so that layout differences Tesseract cannot
know about (line breaks vs spaces, capitals) do not count as errors. 0.0 is
perfect; values above 1.0 are possible when the output has many extra words.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


def normalize(text: str) -> str:
    return " ".join(text.lower().split())


def edit_distance(reference: Sequence[str], hypothesis: Sequence[str]) -> int:
    """Levenshtein distance between two token sequences (O(n*m) time, O(m) memory)."""
    previous = list(range(len(hypothesis) + 1))
    for i, ref_token in enumerate(reference, start=1):
        current = [i]
        for j, hyp_token in enumerate(hypothesis, start=1):
            current.append(
                min(
                    previous[j] + 1,  # deletion
                    current[j - 1] + 1,  # insertion
                    previous[j - 1] + (ref_token != hyp_token),  # substitution / match
                )
            )
        previous = current
    return previous[-1]


@dataclass(frozen=True, slots=True)
class ErrorCounts:
    """Raw counts, so rates can be pooled correctly across many documents."""

    word_errors: int
    reference_words: int
    char_errors: int
    reference_chars: int

    @property
    def wer(self) -> float:
        return self.word_errors / self.reference_words if self.reference_words else 0.0

    @property
    def cer(self) -> float:
        return self.char_errors / self.reference_chars if self.reference_chars else 0.0

    def __add__(self, other: ErrorCounts) -> ErrorCounts:
        return ErrorCounts(
            self.word_errors + other.word_errors,
            self.reference_words + other.reference_words,
            self.char_errors + other.char_errors,
            self.reference_chars + other.reference_chars,
        )


ZERO = ErrorCounts(0, 0, 0, 0)


def error_counts(reference: str, hypothesis: str) -> ErrorCounts:
    ref, hyp = normalize(reference), normalize(hypothesis)
    ref_words, hyp_words = ref.split(), hyp.split()
    return ErrorCounts(
        word_errors=edit_distance(ref_words, hyp_words),
        reference_words=len(ref_words),
        char_errors=edit_distance(list(ref), list(hyp)),
        reference_chars=len(ref),
    )
