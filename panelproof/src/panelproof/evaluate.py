"""Phase 6 — model harness: prompt, provider adapters, response cache, baselines, run loop.

Keys are read only from environment variables. Only ``HttpProvider`` touches the
network; mock baselines, the human sheet, scoring and reporting run offline.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import random
import re
import time
import urllib.error
import urllib.request
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

from .config import MASTER_SEED, TIER_NAMES
from .questions import FAMILIES
from .scene import Scene
from .score import (
    SCORED,
    classify_reply,
    error_category,
    parse_answer,
    summarize,
    tolerance_for,
)

PROMPT_VERSION = 1
MOCK_KINDS = ("oracle", "blind", "majority", "random")
REMOTE_KINDS = ("openai", "anthropic")
HUMAN_KIND = "human"
RETRY_STATUS = frozenset({408, 409, 429, 500, 502, 503, 504, 529})
LIVE_CALL_CONFIRM_THRESHOLD = 40
OUTPUT_TOKENS_ESTIMATE = 16
MAX_REPLY_TOKENS = 200

ANSWER_FORMAT = {
    "number_unit": 'a string "<number> <unit>", for example "5.0 bar"',
    "tag": 'the instrument tag as a string, for example "PT-101"',
    "tag_set": 'a JSON array of tag strings, for example ["PT-101", "PT-110"], or [] if there are none',
    "integer": "a single integer, for example 3",
    "yes_no": 'the string "yes" or "no"',
}


class ProviderConfigError(RuntimeError):
    """A provider cannot run: unknown name, missing model id, or missing API key."""


class CacheMiss(RuntimeError):
    """``cache_only`` was requested but a live reply is not stored."""


def build_prompt(answer_type: str, question: str) -> str:
    return (
        "You are reading a process-control instrument panel image. "
        "Use only what is painted in the image. "
        'Reply with JSON only, in the form {"answer": ...}, where the value is '
        f"{ANSWER_FORMAT[answer_type]}.\n\nQuestion: {question}"
    )


@dataclass(frozen=True, eq=False)
class Task:
    folder: str
    path: Path
    tier: str
    family: str
    answer_type: str
    question: str
    params: dict[str, Any]
    raw_answer: Any
    truth: Any
    image_sha256: str
    tolerance: float
    scene: Scene = field(repr=False)

    @property
    def image_path(self) -> Path:
        return self.path / "image.png"


def load_tasks(root: str | Path, only: set[str] | None = None) -> list[Task]:
    """Load every complete task folder under ``root``, sorted by folder name."""
    root = Path(root)
    out: list[Task] = []
    for d in sorted(p for p in root.iterdir() if p.is_dir()):
        if only is not None and d.name not in only:
            continue
        needed = ("question.json", "answer.json", "meta.json", "scene.json", "image.png")
        if not all((d / n).is_file() for n in needed):
            continue
        q = json.loads((d / "question.json").read_text(encoding="utf-8"))
        a = json.loads((d / "answer.json").read_text(encoding="utf-8"))
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        scene = Scene.from_json((d / "scene.json").read_text(encoding="utf-8"))
        family = q["family"]
        params = a.get("params", {})
        out.append(
            Task(
                folder=d.name,
                path=d,
                tier=meta["tier"],
                family=family,
                answer_type=q["answer_type"],
                question=q["question"],
                params=params,
                raw_answer=a["answer"],
                truth=parse_answer(q["answer_type"], a["answer"]),
                image_sha256=meta["image_sha256"],
                tolerance=tolerance_for(family, params, scene),
                scene=scene,
            )
        )
    return out


def stratified_order(tasks: list[Task]) -> list[Task]:
    """Round-robin over (family, tier) cells so any prefix covers every cell evenly."""
    cells: dict[tuple[str, str], list[Task]] = {}
    for t in tasks:
        cells.setdefault((t.family, t.tier), []).append(t)
    keys = [(f, tr) for f in FAMILIES for tr in TIER_NAMES if (f, tr) in cells]
    out: list[Task] = []
    i = 0
    while len(out) < len(tasks):
        for k in keys:
            if i < len(cells[k]):
                out.append(cells[k][i])
        i += 1
    return out


@dataclass
class RawReply:
    text: str | None = None
    error: str | None = None
    refusal: bool = False
    tokens_in: int = 0
    tokens_out: int = 0


def _rng(folder: str, salt: str) -> random.Random:
    digest = hashlib.sha256(f"{MASTER_SEED}:{salt}:{folder}".encode()).hexdigest()
    return random.Random(int(digest[:16], 16))


def _majority_value(group: list[Any]) -> Any:
    counts = Counter(json.dumps(v, sort_keys=True) for v in group)
    best = max(counts.items(), key=lambda kv: (kv[1], kv[0]))[0]
    return json.loads(best)


class MockProvider:
    """Offline baselines. None of them reads the image.

    oracle    returns the answer key (must score 100%; proves task and scorer agree)
    blind     samples from the answer distribution of its family and answer type
    majority  always gives the most common answer of its family and answer type
    random    picks uniformly among the distinct answers of its family and answer type
    """

    remote = False
    cacheable = False
    uses_image = False

    def __init__(self, kind: str, all_tasks: list[Task]):
        if kind not in MOCK_KINDS:
            raise ProviderConfigError(f"unknown mock kind {kind!r}")
        self.kind = kind
        self.spec = kind
        self._groups: dict[tuple[str, str], list[Any]] = {}
        for t in all_tasks:
            self._groups.setdefault((t.family, t.answer_type), []).append(t.raw_answer)

    def ask(self, task: Task, prompt: str) -> RawReply:
        group = self._groups[(task.family, task.answer_type)]
        if self.kind == "oracle":
            value = task.raw_answer
        elif self.kind == "majority":
            value = _majority_value(group)
        elif self.kind == "random":
            distinct = sorted({json.dumps(v, sort_keys=True) for v in group})
            value = json.loads(_rng(task.folder, "random").choice(distinct))
        else:
            value = _rng(task.folder, "blind").choice(group)
        return RawReply(text=json.dumps({"answer": value}))


class HumanProvider:
    """Replays a human answer sheet. Blank entries are skipped before this runs."""

    remote = False
    cacheable = False
    uses_image = True
    kind = HUMAN_KIND
    spec = HUMAN_KIND

    def __init__(self, answers: dict[str, Any]):
        self.answers = answers

    def ask(self, task: Task, prompt: str) -> RawReply:
        return RawReply(text=json.dumps({"answer": self.answers[task.folder]}))


Transport = Callable[[str, dict[str, str], dict[str, Any], float], tuple[int, dict[str, Any]]]


def urllib_transport(url: str, headers: dict[str, str], body: dict[str, Any], timeout: float) -> tuple[int, dict[str, Any]]:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        try:
            payload = json.loads(exc.read().decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError):
            payload = {"error": {"message": str(exc)}}
        return exc.code, payload
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return 0, {"error": {"message": f"network: {exc}"}}


def _error_message(data: dict[str, Any]) -> str:
    err = data.get("error")
    if isinstance(err, dict):
        return str(err.get("message", err))
    return str(err or data)[:300]


class HttpProvider:
    """OpenAI-compatible chat completions or Anthropic messages, with an image input."""

    remote = True
    cacheable = True

    def __init__(
        self,
        kind: str,
        model_id: str,
        *,
        api_key: str,
        base_url: str,
        uses_image: bool = True,
        transport: Transport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        min_interval: float = 0.5,
        max_retries: int = 4,
        timeout: float = 120.0,
    ):
        if kind not in REMOTE_KINDS:
            raise ProviderConfigError(f"{kind!r} is not a remote provider")
        self.kind = kind
        self.model_id = model_id
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.uses_image = uses_image
        self.spec = f"{kind}:{model_id}" + ("" if uses_image else ":noimage")
        self.transport = transport or urllib_transport
        self.sleep = sleep
        self.min_interval = min_interval
        self.max_retries = max_retries
        self.timeout = timeout
        self._last_call = 0.0

    def _image_b64(self, task: Task) -> str:
        return base64.b64encode(task.image_path.read_bytes()).decode("ascii")

    def _build(self, task: Task, prompt: str) -> tuple[str, dict[str, str], dict[str, Any]]:
        if self.kind == "openai":
            content: list[dict[str, Any]] = []
            if self.uses_image:
                content.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{self._image_b64(task)}"}})
            content.append({"type": "text", "text": prompt})
            body = {
                "model": self.model_id,
                "messages": [{"role": "user", "content": content}],
                "temperature": 0,
                "max_tokens": MAX_REPLY_TOKENS,
                "response_format": {"type": "json_object"},
            }
            headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
            return f"{self.base_url}/chat/completions", headers, body

        content = []
        if self.uses_image:
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": self._image_b64(task)}})
        content.append({"type": "text", "text": prompt})
        body = {
            "model": self.model_id,
            "max_tokens": MAX_REPLY_TOKENS,
            "temperature": 0,
            "messages": [{"role": "user", "content": content}],
        }
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        return f"{self.base_url}/messages", headers, body

    def _extract(self, data: dict[str, Any]) -> RawReply:
        if self.kind == "openai":
            choices = data.get("choices")
            if not choices:
                return RawReply(error="malformed response: no choices")
            message = choices[0].get("message", {})
            usage = data.get("usage", {})
            tin, tout = usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)
            if message.get("refusal"):
                return RawReply(text=str(message["refusal"]), refusal=True, tokens_in=tin, tokens_out=tout)
            return RawReply(text=message.get("content") or "", tokens_in=tin, tokens_out=tout)

        usage = data.get("usage", {})
        tin, tout = usage.get("input_tokens", 0), usage.get("output_tokens", 0)
        if data.get("stop_reason") == "refusal":
            text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
            return RawReply(text=text, refusal=True, tokens_in=tin, tokens_out=tout)
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        return RawReply(text=text, tokens_in=tin, tokens_out=tout)

    def ask(self, task: Task, prompt: str) -> RawReply:
        url, headers, body = self._build(task, prompt)
        last = "no attempt"
        for attempt in range(self.max_retries + 1):
            wait = self.min_interval - (time.monotonic() - self._last_call)
            if wait > 0:
                self.sleep(wait)
            self._last_call = time.monotonic()
            status, data = self.transport(url, headers, body, self.timeout)
            if status == 200:
                return self._extract(data)
            last = f"HTTP {status}: {_error_message(data)}"
            if status in RETRY_STATUS or status == 0:
                self.sleep(min(30.0, 2.0**attempt))
                continue
            return RawReply(error=last)
        return RawReply(error=f"gave up after {self.max_retries + 1} attempts: {last}")


def make_provider(
    spec: str,
    *,
    all_tasks: list[Task] | None = None,
    human_answers: dict[str, Any] | None = None,
    use_image: bool = True,
    env: dict[str, str] | None = None,
    transport: Transport | None = None,
    sleep: Callable[[float], None] = time.sleep,
    min_interval: float = 0.5,
) -> Any:
    env = dict(os.environ) if env is None else env
    kind, _, model = spec.partition(":")
    if kind in MOCK_KINDS:
        return MockProvider(kind, all_tasks or [])
    if kind == HUMAN_KIND:
        if human_answers is None:
            raise ProviderConfigError("human provider needs an answers file (evidence/human/answers.json)")
        return HumanProvider(human_answers)
    if kind == "openai":
        var, base = "OPENAI_API_KEY", env.get("PANELPROOF_OPENAI_BASE_URL", "https://api.openai.com/v1")
    elif kind == "anthropic":
        var, base = "ANTHROPIC_API_KEY", env.get("PANELPROOF_ANTHROPIC_BASE_URL", "https://api.anthropic.com/v1")
    else:
        raise ProviderConfigError(
            f"unknown provider {kind!r}; use openai:<model>, anthropic:<model>, "
            "human, or a mock (oracle, blind, majority, random)"
        )
    if not model:
        raise ProviderConfigError(f"{kind} needs a model id, for example {kind}:<model>")
    key = env.get(var)
    if not key:
        raise ProviderConfigError(
            f"{var} is not set. Export it, or run a mock provider (oracle, blind, majority, random) offline."
        )
    return HttpProvider(
        kind,
        model,
        api_key=key,
        base_url=base,
        uses_image=use_image,
        transport=transport,
        sleep=sleep,
        min_interval=min_interval,
    )


class ReplyCache:
    """Stores completed live replies, one JSON file per (provider, task, prompt)."""

    def __init__(self, root: str | Path):
        self.root = Path(root)

    def _path(self, key: str) -> Path:
        return self.root / key[:2] / f"{key}.json"

    def get(self, key: str) -> dict[str, Any] | None:
        p = self._path(key)
        if not p.is_file():
            return None
        return json.loads(p.read_text(encoding="utf-8"))

    def put(self, key: str, payload: dict[str, Any]) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(payload, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def cache_key(provider: Any, task: Task, prompt: str) -> str:
    blob = json.dumps(
        {
            "v": PROMPT_VERSION,
            "spec": provider.spec,
            "folder": task.folder,
            "image": task.image_sha256 if provider.uses_image else "",
            "prompt": prompt,
        },
        sort_keys=True,
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _slug(spec: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", spec).strip("_")


def run_eval(
    provider: Any,
    tasks: list[Task],
    *,
    cache_dir: str | Path,
    out_dir: str | Path,
    cache_only: bool = False,
) -> dict[str, Any]:
    """Ask ``provider`` about every task, classify each reply, and write the run folder."""
    cache = ReplyCache(cache_dir)
    stats: dict[str, int] = {
        "tasks": len(tasks),
        "api_calls": 0,
        "cache_hits": 0,
        "tokens_in": 0,
        "tokens_out": 0,
        "failed_calls": 0,
    }
    records: list[dict[str, Any]] = []
    for task in tasks:
        prompt = build_prompt(task.answer_type, task.question)
        key = cache_key(provider, task, prompt)
        cached = cache.get(key) if provider.cacheable else None
        if cached is not None:
            reply = RawReply(**cached["reply"])
            hit = True
            stats["cache_hits"] += 1
        else:
            if cache_only and provider.remote:
                raise CacheMiss(f"no cached reply for {task.folder} from {provider.spec}; run online first")
            reply = provider.ask(task, prompt)
            hit = False
            if provider.remote:
                stats["api_calls"] += 1
                stats["tokens_in"] += reply.tokens_in
                stats["tokens_out"] += reply.tokens_out
            if reply.error is None and provider.cacheable:
                cache.put(key, {"key": key, "spec": provider.spec, "folder": task.folder, "reply": asdict(reply)})
        if reply.error is not None:
            stats["failed_calls"] += 1

        outcome = classify_reply(
            task.answer_type,
            reply.text,
            truth=task.truth,
            tolerance=task.tolerance,
            error=reply.error,
            refusal=reply.refusal,
        )
        category = None
        if outcome.status == SCORED and not outcome.correct:
            category = error_category(task.family, task.answer_type, outcome.predicted, task.truth)
        records.append(
            {
                "folder": task.folder,
                "family": task.family,
                "tier": task.tier,
                "answer_type": task.answer_type,
                "status": outcome.status,
                "correct": outcome.correct,
                "predicted": outcome.predicted,
                "truth": task.truth,
                "category": category,
                "prose_wrapped": outcome.prose_wrapped,
                "reason": outcome.reason,
                "raw": reply.text,
                "error": reply.error,
                "cache_hit": hit,
                "image_sha256": task.image_sha256,
            }
        )

    summary = summarize(records)
    run_dir = Path(out_dir) / _slug(provider.spec)
    run_dir.mkdir(parents=True, exist_ok=True)
    with (run_dir / "responses.jsonl").open("w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec, sort_keys=True) + "\n")
    meta = {
        "spec": provider.spec,
        "kind": provider.kind,
        "remote": provider.remote,
        "prompt_version": PROMPT_VERSION,
        "stats": stats,
        "summary": summary["overall"],
    }
    (run_dir / "run.json").write_text(json.dumps(meta, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return {"meta": meta, "records": records, "summary": summary, "run_dir": str(run_dir)}


def estimate(
    tasks: list[Task],
    provider: Any,
    cache: ReplyCache,
    *,
    price_in: float | None = None,
    price_out: float | None = None,
    image_tokens: int = 1500,
) -> dict[str, Any]:
    """Pre-run estimate. Token counts are approximate (about 4 characters per token plus image_tokens)."""
    misses = 0
    tokens_in = 0
    for t in tasks:
        prompt = build_prompt(t.answer_type, t.question)
        if provider.cacheable and cache.get(cache_key(provider, t, prompt)) is not None:
            continue
        misses += 1
        tokens_in += len(prompt) // 4 + (image_tokens if provider.uses_image else 0)
    live = misses if provider.remote else 0
    tokens_out = live * OUTPUT_TOKENS_ESTIMATE
    cost = None
    if provider.remote and price_in is not None and price_out is not None:
        cost = round(tokens_in / 1e6 * price_in + tokens_out / 1e6 * price_out, 4)
    return {
        "tasks": len(tasks),
        "live_calls": live,
        "cache_hits": len(tasks) - misses,
        "input_tokens_est": tokens_in if provider.remote else 0,
        "output_tokens_est": tokens_out,
        "cost_usd_est": cost,
    }


def load_human_answers(path: str | Path) -> dict[str, Any]:
    """Blank strings mean "not answered" and are dropped. ``null`` means "cannot read from the image"."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if not (isinstance(v, str) and v.strip() == "")}


def write_human_sheet(
    tasks: list[Task],
    *,
    answers_path: str | Path,
    sheet_path: str | Path,
    n: int = 20,
) -> list[str]:
    """Write a blank answer sheet and a markdown page that shows each image and question."""
    answers_path, sheet_path = Path(answers_path), Path(sheet_path)
    chosen = stratified_order(tasks)[:n]
    answers_path.parent.mkdir(parents=True, exist_ok=True)
    answers_path.write_text(
        json.dumps({t.folder: "" for t in chosen}, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    lines = [
        "# Human baseline sheet",
        "",
        f"{len(chosen)} tasks. Read each image and write your answer in `answers.json` "
        "in the format shown. Use `null` if the value cannot be read from the image. "
        "Leave a task blank to skip it.",
        "",
    ]
    for i, t in enumerate(chosen, 1):
        try:
            rel = os.path.relpath(t.image_path, sheet_path.parent)
        except ValueError:  # different drive on Windows: fall back to the absolute path
            rel = str(t.image_path.resolve())
        rel = rel.replace("\\", "/")
        lines += [
            f"## {i:02d}. `{t.folder}`",
            f"- family {t.family}, tier {t.tier}, answer format: {ANSWER_FORMAT[t.answer_type]}",
            f"- question: {t.question}",
            "",
            f"![{t.folder}]({rel})",
            "",
        ]
    sheet_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return [t.folder for t in chosen]
