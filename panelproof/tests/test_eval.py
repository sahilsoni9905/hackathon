"""Phase 6 — parser, scorer, taxonomy, provider adapters, cache, baselines, scorecard (no key needed)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from panelproof.evaluate import (
    CacheMiss,
    HttpProvider,
    HumanProvider,
    MockProvider,
    ProviderConfigError,
    ReplyCache,
    build_prompt,
    estimate,
    load_human_answers,
    load_tasks,
    make_provider,
    run_eval,
    stratified_order,
    write_human_sheet,
)
from panelproof.questions import FAMILIES
from panelproof.report import build_report
from panelproof.score import (
    API_ERROR,
    PARSE_FAILURE,
    REFUSAL,
    SCORED,
    UNANSWERABLE,
    classify_reply,
    error_category,
    parse_answer,
    summarize,
    wilson,
)
from panelproof.scene import is_near_miss

ROOT = Path(__file__).resolve().parents[1]
FULL = ROOT / "tasks" / "full"
needs_full = pytest.mark.skipif(not FULL.is_dir(), reason="run `panelproof scale` first")

TRUTH_40 = [40.0, "degc"]


@pytest.fixture(scope="module")
def full_tasks():
    return load_tasks(FULL)


# ---------------------------------------------------------------- reply parser

PARSER_CASES = [
    ('{"answer": "40 degC"}', SCORED, True, False),
    ('{"answer": "41 degC"}', SCORED, False, False),
    ('Sure! Here it is: {"answer": "40 degC"} hope that helps', SCORED, True, True),
    ('```json\n{"answer": "40 degC"}\n```', SCORED, True, True),
    ("{answer: 40 degC}", PARSE_FAILURE, None, False),
    ('{"value": "40 degC"}', PARSE_FAILURE, None, False),
    ('{"answer": "many degC"}', PARSE_FAILURE, None, False),
    ("", PARSE_FAILURE, None, False),
    ("I'm sorry, I can't read this image.", REFUSAL, None, False),
    ('{"answer": null}', UNANSWERABLE, None, False),
]


@pytest.mark.parametrize("text,status,correct,prose", PARSER_CASES)
def test_reply_parser_classifies_each_case(text, status, correct, prose):
    out = classify_reply("number_unit", text, truth=TRUTH_40)
    assert out.status == status
    assert out.correct == correct
    assert out.prose_wrapped == prose


def test_refusal_flag_and_api_error_are_never_wrong_answers():
    refused = classify_reply("number_unit", "", truth=TRUTH_40, refusal=True)
    failed = classify_reply("number_unit", None, truth=TRUTH_40, error="HTTP 500: boom")
    assert refused.status == REFUSAL and refused.correct is None
    assert failed.status == API_ERROR and failed.correct is None
    summary = summarize(
        [
            {"family": "F1", "tier": "easy", "answer_type": "number_unit", "status": REFUSAL, "correct": None, "category": None},
            {"family": "F1", "tier": "easy", "answer_type": "number_unit", "status": SCORED, "correct": True, "category": None},
        ]
    )
    assert summary["overall"]["accuracy"] == 1.0
    assert summary["overall"]["scored"] == 1 and summary["overall"]["tasks"] == 2


# ---------------------------------------------------------------- scorer


def test_number_unit_equivalences_and_failures():
    assert parse_answer("number_unit", "5 bar") == parse_answer("number_unit", "5.0 bar")
    assert parse_answer("number_unit", "40degC") == parse_answer("number_unit", "40 °C")
    assert parse_answer("number_unit", "5 bar") != parse_answer("number_unit", "5 psi")
    assert classify_reply("number_unit", '{"answer": "5 psi"}', truth=[5.0, "bar"]).correct is False
    assert classify_reply("number_unit", '{"answer": "5.5 bar"}', truth=[5.0, "bar"]).correct is False


def test_tolerance_accepts_only_within_band():
    assert classify_reply("number_unit", '{"answer": "5.5 bar"}', truth=[5.0, "bar"], tolerance=1.0).correct is True
    assert classify_reply("number_unit", '{"answer": "6.5 bar"}', truth=[5.0, "bar"], tolerance=1.0).correct is False


def test_tag_set_is_order_free_and_accepts_strings():
    truth = ["PT-101", "PT-110"]
    for reply in (
        '{"answer": ["PT-110", "PT-101"]}',
        '{"answer": "PT-101, PT-110"}',
        '{"answer": "pt-101 and pt-110"}',
    ):
        assert classify_reply("tag_set", reply, truth=truth).correct is True
    assert classify_reply("tag_set", '{"answer": "none"}', truth=[]).correct is True
    assert classify_reply("tag_set", '{"answer": []}', truth=["PT-101"]).correct is False


def test_integer_yes_no_and_tag_normalization():
    assert parse_answer("integer", "3") == parse_answer("integer", 3.0) == parse_answer("integer", "3.0") == 3
    with pytest.raises(Exception):
        parse_answer("integer", "three")
    with pytest.raises(Exception):
        parse_answer("integer", True)
    assert parse_answer("yes_no", "Yes") == "yes"
    with pytest.raises(Exception):
        parse_answer("yes_no", "maybe")
    assert parse_answer("tag", "  pt-101 ") == "PT-101"


def test_wilson_interval_brackets_the_point_estimate():
    lo, hi = wilson(18, 20)
    assert lo < 0.9 < hi
    assert wilson(0, 0) == (None, None)


# ---------------------------------------------------------------- taxonomy


@pytest.mark.parametrize(
    "family,answer_type,pred,truth,expected",
    [
        ("F1", "number_unit", [40.0, "bar"], [40.0, "degc"], "wrong_unit"),
        ("F1", "number_unit", [41.0, "degc"], [40.0, "degc"], "misread_angle"),
        ("F2", "tag_set", ["PT-110"], ["PT-101"], "tag_confusion"),
        ("F2", "tag_set", [], ["FT-601"], "misread_angle"),
        ("F3", "integer", 2, 3, "state_misread"),
        ("F4", "tag", "PT-110", "PT-101", "tag_confusion"),
        ("F4", "tag", "LT-204", "PT-101", "spatial_misread"),
        ("F5", "tag_set", [], ["FT-623"], "missed_link"),
        ("F6", "yes_no", "yes", "no", "tag_confusion"),
        ("F6", "tag", "TT-514", "TT-541", "misread_angle"),
    ],
)
def test_error_taxonomy_buckets(family, answer_type, pred, truth, expected):
    assert error_category(family, answer_type, pred, truth) == expected


def test_taxonomy_uses_the_same_near_miss_rule_as_the_generator():
    assert is_near_miss("PT-101", "PT-110")


# ---------------------------------------------------------------- providers


def test_missing_keys_and_unknown_providers_fail_clearly():
    with pytest.raises(ProviderConfigError, match="OPENAI_API_KEY"):
        make_provider("openai:some-model", env={})
    with pytest.raises(ProviderConfigError, match="ANTHROPIC_API_KEY"):
        make_provider("anthropic:some-model", env={})
    with pytest.raises(ProviderConfigError, match="unknown provider"):
        make_provider("gemini:x", env={})
    with pytest.raises(ProviderConfigError, match="model id"):
        make_provider("openai:", env={"OPENAI_API_KEY": "k"})


def test_mock_providers_do_not_need_keys():
    p = make_provider("oracle", all_tasks=[], env={})
    assert p.remote is False and p.spec == "oracle"


class Recorder:
    """Fake HTTP transport: records each call and answers with ``fn``."""

    def __init__(self, fn):
        self.fn = fn
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def __call__(self, url, headers, body, timeout):
        self.calls.append((url, body))
        return self.fn(url, headers, body, timeout)


def _question_of(body: dict[str, Any]) -> str:
    parts = body["messages"][0]["content"]
    text = [p["text"] for p in parts if p.get("type") == "text"][0]
    return text.split("Question: ", 1)[1]


def _answering(answers_by_question: dict[str, Any], kind: str = "openai"):
    def fn(url, headers, body, timeout):
        value = answers_by_question[_question_of(body)]
        payload = json.dumps({"answer": value})
        if kind == "openai":
            return 200, {"choices": [{"message": {"content": payload}}], "usage": {"prompt_tokens": 10, "completion_tokens": 5}}
        return 200, {"content": [{"type": "text", "text": payload}], "usage": {"input_tokens": 10, "output_tokens": 5}}

    return fn


def _http(transport, kind="openai", **kw):
    return HttpProvider(
        kind,
        "test-model",
        api_key="k",
        base_url="https://example.test/v1",
        transport=transport,
        sleep=lambda s: None,
        min_interval=0.0,
        **kw,
    )


@needs_full
def test_openai_request_carries_the_image_and_json_mode(full_tasks):
    t = full_tasks[0]
    rec = Recorder(_answering({t.question: t.raw_answer}))
    reply = _http(rec).ask(t, build_prompt(t.answer_type, t.question))
    url, body = rec.calls[0]
    assert url == "https://example.test/v1/chat/completions"
    parts = body["messages"][0]["content"]
    assert parts[0]["type"] == "image_url"
    assert parts[0]["image_url"]["url"].startswith("data:image/png;base64,")
    assert body["response_format"] == {"type": "json_object"}
    assert (reply.tokens_in, reply.tokens_out) == (10, 5)


@needs_full
def test_anthropic_request_carries_the_image(full_tasks):
    t = full_tasks[0]
    rec = Recorder(_answering({t.question: t.raw_answer}, kind="anthropic"))
    p = _http(rec, kind="anthropic")
    reply = p.ask(t, build_prompt(t.answer_type, t.question))
    url, body = rec.calls[0]
    assert url == "https://example.test/v1/messages"
    assert body["messages"][0]["content"][0]["type"] == "image"
    assert reply.text and json.loads(reply.text)["answer"] == t.raw_answer


@needs_full
def test_noimage_control_sends_no_picture(full_tasks):
    t = full_tasks[0]
    rec = Recorder(_answering({t.question: t.raw_answer}))
    p = _http(rec, uses_image=False)
    assert p.spec.endswith(":noimage")
    p.ask(t, build_prompt(t.answer_type, t.question))
    parts = rec.calls[0][1]["messages"][0]["content"]
    assert all(part["type"] == "text" for part in parts)


@needs_full
def test_retries_on_rate_limit_then_succeeds(full_tasks):
    t = full_tasks[0]
    ok = _answering({t.question: t.raw_answer})(None, None, {"messages": [{"content": [{"type": "text", "text": f"Question: {t.question}"}]}]}, 1)
    script = [(429, {"error": {"message": "slow down"}}), (503, {}), ok]
    rec = Recorder(lambda *a: script.pop(0))
    reply = _http(rec, max_retries=4).ask(t, build_prompt(t.answer_type, t.question))
    assert len(rec.calls) == 3
    assert reply.error is None and reply.text is not None


@needs_full
def test_non_retryable_error_is_reported_not_retried(full_tasks):
    t = full_tasks[0]
    rec = Recorder(lambda *a: (400, {"error": {"message": "bad request"}}))
    reply = _http(rec).ask(t, build_prompt(t.answer_type, t.question))
    assert len(rec.calls) == 1
    assert reply.error.startswith("HTTP 400")
    assert classify_reply(t.answer_type, reply.text, truth=t.truth, error=reply.error).status == API_ERROR


@needs_full
def test_openai_refusal_field_is_classified_as_refusal(full_tasks):
    t = full_tasks[0]
    rec = Recorder(lambda *a: (200, {"choices": [{"message": {"content": None, "refusal": "I can't help with that."}}]}))
    reply = _http(rec).ask(t, build_prompt(t.answer_type, t.question))
    assert reply.refusal is True
    assert classify_reply(t.answer_type, reply.text, truth=t.truth, refusal=reply.refusal).status == REFUSAL


# ---------------------------------------------------------------- cache and run loop


@needs_full
def test_second_run_makes_zero_api_calls(full_tasks, tmp_path):
    subset = stratified_order(full_tasks)[:6]
    answers = {t.question: t.raw_answer for t in subset}
    first = Recorder(_answering(answers))
    r1 = run_eval(_http(first), subset, cache_dir=tmp_path / "cache", out_dir=tmp_path / "runs1")
    assert r1["meta"]["stats"]["api_calls"] == 6
    assert len(first.calls) == 6

    second = Recorder(lambda *a: (500, {"error": {"message": "must not be called"}}))
    r2 = run_eval(_http(second), subset, cache_dir=tmp_path / "cache", out_dir=tmp_path / "runs2")
    assert second.calls == []
    assert r2["meta"]["stats"]["api_calls"] == 0
    assert r2["meta"]["stats"]["cache_hits"] == 6
    assert r1["meta"]["summary"] == r2["meta"]["summary"]
    assert [r["predicted"] for r in r1["records"]] == [r["predicted"] for r in r2["records"]]


@needs_full
def test_cache_only_refuses_to_go_online(full_tasks, tmp_path):
    subset = stratified_order(full_tasks)[:2]
    rec = Recorder(_answering({}))
    with pytest.raises(CacheMiss):
        run_eval(_http(rec), subset, cache_dir=tmp_path / "empty", out_dir=tmp_path / "runs", cache_only=True)
    assert rec.calls == []


@needs_full
def test_estimate_counts_live_calls_and_cache_hits(full_tasks, tmp_path):
    subset = stratified_order(full_tasks)[:6]
    cache = ReplyCache(tmp_path / "cache")
    provider = _http(Recorder(_answering({t.question: t.raw_answer for t in subset})))
    est = estimate(subset, provider, cache)
    assert est["live_calls"] == 6 and est["cache_hits"] == 0 and est["cost_usd_est"] is None
    priced = estimate(subset, provider, cache, price_in=1.0, price_out=2.0)
    assert priced["cost_usd_est"] is not None and priced["cost_usd_est"] > 0


# ---------------------------------------------------------------- baselines and human sheet


@needs_full
def test_smoke_prefix_covers_every_family_and_cell(full_tasks):
    prefix = stratified_order(full_tasks)[:36]
    assert {t.family for t in prefix} == set(FAMILIES)
    assert len({(t.family, t.tier) for t in prefix}) == 18


@needs_full
def test_oracle_scores_every_task_and_uses_no_network(full_tasks, tmp_path):
    res = run_eval(MockProvider("oracle", full_tasks), stratified_order(full_tasks), cache_dir=tmp_path / "c", out_dir=tmp_path / "r")
    s = res["meta"]["summary"]
    assert s["scored"] == len(full_tasks) == 240
    assert s["accuracy"] == 1.0
    assert res["meta"]["stats"]["api_calls"] == 0


@needs_full
def test_blind_and_random_baselines_are_near_chance(full_tasks, tmp_path):
    for kind in ("blind", "random", "majority"):
        res = run_eval(MockProvider(kind, full_tasks), full_tasks, cache_dir=tmp_path / "c", out_dir=tmp_path / "r")
        acc = res["meta"]["summary"]["accuracy"]
        assert acc is not None and acc < 0.25, (kind, acc)
    res = run_eval(MockProvider("blind", full_tasks), full_tasks, cache_dir=tmp_path / "c", out_dir=tmp_path / "r")
    yn = res["summary"]["by_answer_type"]["yes_no"]
    assert 0.25 <= yn["accuracy"] <= 0.75, yn


@needs_full
def test_human_sheet_round_trip(full_tasks, tmp_path):
    answers = tmp_path / "answers.json"
    sheet = tmp_path / "sheet.md"
    folders = write_human_sheet(full_tasks, answers_path=answers, sheet_path=sheet, n=20)
    assert len(folders) == 20
    assert len({t for t in folders}) == 20
    assert all(f in sheet.read_text(encoding="utf-8") for f in folders)
    assert load_human_answers(answers) == {}

    blank = json.loads(answers.read_text(encoding="utf-8"))
    truth = {t.folder: t.raw_answer for t in full_tasks}
    blank[folders[0]] = truth[folders[0]]
    blank[folders[1]] = None  # cannot read from the image
    answers.write_text(json.dumps(blank), encoding="utf-8")
    loaded = load_human_answers(answers)
    assert set(loaded) == {folders[0], folders[1]}
    subset = [t for t in full_tasks if t.folder in loaded]
    res = run_eval(HumanProvider(loaded), subset, cache_dir=tmp_path / "c", out_dir=tmp_path / "r")
    statuses = sorted(r["status"] for r in res["records"])
    assert statuses == [SCORED, UNANSWERABLE]
    assert res["meta"]["summary"]["accuracy"] == 1.0


# ---------------------------------------------------------------- scorecard without a key


@needs_full
def test_scorecard_rebuilds_from_saved_runs_with_no_key(full_tasks, tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    runs = tmp_path / "runs"
    subset = stratified_order(full_tasks)[:30]
    run_eval(MockProvider("oracle", full_tasks), subset, cache_dir=tmp_path / "c", out_dir=runs)
    run_eval(MockProvider("blind", full_tasks), subset, cache_dir=tmp_path / "c", out_dir=runs)

    evidence = tmp_path / "evidence"
    out = build_report(runs, evidence, FULL)
    md = (evidence / "scorecard.md").read_text(encoding="utf-8")
    assert "Accuracy by family and tier" in md
    assert "Error taxonomy" in md
    assert "Failure gallery" in md
    by_spec = {r["spec"]: r for r in out["runs"]}
    assert by_spec["oracle"]["overall"]["accuracy"] == 1.0
    assert by_spec["blind"]["overall"]["accuracy"] < 0.5
    assert 5 <= len(out["gallery"]) <= 8
    assert all((evidence / g["image"]).is_file() for g in out["gallery"])
    assert (evidence / "scorecard.json").is_file()


def test_report_without_runs_is_an_error(tmp_path):
    from panelproof.report import build_report as build

    with pytest.raises(RuntimeError, match="no runs found"):
        build(tmp_path / "none", tmp_path / "ev", tmp_path / "tasks")
