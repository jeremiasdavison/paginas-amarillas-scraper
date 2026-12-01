import re
import unicodedata


def fold(text: str) -> str:
    """Lowercase and strip accents. Matching only — never written back as a fact."""
    normalized = unicodedata.normalize("NFKD", text or "")
    stripped = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    return stripped.lower()


def fold_map(text: str) -> tuple[str, list[int]]:
    """Fold ``text`` and remember which original index produced each folded char."""
    folded: list[str] = []
    indexes: list[int] = []
    for index, ch in enumerate(text or ""):
        base = unicodedata.normalize("NFKD", ch)
        base = "".join(c for c in base if not unicodedata.combining(c)).lower()
        for out in base:
            folded.append(out)
            indexes.append(index)
    return "".join(folded), indexes


def original_window(text: str, indexes: list[int], start: int, end: int) -> str:
    if not indexes or start >= len(indexes):
        return ""
    end = min(end, len(indexes))
    if start >= end:
        return ""
    a = indexes[start]
    b = indexes[end - 1] + 1
    return re.sub(r"\s+", " ", text[a:b]).strip()


def collapse(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def sentences(text: str) -> list[str]:
    found: list[str] = []
    for block in re.split(r"[\n\r]+", text or ""):
        block = collapse(block)
        if not block:
            continue
        parts = re.split(r"(?<=[\.\!\?])\s+", block)
        for part in parts:
            part = part.strip(" \t-•|")
            if part:
                found.append(part)
    return found
