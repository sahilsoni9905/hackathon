"""Question families: emit a question only when exactly one answer exists."""

from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field
from typing import Any

from .config import LAMP_COLORS
from .oracle import (
    DIRECTIONS,
    count_lamps_color,
    count_shut_valves,
    format_reading,
    higher_gauge,
    neighbour_tag,
    out_of_band_tags,
    pipe_gauges_above_zero,
    read_gauge,
    recompute,
    tag_present,
    twin_tag,
    near_miss_gauge_pairs,
)
from .scene import Scene

FAMILIES = ("F1", "F2", "F3", "F4", "F5", "F6")

_TEMPLATES: dict[str, list[str]] = {
    "F1": [
        "What does {tag} read, with unit?",
        "Report the current reading of {tag}, including the unit.",
        "Read the value shown on {tag} and include its unit.",
    ],
    "F2": [
        "Name every instrument outside its tolerance band.",
        "Which gauges are reading outside their painted tolerance band?",
        "List all instruments whose reading is outside the tolerance band.",
    ],
    "F3_valves": [
        "How many valves are shut?",
        "Count the shut valves on this panel.",
        "What is the number of valves in the shut state?",
    ],
    "F3_lamps": [
        "How many lamps are {color}?",
        "Count the {color} lamps on this panel.",
        "How many {color} indicator lamps are lit?",
    ],
    "F4": [
        "Which instrument sits directly {direction} of {tag}?",
        "Name the instrument immediately {direction} of {tag}.",
        "Looking at the grid, what is directly {direction} of {tag}?",
    ],
    "F5": [
        "{valve} is shut. Which gauges on its line still read above zero?",
        "Given that {valve} is shut, which of its downstream gauges still show a reading above zero?",
        "{valve} is closed. List the gauges on its pipe that still read above zero.",
    ],
    "F6_presence": [
        "Is there an instrument tagged {query_tag} on this panel?",
        "Does this panel include an instrument with tag {query_tag}?",
        "Is tag {query_tag} present among the instruments?",
    ],
    "F6_higher": [
        "Which of {tag_a} and {tag_b} reads higher?",
        "Between {tag_a} and {tag_b}, which instrument shows the higher reading?",
        "Compare {tag_a} and {tag_b}: which one reads higher?",
    ],
}


@dataclass
class QuestionSpec:
    family: str
    question: str
    answer: Any
    answer_type: str
    references: list[str]
    params: dict[str, Any] = field(default_factory=dict)

    def to_public(self) -> dict:
        """Public question.json payload (no answer)."""
        return {
            "family": self.family,
            "question": self.question,
            "answer_type": self.answer_type,
            "references": list(self.references),
        }

    def to_answer(self) -> dict:
        return {
            "family": self.family,
            "answer": self.answer,
            "answer_type": self.answer_type,
            "params": dict(self.params),
        }

    def to_dict(self) -> dict:
        return asdict(self)


def _pick(rng: random.Random, templates: list[str], **kwargs: str) -> str:
    return rng.choice(templates).format(**kwargs)


def _try_f1(scene: Scene, rng: random.Random) -> QuestionSpec | None:
    if not scene.gauges:
        return None
    g = rng.choice(scene.gauges)
    reading = read_gauge(scene, g.tag)
    answer = format_reading(reading["value"], reading["unit"])
    # Leakage: numeric value must not appear in the question text.
    q = _pick(rng, _TEMPLATES["F1"], tag=g.tag)
    if str(reading["value"]) in q:
        return None
    return QuestionSpec(
        family="F1",
        question=q,
        answer=answer,
        answer_type="number_unit",
        references=[g.tag],
        params={"tag": g.tag},
    )


def _try_f2(scene: Scene, rng: random.Random) -> QuestionSpec | None:
    tags = out_of_band_tags(scene)
    if not tags:
        return None  # empty set declined
    q = _pick(rng, _TEMPLATES["F2"])
    # Leakage: no answer tag should appear verbatim as the full answer dump
    for t in tags:
        if t in q:
            return None
    return QuestionSpec(
        family="F2",
        question=q,
        answer=tags,
        answer_type="tag_set",
        references=list(tags),
        params={},
    )


def _try_f3(scene: Scene, rng: random.Random) -> QuestionSpec | None:
    if rng.random() < 0.5 and scene.valves:
        answer = count_shut_valves(scene)
        q = _pick(rng, _TEMPLATES["F3_valves"])
        if str(answer) in q:
            return None
        refs = [v.tag for v in scene.valves]
        return QuestionSpec(
            family="F3",
            question=q,
            answer=answer,
            answer_type="integer",
            references=refs,
            params={"kind": "valves_shut"},
        )
    if not scene.lamps:
        return None
    color = rng.choice(LAMP_COLORS)
    answer = count_lamps_color(scene, color)
    q = _pick(rng, _TEMPLATES["F3_lamps"], color=color)
    if str(answer) in q:
        return None
    refs = [lamp.tag for lamp in scene.lamps if lamp.color == color] or [lamp.tag for lamp in scene.lamps]
    return QuestionSpec(
        family="F3",
        question=q,
        answer=answer,
        answer_type="integer",
        references=sorted(set(refs)),
        params={"kind": "lamps_color", "color": color},
    )


def _try_f4(scene: Scene, rng: random.Random) -> QuestionSpec | None:
    items = [*scene.gauges, *scene.valves, *scene.lamps]
    rng.shuffle(items)
    dirs = list(DIRECTIONS)
    rng.shuffle(dirs)
    for item in items:
        for direction in dirs:
            nb = neighbour_tag(scene, item.tag, direction)
            if nb is None:
                continue
            q = _pick(rng, _TEMPLATES["F4"], direction=direction, tag=item.tag)
            if nb in q:  # leakage of answer tag
                continue
            return QuestionSpec(
                family="F4",
                question=q,
                answer=nb,
                answer_type="tag",
                references=[item.tag, nb],
                params={"tag": item.tag, "direction": direction},
            )
    return None


def _try_f5(scene: Scene, rng: random.Random) -> QuestionSpec | None:
    shut = [v for v in scene.valves if v.state == "shut"]
    rng.shuffle(shut)
    for v in shut:
        above = pipe_gauges_above_zero(scene, v.tag)
        if not above:
            continue  # empty set declined
        q = _pick(rng, _TEMPLATES["F5"], valve=v.tag)
        if any(t in q for t in above):
            continue
        return QuestionSpec(
            family="F5",
            question=q,
            answer=above,
            answer_type="tag_set",
            references=[v.tag, *above],
            params={"valve": v.tag},
        )
    return None


def _try_f6(scene: Scene, rng: random.Random) -> QuestionSpec | None:
    # Prefer compare-higher when a near-miss pair with unequal readings exists.
    pairs = near_miss_gauge_pairs(scene)
    unequal = [(a, b) for a, b in pairs if higher_gauge(scene, a, b) is not None]
    if unequal and rng.random() < 0.5:
        a, b = rng.choice(unequal)
        if rng.random() < 0.5:
            a, b = b, a
        winner = higher_gauge(scene, a, b)
        assert winner is not None
        q = _pick(rng, _TEMPLATES["F6_higher"], tag_a=a, tag_b=b)
        if winner not in (a, b):
            return None
        # Answer is one of the two tags mentioned — unavoidable mention of both
        # candidates; leakage lint allows tags that appear as question options.
        return QuestionSpec(
            family="F6",
            question=q,
            answer=winner,
            answer_type="tag",
            references=[a, b],
            params={"kind": "higher", "tag_a": a, "tag_b": b},
        )

    # Presence: ask about the twin of a random gauge (may or may not exist).
    if not scene.gauges:
        return None
    g = rng.choice(scene.gauges)
    query = twin_tag(g.tag)
    if query == g.tag:
        return None
    present = tag_present(scene, query)
    answer = "yes" if present else "no"
    q = _pick(rng, _TEMPLATES["F6_presence"], query_tag=query)
    if answer in q.lower().split():  # crude; templates don't contain yes/no
        pass
    refs = [g.tag] + ([query] if present else [])
    return QuestionSpec(
        family="F6",
        question=q,
        answer=answer,
        answer_type="yes_no",
        references=refs,
        params={"kind": "presence", "query_tag": query},
    )


_TRY = {
    "F1": _try_f1,
    "F2": _try_f2,
    "F3": _try_f3,
    "F4": _try_f4,
    "F5": _try_f5,
    "F6": _try_f6,
}


def try_family(scene: Scene, family: str, rng: random.Random) -> QuestionSpec | None:
    """Attempt one family; return None if the scene cannot support a unique answer."""
    fn = _TRY[family]
    return fn(scene, rng)


def sample_question(
    scene: Scene,
    rng: random.Random,
    *,
    prefer_family: str | None = None,
    max_attempts: int = 48,
) -> QuestionSpec:
    """Sample a valid question; prefers ``prefer_family`` then falls back."""
    order = list(FAMILIES)
    if prefer_family:
        order = [prefer_family] + [f for f in order if f != prefer_family]
    for _ in range(max_attempts):
        for fam in order:
            spec = try_family(scene, fam, rng)
            if spec is not None:
                # Confirm oracle recompute agrees.
                got = recompute(spec.family, scene, spec.params)
                if spec.family in ("F2", "F5"):
                    if sorted(got) != sorted(spec.answer):
                        continue
                elif got != spec.answer:
                    continue
                return spec
        rng.shuffle(order)
    raise RuntimeError(f"could not sample a question for scene {scene.scene_id}")


def family_feasible(scene: Scene, family: str, rng: random.Random, tries: int = 12) -> bool:
    for _ in range(tries):
        if try_family(scene, family, rng) is not None:
            return True
    return False


def leaks_answer(spec: QuestionSpec) -> bool:
    """True if the question text improperly contains the answer payload."""
    q = spec.question
    q_lower = q.lower()
    if spec.answer_type == "number_unit":
        # "5 bar" / value token
        value = str(spec.answer).split()[0]
        return value in q
    if spec.answer_type == "integer":
        return str(spec.answer) in q.split() or f" {spec.answer} " in f" {q} "
    if spec.answer_type == "yes_no":
        return spec.answer in q_lower.split()
    if spec.answer_type == "tag":
        # F6 higher mentions both tags by design; only fail if answer is the sole content leak
        # beyond being listed as an option. For F4, answer tag must not appear.
        if spec.family == "F6" and spec.params.get("kind") == "higher":
            return False
        return spec.answer in q
    if spec.answer_type == "tag_set":
        # Full set joined must not appear; individual tags also shouldn't for F2/F5.
        return any(t in q for t in spec.answer)
    return False
