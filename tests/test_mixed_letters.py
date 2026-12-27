"""AI answers with foreign letters inside Bangla words (seen live from gemini-lite) are never auto-posted."""

import pytest

from admission_bot.analyze.llm import FakeProvider, LLMRouter, QuotaExhausted, UnsupportedInput
from admission_bot.text import has_mixed_letters
from tests.test_llm import make_result

BAD = "১ম বর্ষ স্নাতক (সম্মান) শ্রেণifying ছাত্র-ছাত্রী ভর্তি"


@pytest.mark.parametrize(
    "text",
    [
        BAD,
        "স্নাতক (সম্মান) শ্রেণಿಯಲ್ಲಿ বিভিন্ন অনুষদ",  # Kannada
        "রাজশাহী বিশ্ববিদ্যালяয়ের ভর্তি",  # Cyrillic
        "ভর্তি प्रवेश বিজ্ঞপ্তি",  # a whole Hindi word
        "ভর্তি পরীক্ষ\ufffd",
    ],
)
def test_mixed_letters_found(text):
    assert has_mixed_letters(text)


@pytest.mark.parametrize(
    "text",
    [
        None,
        "",
        "A-ইউনিটের MCQ পরীক্ষা, GPA-তে ৮.০০ লাগবে।",
        "PDFটি দেখুন, SMSএর মাধ্যমে, GSTভুক্ত বিশ্ববিদ্যালয়",
        "ক-unit (বিজ্ঞান), ১০am থেকে ১২pm",
        "আবেদন চলছে॥ ফি ৳১,০০০ – ১.২৫× সময়",
        "Admission notice 2026-27",
    ],
)
def test_normal_bangla_with_english_is_fine(text):
    assert not has_mixed_letters(text)


def test_router_asks_the_next_model_to_write_it_again():
    a = FakeProvider([make_result(summary_bn=BAD)], name="a")
    b = FakeProvider([make_result()], name="b")
    router = LLMRouter([a, b], max_calls=10)
    assert router.extract("text", None).summary_bn == "সারসংক্ষেপ"
    assert router.last_provider is b and router.calls_used == 2


def test_router_checks_fact_labels_too():
    fact = {"event_type": "exam", "evidence": "x", "display_bn": "ভর্তি পরীкষা"}
    a = FakeProvider([make_result(facts=[fact])], name="a")
    b = FakeProvider([make_result()], name="b")
    assert LLMRouter([a, b], max_calls=10).extract("text", None).facts == []


@pytest.mark.parametrize("second", [QuotaExhausted("429"), UnsupportedInput("text only"), RuntimeError("x")])
def test_router_keeps_the_mixed_answer_when_no_other_model_can_help(second):
    a = FakeProvider([make_result(summary_bn=BAD)], name="a")
    b = FakeProvider([second], name="b")
    router = LLMRouter([a, b], max_calls=10)
    assert router.extract("text", None).summary_bn == BAD
    assert router.last_provider is a


def test_router_keeps_the_mixed_answer_at_the_call_cap():
    a = FakeProvider([make_result(summary_bn=BAD)], name="a")
    b = FakeProvider([make_result()], name="b")
    router = LLMRouter([a, b], max_calls=1)
    assert router.extract("text", None).summary_bn == BAD
    assert b.calls == 0


def test_router_waits_out_a_short_limit_to_get_it_rewritten():
    now = [0.0]
    a = FakeProvider([make_result(summary_bn=BAD)], name="a")
    b = FakeProvider([QuotaExhausted("rate", retry_after=5), make_result()], name="b")
    router = LLMRouter([a, b], 10, clock=lambda: now[0], sleep=lambda s: now.__setitem__(0, now[0] + s))
    assert router.extract("text", None).summary_bn == "সারসংক্ষেপ"
    assert a.calls == 1


def test_not_an_admission_notice_costs_no_second_call():
    a = FakeProvider([make_result(is_admission_notice=False, summary_bn=BAD)], name="a")
    b = FakeProvider([], name="b")
    LLMRouter([a, b], max_calls=10).extract("text", None)
    assert b.calls == 0


def test_accented_latin_is_caught_but_math_signs_are_not():
    assert has_mixed_letters("ভর্তিé চলছে")
    assert not has_mixed_letters("গুণ×ভাগ÷")


def test_mixed_notice_is_kept_when_the_next_model_calls_it_irrelevant():
    a = FakeProvider([make_result(summary_bn=BAD)], name="a")
    b = FakeProvider([make_result(is_admission_notice=False)], name="b")
    router = LLMRouter([a, b], max_calls=10)
    assert router.extract("text", None).summary_bn == BAD  # goes to review instead of being dropped
    assert router.last_provider is a


def test_a_rewrite_waits_only_once_and_does_not_block_later_documents():
    now = [0.0]
    a = FakeProvider([make_result(summary_bn=BAD)], name="a")
    b = FakeProvider([QuotaExhausted("rate", retry_after=50) for _ in range(9)], name="b")
    router = LLMRouter([a, b], 10, clock=lambda: now[0], sleep=lambda s: now.__setitem__(0, now[0] + s))
    assert router.extract("text", None).summary_bn == BAD
    assert b.calls == 2 and now[0] < 60
    assert "b" not in router.exhausted_providers
