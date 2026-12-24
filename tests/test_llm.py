import json
from types import SimpleNamespace

import groq
import httpx
import pytest
from google.genai import errors as genai_errors
from pydantic import SecretStr, ValidationError

from admission_bot.analyze.llm import (
    AllProvidersFailed,
    Deferred,
    FakeProvider,
    GeminiProvider,
    GroqProvider,
    LLMRouter,
    QuotaExhausted,
    UnsupportedInput,
    build_router,
)
from admission_bot.analyze.prompts import EXTRACTION_PROMPT
from admission_bot.analyze.schema import ExtractionResult
from admission_bot.config import Settings


def make_result(**over) -> ExtractionResult:
    data = {
        "is_admission_notice": True,
        "title_bn": "শিরোনাম",
        "summary_bn": "সারসংক্ষেপ",
        "facts": [],
        "confidence": 0.9,
    }
    data.update(over)
    return ExtractionResult(**data)


RESULT_JSON = json.dumps(
    {
        "is_admission_notice": True,
        "institution_name": "Dhaka University",
        "session": "2026-27",
        "title_bn": "ভর্তি বিজ্ঞপ্তি",
        "summary_bn": "আবেদন শুরু",
        "facts": [
            {
                "event_type": "application_start",
                "date": "2027-01-24",
                "evidence": "২৪ জানুয়ারি ২০২৭",
                "display_bn": "আবেদন শুরু",
            }
        ],
        "links": {"apply": "https://x.test/apply"},
        "confidence": 0.85,
    }
)


class Boom(Exception):
    pass


# ---- schema -----------------------------------------------------------------


def test_schema_rejects_confidence_out_of_range():
    with pytest.raises(ValidationError):
        make_result(confidence=1.5)
    with pytest.raises(ValidationError):
        make_result(confidence=-0.1)


def test_schema_truncates_summary_bn_to_400_chars():
    r = make_result(summary_bn="ক" * 520)
    assert len(r.summary_bn) == 400


def test_gemini_provider_sets_60s_http_timeout(monkeypatch):
    from google import genai
    from google.genai import types

    captured: dict = {}

    def fake_client(**kwargs):
        captured.update(kwargs)
        return FakeGeminiClient()

    monkeypatch.setattr(genai, "Client", fake_client)
    GeminiProvider("test-key", "gemini-flash-latest")
    assert captured["api_key"] == "test-key"
    assert isinstance(captured["http_options"], types.HttpOptions)
    assert captured["http_options"].timeout == 60_000


def test_schema_rejects_unknown_event_type_and_parses_dates():
    r = ExtractionResult.model_validate_json(RESULT_JSON)
    assert r.facts[0].date.isoformat() == "2027-01-24"
    assert r.facts[0].unit == ""
    bad = json.loads(RESULT_JSON)
    bad["facts"][0]["event_type"] = "party"
    with pytest.raises(ValidationError):
        ExtractionResult.model_validate(bad)


def test_links_is_a_closed_model_without_open_maps():
    r = ExtractionResult.model_validate_json(RESULT_JSON)
    assert r.links.apply == "https://x.test/apply"
    assert r.links.admit is None and r.links.official is None
    assert make_result().links.apply is None
    assert "additionalProperties" not in json.dumps(ExtractionResult.model_json_schema()["$defs"]["Links"])


def test_groq_partial_links_object_parses():
    body = json.loads(RESULT_JSON)
    body["links"] = {"result": "https://x.test/r"}
    r = GroqProvider("k", "m", client=FakeGroqClient(json.dumps(body))).extract("t", None)
    assert r.links.result == "https://x.test/r" and r.links.apply is None


def test_prompt_contains_required_rules():
    assert "verbatim" in EXTRACTION_PROMPT
    assert "never guess" in EXTRACTION_PROMPT
    assert "if a field is not stated, leave it null" in EXTRACTION_PROMPT.lower()
    assert "is_admission_notice" in EXTRACTION_PROMPT


# ---- router -----------------------------------------------------------------


def test_router_falls_back_on_exception():
    a = FakeProvider([Boom("down")], name="a")
    b = FakeProvider([make_result()], name="b")
    router = LLMRouter([a, b], max_calls=10)
    assert router.extract("text", None).title_bn == "শিরোনাম"
    assert (a.calls, b.calls) == (1, 1)
    assert router.calls_used == 2


def test_router_marks_provider_exhausted_for_rest_of_run():
    a = FakeProvider([QuotaExhausted("429")], name="a")
    b = FakeProvider([make_result(), make_result()], name="b")
    router = LLMRouter([a, b], max_calls=10)
    router.extract("t1", None)
    router.extract("t2", None)
    assert a.calls == 1  # not retried on the second document
    assert b.calls == 2


def test_router_raises_quota_when_all_exhausted():
    a = FakeProvider([QuotaExhausted("429")], name="a")
    b = FakeProvider([QuotaExhausted("429")], name="b")
    router = LLMRouter([a, b], max_calls=10)
    with pytest.raises(QuotaExhausted):
        router.extract("t", None)
    with pytest.raises(QuotaExhausted):  # still exhausted, no further calls
        router.extract("t", None)
    assert (a.calls, b.calls) == (1, 1)


def test_router_raises_quota_after_max_calls():
    a = FakeProvider([make_result(), make_result(), make_result()], name="a")
    router = LLMRouter([a], max_calls=2)
    router.extract("1", None)
    router.extract("2", None)
    with pytest.raises(QuotaExhausted):
        router.extract("3", None)
    assert a.calls == 2


def test_router_cap_counts_fallback_attempts():
    a = FakeProvider([Boom("x"), Boom("x")], name="a")
    b = FakeProvider([make_result()], name="b")
    router = LLMRouter([a, b], max_calls=1)
    with pytest.raises(QuotaExhausted):
        router.extract("t", None)  # a used the single call, b blocked by the cap
    assert b.calls == 0


def test_router_all_fail_raises_summary():
    a = FakeProvider([Boom("down")], name="a")
    b = FakeProvider([ValueError("bad json")], name="b")
    router = LLMRouter([a, b], max_calls=10)
    with pytest.raises(AllProvidersFailed) as ei:
        router.extract("t", None)
    msg = str(ei.value)
    assert "a: Boom: down" in msg and "b: ValueError: bad json" in msg


def test_router_without_providers_raises_all_failed():
    with pytest.raises(AllProvidersFailed):
        LLMRouter([], max_calls=5).extract("t", None)


def test_router_skips_unsupported_input_without_spending_a_call():
    class Stub:
        name = "groq"

        def extract(self, text, pdf):
            raise UnsupportedInput("pdf only")

    b = FakeProvider([make_result()], name="b")
    router = LLMRouter([Stub(), b], max_calls=1)
    assert router.extract(None, b"%PDF").confidence == 0.9
    assert router.calls_used == 1


def test_router_raises_deferred_when_exhausted_plus_unsupported():
    assert issubclass(Deferred, QuotaExhausted)
    gemini = FakeProvider([QuotaExhausted("429")], name="gemini")
    groq = FakeProvider([UnsupportedInput("text only"), make_result()], name="groq")
    router = LLMRouter([gemini, groq], max_calls=10)
    with pytest.raises(Deferred):
        router.extract(None, b"%PDF")
    # Remaining text-capable provider is still usable on the next document.
    assert router.extract("notice text", None).title_bn == "শিরোনাম"
    assert (gemini.calls, groq.calls) == (1, 2)


def test_router_raises_plain_quota_exhausted_when_all_exhausted_or_capped():
    a = FakeProvider([QuotaExhausted("429")], name="a")
    b = FakeProvider([QuotaExhausted("429")], name="b")
    with pytest.raises(QuotaExhausted) as ei:
        LLMRouter([a, b], max_calls=10).extract("t", None)
    assert type(ei.value) is QuotaExhausted

    c = FakeProvider([make_result()], name="c")
    router = LLMRouter([c], max_calls=1)
    router.extract("1", None)
    with pytest.raises(QuotaExhausted) as ei2:
        router.extract("2", None)
    assert type(ei2.value) is QuotaExhausted


# ---- gemini -----------------------------------------------------------------


class FakeGeminiClient:
    def __init__(self, response=None, error=None):
        self.response, self.error, self.kwargs = response, error, None
        self.models = SimpleNamespace(generate_content=self._gen)

    def _gen(self, **kwargs):
        self.kwargs = kwargs
        if self.error:
            raise self.error
        return self.response


def test_gemini_uses_parsed():
    parsed = make_result()
    c = FakeGeminiClient(SimpleNamespace(parsed=parsed, text="ignored"))
    p = GeminiProvider("k", "gemini-flash-latest", client=c)
    assert p.extract("notice text", None) is parsed
    assert c.kwargs["model"] == "gemini-flash-latest"
    cfg = c.kwargs["config"]
    assert cfg.response_mime_type == "application/json" and cfg.temperature == 0
    assert cfg.response_schema is ExtractionResult
    assert any("notice text" in str(x) for x in c.kwargs["contents"])


def test_gemini_falls_back_to_text_when_parsed_none():
    c = FakeGeminiClient(SimpleNamespace(parsed=None, text=RESULT_JSON))
    r = GeminiProvider("k", "m", client=c).extract("t", None)
    assert r.institution_name == "Dhaka University"


def test_gemini_raises_when_both_unusable():
    c = FakeGeminiClient(SimpleNamespace(parsed=None, text="not json"))
    with pytest.raises(ValidationError):
        GeminiProvider("k", "m", client=c).extract("t", None)


def test_gemini_pdf_sent_as_inline_part():
    c = FakeGeminiClient(SimpleNamespace(parsed=make_result(), text=""))
    GeminiProvider("k", "m", client=c).extract(None, b"%PDF-1.4")
    parts = c.kwargs["contents"]
    assert any(getattr(x, "inline_data", None) is not None for x in parts)
    assert any(x.inline_data.mime_type == "application/pdf" for x in parts if getattr(x, "inline_data", None))


def test_gemini_requires_some_input():
    c = FakeGeminiClient(SimpleNamespace(parsed=make_result(), text=""))
    with pytest.raises(UnsupportedInput):
        GeminiProvider("k", "m", client=c).extract(None, None)


def test_gemini_429_maps_to_quota_exhausted():
    body = {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "q"}}
    err = genai_errors.ClientError(429, body)
    p = GeminiProvider("k", "m", client=FakeGeminiClient(error=err))
    with pytest.raises(QuotaExhausted):
        p.extract("t", None)


def test_gemini_other_api_error_is_not_quota():
    err = genai_errors.ServerError(503, {"error": {"code": 503, "status": "UNAVAILABLE", "message": "x"}})
    p = GeminiProvider("k", "m", client=FakeGeminiClient(error=err))
    with pytest.raises(genai_errors.ServerError):
        p.extract("t", None)


# ---- groq -------------------------------------------------------------------


class FakeGroqClient:
    def __init__(self, content=None, error=None):
        self.content, self.error, self.kwargs = content, error, None
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.kwargs = kwargs
        if self.error:
            raise self.error
        msg = SimpleNamespace(content=self.content)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


def test_groq_parses_json_and_sends_schema_in_system_prompt():
    c = FakeGroqClient(RESULT_JSON)
    r = GroqProvider("k", "openai/gpt-oss-120b", client=c).extract("notice", None)
    assert r.session == "2026-27"
    kw = c.kwargs
    assert kw["model"] == "openai/gpt-oss-120b"
    assert kw["response_format"] == {"type": "json_object"}
    assert kw["temperature"] == 0
    system = kw["messages"][0]
    assert system["role"] == "system" and "is_admission_notice" in system["content"]
    assert "confidence" in system["content"]  # schema included
    assert kw["messages"][1] == {"role": "user", "content": "notice"}


def test_groq_pdf_only_unsupported():
    p = GroqProvider("k", "m", client=FakeGroqClient(RESULT_JSON))
    with pytest.raises(UnsupportedInput):
        p.extract(None, b"%PDF")


def test_groq_invalid_reply_raises_validation_error():
    p = GroqProvider("k", "m", client=FakeGroqClient('{"confidence": 3}'))
    with pytest.raises(ValidationError):
        p.extract("t", None)


def test_groq_rate_limit_maps_to_quota_exhausted():
    resp = httpx.Response(429, request=httpx.Request("POST", "https://api.groq.com/x"))
    err = groq.RateLimitError("rate", response=resp, body=None)
    p = GroqProvider("k", "m", client=FakeGroqClient(error=err))
    with pytest.raises(QuotaExhausted):
        p.extract("t", None)


# ---- build_router -----------------------------------------------------------


def _settings(**kw) -> Settings:
    return Settings(_env_file=None, **kw)


def test_build_router_includes_only_configured_providers():
    r = build_router(_settings(gemini_api_key=SecretStr("g"), groq_api_key=SecretStr("q")))
    assert [p.name for p in r.providers] == ["gemini", "gemini-lite", "groq"]
    assert r.max_calls == 15
    r = build_router(_settings(groq_api_key=SecretStr("q")))
    assert [p.name for p in r.providers] == ["groq"]


def test_build_router_with_no_keys_fails_on_extract():
    r = build_router(_settings())
    assert r.providers == []
    with pytest.raises(AllProvidersFailed):
        r.extract("t", None)


def test_build_router_adds_gemini_lite_fallback():
    from pydantic import SecretStr

    from admission_bot.analyze.llm import build_router
    from admission_bot.config import Settings

    r = build_router(Settings(_env_file=None, gemini_api_key=SecretStr("k"), groq_api_key=SecretStr("g")))
    assert [p.name for p in r.providers] == ["gemini", "gemini-lite", "groq"]


# --- short rate limits (per minute) vs a spent daily quota ---------------------------------------


class Clock:
    def __init__(self):
        self.now, self.sleeps = 0.0, []

    def time(self):
        return self.now

    def sleep(self, s):
        self.sleeps.append(s)
        self.now += s


def limited_router(providers, max_calls=15):
    clock = Clock()
    return LLMRouter(providers, max_calls, clock=clock.time, sleep=clock.sleep), clock


def test_router_uses_next_provider_during_a_short_rate_limit_then_returns():
    a = FakeProvider([QuotaExhausted("429", retry_after=30), make_result()], name="a")
    b = FakeProvider([make_result()], name="b")
    router, clock = limited_router([a, b])
    router.extract("x", None)
    assert router.last_provider is b and clock.sleeps == []
    clock.now = 40
    router.extract("x", None)
    assert router.last_provider is a and router.exhausted_providers == frozenset()


def test_router_waits_out_a_short_rate_limit_when_nothing_else_can_answer():
    a = FakeProvider([QuotaExhausted("429", retry_after=30), make_result()], name="a")
    router, clock = limited_router([a])
    router.extract("x", None)
    assert 30 <= sum(clock.sleeps) <= 35 and router.calls_used == 1


def test_router_does_not_wait_for_a_daily_quota():
    a = FakeProvider([QuotaExhausted("429", retry_after=7200)], name="a")
    router, clock = limited_router([a])
    with pytest.raises(QuotaExhausted):
        router.extract("x", None)
    assert clock.sleeps == [] and router.exhausted_providers == {"a"}


def test_router_total_waiting_is_bounded():
    a = FakeProvider([QuotaExhausted("429", retry_after=50)] * 50, name="a")
    router, clock = limited_router([a])
    with pytest.raises(QuotaExhausted):
        router.extract("x", None)
    assert sum(clock.sleeps) <= 240 and router.exhausted_providers == {"a"}


def _gemini_429(quota_id):
    details = [
        {"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": [{"quotaId": quota_id}]},
        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "37.5s"},
    ]
    body = {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "q", "details": details}}
    return genai_errors.ClientError(429, body)


def test_gemini_retry_delay_only_for_per_minute_limits():
    from admission_bot.analyze.llm import gemini_retry_after

    assert gemini_retry_after(_gemini_429("GenerateRequestsPerMinutePerProjectPerModel-FreeTier")) == 37.5
    assert gemini_retry_after(_gemini_429("GenerateRequestsPerDayPerProjectPerModel-FreeTier")) is None
    plain = genai_errors.ClientError(429, {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED"}})
    assert gemini_retry_after(plain) is None


def test_groq_retry_after_header_and_too_large_input():
    import groq

    class Client:
        def __init__(self, exc):
            self.chat = self.completions = self
            self.exc = exc

        def create(self, **_):
            raise self.exc

    req = httpx.Request("POST", "https://api.groq.com/x")
    limited = groq.RateLimitError(
        "r", response=httpx.Response(429, headers={"retry-after": "12"}, request=req), body=None
    )
    with pytest.raises(QuotaExhausted) as ei:
        GroqProvider("k", "m", client=Client(limited)).extract("x", None)
    assert ei.value.retry_after == 12
    large = groq.APIStatusError("big", response=httpx.Response(413, request=req), body=None)
    with pytest.raises(UnsupportedInput):
        GroqProvider("k", "m", client=Client(large)).extract("x", None)


def test_input_too_large_was_a_real_call_and_counts():
    from admission_bot.analyze.llm import InputTooLarge

    router, _ = limited_router([FakeProvider([InputTooLarge("413")], name="groq")])
    with pytest.raises(AllProvidersFailed):
        router.extract("x", None)
    assert router.calls_used == 1


def test_provider_that_failed_on_this_input_is_not_called_again_after_a_wait():
    a = FakeProvider([QuotaExhausted("429", retry_after=30), make_result()], name="a")
    b = FakeProvider([ValueError("bad json"), make_result()], name="b")
    router, _ = limited_router([a, b])
    router.extract("x", None)
    assert router.last_provider is a and b.calls == 1


def test_transient_is_decided_by_error_type_not_message_text():
    a = FakeProvider([ValueError("fee 500 taka, timeout")], name="a")
    with pytest.raises(AllProvidersFailed) as ei:
        LLMRouter([a], 5).extract("x", None)
    assert ei.value.transient is False
    mixed = [FakeProvider([httpx.ReadTimeout("t")], name="a"), FakeProvider([ValueError("bad")], name="b")]
    with pytest.raises(AllProvidersFailed) as ei:
        LLMRouter(mixed, 5).extract("x", None)
    assert ei.value.transient is True  # the busy provider may still manage it next run


def test_failure_is_retryable_while_another_provider_was_only_rate_limited():
    for limit in (QuotaExhausted("429", retry_after=50), QuotaExhausted("daily")):
        a = FakeProvider([limit] * 20, name="a")
        b = FakeProvider([ValueError("bad json")], name="b")
        router, _ = limited_router([a, b])
        with pytest.raises(AllProvidersFailed) as ei:
            router.extract("x", None)
        assert ei.value.transient is True and "bad json" in str(ei.value)
        assert b.calls == 1


def test_one_bad_input_after_a_wait_does_not_look_like_all_quota_gone():
    a = FakeProvider([QuotaExhausted("429", retry_after=30), QuotaExhausted("daily")], name="a")
    b = FakeProvider([ValueError("bad"), make_result()], name="b")
    router, _ = limited_router([a, b])
    with pytest.raises(AllProvidersFailed):  # not QuotaExhausted, which would end the whole run
        router.extract("x", None)
    router.extract("y", None)
    assert router.last_provider is b


def test_groq_sdk_does_not_wait_on_its_own():
    assert GroqProvider("k", "m")._client.max_retries == 0
