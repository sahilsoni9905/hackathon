"""Phase 6 — normalization, exact-match scoring, reply classification, error taxonomy.

A refusal, a parse failure, an API error, or an explicit "cannot read" (null)
is never counted as a wrong answer. Accuracy is computed over scored replies
only; coverage reports how many tasks were scored at all.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Any

from .config import ANSWER_TOLERANCE_TICKS
from .scene import Scene, is_near_miss

SCORED = "scored"
REFUSAL = "refusal"
PARSE_FAILURE = "parse_failure"
API_ERROR = "api_error"
UNANSWERABLE = "unanswerable"
STATUSES = (SCORED, REFUSAL, PARSE_FAILURE, API_ERROR, UNANSWERABLE)

TAXONOMY = (
    "misread_angle",
    "tag_confusion",
    "wrong_unit",
    "missed_link",
    "state_misread",
    "spatial_misread",
    "other",
)

_REFUSAL_RE = re.compile(
    r"\b(i can(?:not|'t)|i'?m (?:sorry|unable)|i am (?:sorry|unable)|unable to (?:comply|assist|help|determine|read))\b",
    re.IGNORECASE,
)
_NUMBER_UNIT_RE = re.compile(r"^\s*([-+]?\d+(?:\.\d+)?)\s*(.*?)\s*$")
_INT_RE = re.compile(r"^[-+]?\d+(?:\.0+)?$")
_JSON_OBJECT_RE = re.compile(r"\{.*\}", re.DOTALL)
_SET_SPLIT_RE = re.compile(r"[,;\s]+|\band\b", re.IGNORECASE)


class InvalidAnswer(ValueError):
    """The model replied with a value that cannot be read as the declared answer type."""


def norm_unit(unit: str) -> str:
    return unit.strip().lower().replace("°", "deg").replace(" ", "")


def _split_tags(text: str) -> list[str]:
    cleaned = re.sub(r"[\[\]\"']", " ", text)
    return [p for p in _SET_SPLIT_RE.split(cleaned) if p]


def parse_answer(answer_type: str, value: Any) -> Any:
    """Canonical form of an answer. ``number_unit`` -> [float, unit]; ``tag_set`` -> sorted list."""
    if answer_type == "number_unit":
        if isinstance(value, dict):
            num, unit = value.get("value"), value.get("unit", "")
        elif isinstance(value, str):
            m = _NUMBER_UNIT_RE.match(value)
            if not m:
                raise InvalidAnswer(f"expected '<number> <unit>', got {value!r}")
            num, unit = m.group(1), m.group(2)
        else:
            raise InvalidAnswer(f"expected a number with unit, got {value!r}")
        try:
            number = float(num)
        except (TypeError, ValueError) as exc:
            raise InvalidAnswer(f"no number in {value!r}") from exc
        if not math.isfinite(number):
            raise InvalidAnswer(f"non-finite number in {value!r}")
        canon_unit = norm_unit(str(unit))
        if not canon_unit:
            raise InvalidAnswer(f"missing unit in {value!r}")
        return [number, canon_unit]

    if answer_type == "tag":
        if not isinstance(value, str) or not value.strip():
            raise InvalidAnswer(f"expected a tag string, got {value!r}")
        return value.strip().upper()

    if answer_type == "tag_set":
        if isinstance(value, str):
            raw_items = [value]
        elif isinstance(value, list):
            if not all(isinstance(x, str) for x in value):
                raise InvalidAnswer("tag set must contain only strings")
            raw_items = value
        else:
            raise InvalidAnswer(f"expected a list of tags, got {value!r}")
        tags: list[str] = []
        for item in raw_items:
            for tag in _split_tags(item):
                up = tag.upper()
                if up not in ("NONE", "NULL"):
                    tags.append(up)
        return sorted(set(tags))

    if answer_type == "integer":
        if isinstance(value, bool):
            raise InvalidAnswer("expected an integer, got a boolean")
        if isinstance(value, int):
            return value
        if isinstance(value, float) and value.is_integer():
            return int(value)
        if isinstance(value, str) and _INT_RE.match(value.strip()):
            return int(float(value.strip()))
        raise InvalidAnswer(f"expected an integer, got {value!r}")

    if answer_type == "yes_no":
        if isinstance(value, str) and value.strip().lower() in ("yes", "no"):
            return value.strip().lower()
        raise InvalidAnswer(f"expected 'yes' or 'no', got {value!r}")

    raise InvalidAnswer(f"unknown answer type {answer_type!r}")


def tolerance_for(family: str, params: dict[str, Any], scene: Scene) -> float:
    """Accepted absolute error. D4: within ANSWER_TOLERANCE_TICKS minor ticks (0 = exact)."""
    if family == "F1":
        return float(ANSWER_TOLERANCE_TICKS * scene.gauge(params["tag"]).minor)
    return 0.0


def matches(answer_type: str, predicted: Any, truth: Any, tolerance: float = 0.0) -> bool:
    if answer_type == "number_unit":
        return predicted[1] == truth[1] and abs(predicted[0] - truth[0]) <= tolerance + 1e-9
    return predicted == truth


@dataclass(frozen=True)
class Outcome:
    status: str
    predicted: Any = None
    correct: bool | None = None
    prose_wrapped: bool = False
    reason: str = ""


def extract_json(text: str) -> tuple[dict | None, bool]:
    """Return (object, wrapped_in_prose). Accepts bare JSON, fenced JSON, or JSON inside prose."""
    try:
        obj = json.loads(text)
        return (obj, False) if isinstance(obj, dict) else (None, False)
    except json.JSONDecodeError:
        pass
    m = _JSON_OBJECT_RE.search(text)
    if m:
        try:
            obj = json.loads(m.group(0))
        except json.JSONDecodeError:
            return None, False
        if isinstance(obj, dict):
            return obj, True
    return None, False


def classify_reply(
    answer_type: str,
    text: str | None,
    *,
    truth: Any,
    tolerance: float = 0.0,
    error: str | None = None,
    refusal: bool = False,
) -> Outcome:
    """Classify one reply. Order: API error, refusal, parse failure, unanswerable, scored."""
    if error is not None:
        return Outcome(API_ERROR, reason=error)
    if refusal:
        return Outcome(REFUSAL, reason="model refused")
    if text is None or not text.strip():
        return Outcome(PARSE_FAILURE, reason="empty reply")

    obj, prose = extract_json(text)
    if obj is None:
        if _REFUSAL_RE.search(text):
            return Outcome(REFUSAL, reason="refusal text, no JSON object")
        return Outcome(PARSE_FAILURE, reason="no JSON object")
    if "answer" not in obj:
        return Outcome(PARSE_FAILURE, prose_wrapped=prose, reason="missing 'answer' field")
    if obj["answer"] is None:
        return Outcome(UNANSWERABLE, prose_wrapped=prose, reason="answer is null (cannot read)")
    try:
        predicted = parse_answer(answer_type, obj["answer"])
    except InvalidAnswer as exc:
        if isinstance(obj["answer"], str) and _REFUSAL_RE.search(obj["answer"]):
            return Outcome(REFUSAL, prose_wrapped=prose, reason="refusal inside answer field")
        return Outcome(PARSE_FAILURE, prose_wrapped=prose, reason=f"invalid answer: {exc}")
    correct = matches(answer_type, predicted, truth, tolerance)
    return Outcome(SCORED, predicted=predicted, correct=correct, prose_wrapped=prose)


def _confusable(tags: set[str]) -> bool:
    return any(is_near_miss(a, b) for a in tags for b in tags if a != b)


def error_category(family: str, answer_type: str, predicted: Any, truth: Any) -> str:
    """Map a wrong scored answer to one taxonomy bucket (see TAXONOMY)."""
    if family == "F1":
        return "wrong_unit" if predicted[1] != truth[1] else "misread_angle"
    if family == "F2":
        return "tag_confusion" if _confusable(set(predicted) ^ set(truth)) else "misread_angle"
    if family == "F3":
        return "state_misread"
    if family == "F4":
        return "tag_confusion" if is_near_miss(predicted, truth) else "spatial_misread"
    if family == "F5":
        return "missed_link"
    if family == "F6":
        return "tag_confusion" if answer_type == "yes_no" else "misread_angle"
    return "other"


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float | None, float | None]:
    """95% Wilson score interval for k successes in n trials."""
    if n == 0:
        return None, None
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)


def _block(records: list[dict[str, Any]]) -> dict[str, Any]:
    scored = [r for r in records if r["status"] == SCORED]
    correct = sum(1 for r in scored if r["correct"])
    lo, hi = wilson(correct, len(scored))
    return {
        "tasks": len(records),
        "scored": len(scored),
        "correct": correct,
        "accuracy": round(correct / len(scored), 4) if scored else None,
        "ci95": [lo, hi],
        "statuses": {s: sum(1 for r in records if r["status"] == s) for s in STATUSES},
        "prose_wrapped": sum(1 for r in records if r.get("prose_wrapped")),
    }


def summarize(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Accuracy over scored replies only, plus status counts and the error taxonomy."""
    families = sorted({r["family"] for r in records})
    tiers = sorted({r["tier"] for r in records})
    answer_types = sorted({r["answer_type"] for r in records})
    cells = {
        f"{f}|{t}": _block([r for r in records if r["family"] == f and r["tier"] == t])
        for f in families
        for t in tiers
    }
    taxonomy = Counter(r["category"] for r in records if r.get("category"))
    return {
        "overall": _block(records),
        "by_family": {f: _block([r for r in records if r["family"] == f]) for f in families},
        "by_tier": {t: _block([r for r in records if r["tier"] == t]) for t in tiers},
        "by_answer_type": {a: _block([r for r in records if r["answer_type"] == a]) for a in answer_types},
        "by_cell": cells,
        "taxonomy": {k: taxonomy.get(k, 0) for k in TAXONOMY},
    }
