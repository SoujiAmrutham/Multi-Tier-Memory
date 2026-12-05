from collections.abc import Sequence
from typing import Any


def optimize_context(
    results: Sequence[dict[str, Any]],
    max_chars: int = 3500,
    min_score: float = 0.04,
) -> list[dict[str, Any]]:
    """Filter weak/duplicate hits and enforce a bounded context budget."""
    selected = []
    seen = set()
    remaining = max_chars
    for result in results:
        text = " ".join(result["text"].split())
        key = text.casefold()
        if result["score"] < min_score or key in seen:
            continue
        rendered_size = len(text) + len(result["source"]) + 32
        if rendered_size > remaining:
            max_text_size = remaining - len(result["source"]) - 32
            if max_text_size <= 0:
                break
            text = text[:max_text_size].rsplit(" ", 1)[0]
            if not text:
                break
            result = {**result, "text": text}
            rendered_size = len(text) + len(result["source"]) + 32
        selected.append(result)
        seen.add(key)
        remaining -= rendered_size
        if remaining <= 0:
            break
    return selected
