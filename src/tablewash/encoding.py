"""Text encoding detection for raw file bytes."""

from __future__ import annotations

import codecs
from dataclasses import dataclass

_BOMS = (
    (codecs.BOM_UTF8, "utf-8-sig"),
    (codecs.BOM_UTF32_LE, "utf-32"),
    (codecs.BOM_UTF32_BE, "utf-32"),
    (codecs.BOM_UTF16_LE, "utf-16"),
    (codecs.BOM_UTF16_BE, "utf-16"),
)

# Single-byte encodings worth trying, most likely first. The order matters
# only when charset-normalizer is unavailable or undecided.
_FALLBACKS = ("cp1251", "cp1252", "latin-1")


@dataclass(frozen=True)
class DecodedText:
    text: str
    encoding: str
    confidence: str  # "certain" | "high" | "guess"


def decode_bytes(data: bytes, forced: str | None = None) -> DecodedText:
    """Decode bytes, detecting the encoding unless ``forced`` is given."""
    if forced:
        return DecodedText(data.decode(forced), forced, "certain")

    for bom, name in _BOMS:
        if data.startswith(bom):
            return DecodedText(data.decode(name), name, "certain")

    try:
        return DecodedText(data.decode("utf-8"), "utf-8", "certain" if _has_non_ascii(data) else "high")
    except UnicodeDecodeError:
        pass

    guessed = _guess_with_charset_normalizer(data)
    if guessed:
        try:
            return DecodedText(data.decode(guessed), guessed, "high")
        except (UnicodeDecodeError, LookupError):
            pass

    for name in _FALLBACKS:
        try:
            return DecodedText(data.decode(name), name, "guess")
        except UnicodeDecodeError:
            continue
    # latin-1 never fails, so this line is unreachable in practice.
    return DecodedText(data.decode("latin-1", errors="replace"), "latin-1", "guess")


def _has_non_ascii(data: bytes) -> bool:
    return any(b > 127 for b in data[:65536])


def _guess_with_charset_normalizer(data: bytes) -> str | None:
    try:
        from charset_normalizer import from_bytes
    except ImportError:  # pragma: no cover - dependency is declared
        return None
    best = from_bytes(data[:262144]).best()
    if best is None:
        return None
    name = best.encoding.lower().replace("_", "-")
    # charset-normalizer reports Python codec names; normalise common aliases.
    return {"windows-1251": "cp1251", "windows-1252": "cp1252"}.get(name, name)
