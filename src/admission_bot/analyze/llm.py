"""LLM provider layer: Gemini (primary), Groq (fallback) and a router with a per-run call cap."""

import json
import logging
import time
from collections.abc import Callable
from typing import Any, Protocol

import httpx
from google.genai import errors as genai_errors
from google.genai import types

from admission_bot.analyze.prompts import EXTRACTION_PROMPT
from admission_bot.analyze.schema import ExtractionResult
from admission_bot.config import Settings

log = logging.getLogger(__name__)

GEMINI_TIMEOUT_MS = 60_000
MAX_COOLDOWN_S = 65.0  # a longer retry delay means a daily quota: give up on that provider for the run
MAX_TOTAL_WAIT_S = 240.0  # per run


class QuotaExhausted(Exception):
    """A provider's quota (HTTP 429) or the per-run call cap is used up.

    `retry_after` (seconds) is set when the provider said the limit is short, e.g. per minute."""

    def __init__(self, message: str = "", *, retry_after: float | None = None):
        super().__init__(message)
        self.retry_after = retry_after


class Deferred(QuotaExhausted):
    """Capable providers are exhausted for this input; other providers may still handle other docs."""


class UnsupportedInput(Exception):
    """The provider cannot handle this kind of input (e.g. PDF-only on a text model)."""


class InputTooLarge(UnsupportedInput):
    """The provider refused the input after a real request, so the call still counts."""


class AllProvidersFailed(Exception):
    """Every provider failed with a non-quota error; the message summarises each."""

    def __init__(self, message: str, *, transient: bool = False):
        super().__init__(message)
        self.transient = transient


def _is_transient_provider_error(exc: Exception) -> bool:
    if isinstance(
        exc,
        httpx.TimeoutException
        | httpx.NetworkError
        | httpx.RemoteProtocolError
        | TimeoutError
        | ConnectionError,
    ):
        return True
    if isinstance(exc, genai_errors.ServerError):
        return True
    if isinstance(exc, genai_errors.APIError) and (exc.code or 0) >= 500:
        return True
    try:
        import groq

        if isinstance(exc, groq.APIConnectionError | groq.APITimeoutError | groq.InternalServerError):
            return True
        if isinstance(exc, groq.APIStatusError) and exc.status_code >= 500:
            return True
    except ImportError:  # pragma: no cover
        pass
    return False


def gemini_retry_after(e: genai_errors.APIError) -> float | None:
    """Seconds to wait for a per-minute limit; None for a daily quota or when Google gives no delay."""
    body = e.details if isinstance(e.details, dict) else {}
    details = (body.get("error") or body).get("details") or []
    if "PerDay" in json.dumps(details):
        return None
    for d in details:
        delay = d.get("retryDelay") if isinstance(d, dict) else None
        if isinstance(delay, str) and delay.endswith("s"):
            try:
                return float(delay[:-1])
            except ValueError:
                return None
    return None


class LLMProvider(Protocol):
    name: str

    def extract(self, text: str | None, pdf: bytes | None) -> ExtractionResult: ...


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, model: str, client: Any = None, name: str | None = None):
        if name:
            self.name = name  # a second Gemini model gets its own quota/error bookkeeping
        if client is None:
            from google import genai

            client = genai.Client(
                api_key=api_key,
                # google-genai 3.x defaults to v1, where "-latest" aliases are not served
                http_options=types.HttpOptions(api_version="v1beta", timeout=GEMINI_TIMEOUT_MS),
            )
        self._client = client
        self._model = model
        self.model = model

    def extract(self, text: str | None, pdf: bytes | None) -> ExtractionResult:
        contents: list[Any] = []
        if pdf is not None:
            contents.append(types.Part.from_bytes(data=pdf, mime_type="application/pdf"))
        if text:
            contents.append(text)
        if not contents:
            raise UnsupportedInput("no text or pdf given")
        config = types.GenerateContentConfig(
            system_instruction=EXTRACTION_PROMPT,
            response_mime_type="application/json",
            response_schema=ExtractionResult,
            temperature=0,
        )
        try:
            response = self._client.models.generate_content(
                model=self._model, contents=contents, config=config
            )
        except genai_errors.APIError as e:
            if e.code == 429 or e.status == "RESOURCE_EXHAUSTED":
                raise QuotaExhausted(
                    f"gemini: {e.status or e.code}", retry_after=gemini_retry_after(e)
                ) from e
            raise
        parsed = getattr(response, "parsed", None)
        if isinstance(parsed, ExtractionResult):
            return parsed
        # The SDK leaves `parsed` empty when validation fails; try ourselves, else raise.
        return ExtractionResult.model_validate_json(response.text or "")


class GroqProvider:
    name = "groq"

    def __init__(self, api_key: str, model: str, client: Any = None):
        if client is None:
            import groq

            client = groq.Groq(api_key=api_key, max_retries=0)  # the router does the waiting
        self._client = client
        self._model = model
        self.model = model

    def extract(self, text: str | None, pdf: bytes | None) -> ExtractionResult:
        if not text:
            raise UnsupportedInput("groq handles text only")
        import groq

        schema = json.dumps(ExtractionResult.model_json_schema(), ensure_ascii=False)
        system = (
            f"{EXTRACTION_PROMPT}\nReply with one JSON object that validates against this JSON "
            f"Schema:\n{schema}"
        )
        try:
            completion = self._client.chat.completions.create(
                model=self._model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": text}],
                response_format={"type": "json_object"},
                temperature=0,
            )
        except groq.RateLimitError as e:
            try:
                retry_after = float(e.response.headers.get("retry-after", ""))
            except ValueError:
                retry_after = None
            raise QuotaExhausted("groq: rate limited", retry_after=retry_after) from e
        except groq.APIStatusError as e:
            if e.status_code == 413:  # over the free plan's tokens-per-minute size
                raise InputTooLarge("groq: input too large") from e
            raise
        return ExtractionResult.model_validate_json(completion.choices[0].message.content or "")


class FakeProvider:
    """Test double: each call pops the next item; an Exception item is raised."""

    def __init__(self, results: list[ExtractionResult | Exception], name: str = "fake"):
        self.name = name
        self._results = list(results)
        self.calls = 0

    def extract(self, text: str | None, pdf: bytes | None) -> ExtractionResult:
        self.calls += 1
        item = self._results.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class LLMRouter:
    def __init__(
        self,
        providers: list[LLMProvider],
        max_calls: int,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self._clock, self._sleep = clock, sleep
        self._cooling: dict[str, float] = {}  # provider name -> when its short rate limit ends
        self._waited = 0.0
        self.providers = providers
        self.max_calls = max_calls
        self.calls_used = 0
        self._exhausted: set[str] = set()
        self.last_provider: LLMProvider | None = None  # provider of the last successful call

    @property
    def exhausted_providers(self) -> frozenset[str]:
        return frozenset(self._exhausted)

    def extract(self, text: str | None, pdf: bytes | None) -> ExtractionResult:
        """Ask the providers. An answer with foreign letters inside Bangla words is written again by the
        next one; when none can (or the next one calls the notice irrelevant), the first such answer is
        returned and validation keeps it from being auto-posted."""
        mixed: list[tuple[LLMProvider, ExtractionResult]] = []
        try:
            result = self._extract_waiting(text, pdf, mixed)
            if not mixed or result.is_admission_notice:
                return result
        except (QuotaExhausted, AllProvidersFailed):
            if not mixed:
                raise
        self.last_provider, result = mixed[0]
        return result

    def _extract_waiting(
        self, text: str | None, pdf: bytes | None, mixed: list[tuple[LLMProvider, ExtractionResult]]
    ) -> ExtractionResult:
        """Try each provider; if only short rate limits stand in the way, wait them out and retry."""
        # Providers that already failed on this input: kept across waits, never tried twice.
        errors: dict[str, str] = {}
        hard_excs: list[Exception] = []  # failures other than UnsupportedInput
        waited = False
        while True:
            try:
                return self._extract_once(text, pdf, errors, hard_excs, mixed)
            except (QuotaExhausted, AllProvidersFailed):
                if not self._cooling or self.calls_used >= self.max_calls:
                    raise
                wait = max(min(self._cooling.values()) - self._clock(), 0) + 1
                if mixed and (waited or self._waited + wait > MAX_TOTAL_WAIT_S):
                    raise  # a rewrite is a bonus: one short wait, and later documents keep the provider
                if self._waited + wait > MAX_TOTAL_WAIT_S:
                    self._exhausted.update(self._cooling)
                    self._cooling.clear()
                    raise
                log.info("LLM rate limit: waiting %.0fs", wait)
                self._waited += wait
                waited = True
                self._sleep(wait)

    def _extract_once(
        self, text: str | None, pdf: bytes | None, errors: dict[str, str], hard_excs: list[Exception],
        mixed: list[tuple[LLMProvider, ExtractionResult]],
    ) -> ExtractionResult:  # fmt: skip
        if not self.providers:
            raise AllProvidersFailed("no LLM providers configured")
        capped = False
        for provider in self.providers:
            if provider.name in self._exhausted or provider.name in errors:
                continue
            if self._cooling.get(provider.name, 0) > self._clock():
                continue
            self._cooling.pop(provider.name, None)
            if self.calls_used >= self.max_calls:
                capped = True
                break
            self.calls_used += 1
            try:
                result = provider.extract(text, pdf)
                if result.is_admission_notice and result.has_mixed_letters():
                    mixed.append((provider, result))
                    errors[provider.name] = "mixed letters in the text"
                    log.warning("LLM provider %s mixed foreign letters into Bangla words", provider.name)
                    continue
                self.last_provider = provider
                return result
            except QuotaExhausted as e:
                if e.retry_after is not None and e.retry_after <= MAX_COOLDOWN_S:
                    self.calls_used -= 1  # turned away, nothing was spent
                    self._cooling[provider.name] = self._clock() + e.retry_after
                    continue
                self._exhausted.add(provider.name)
                log.warning("LLM provider %s quota exhausted for this run", provider.name)
            except UnsupportedInput as e:
                if not isinstance(e, InputTooLarge):
                    self.calls_used -= 1  # rejected locally, no real call was made
                errors[provider.name] = f"UnsupportedInput: {e}"
            except Exception as e:  # noqa: BLE001 - any provider failure falls through
                hard_excs.append(e)
                errors[provider.name] = f"{type(e).__name__}: {str(e)[:150]}"
                log.warning("LLM provider %s failed: %s", provider.name, type(e).__name__)
        # Quota somewhere and the rest merely cannot take this input: defer this doc for the next run.
        if capped or not errors:
            raise QuotaExhausted("LLM call cap reached" if capped else "all LLM providers exhausted")
        limited = bool(self._exhausted or self._cooling)
        if limited and not hard_excs:
            raise Deferred("all capable LLM providers exhausted")
        # A rate-limited provider never saw this input, so it deserves another run.
        transient = limited or any(_is_transient_provider_error(e) for e in hard_excs)
        raise AllProvidersFailed("; ".join(f"{n}: {m}" for n, m in errors.items()), transient=transient)


def build_router(settings: Settings) -> LLMRouter:
    providers: list[LLMProvider] = []
    if settings.gemini_api_key:
        key = settings.gemini_api_key.get_secret_value()
        providers.append(GeminiProvider(key, settings.gemini_model))
        if settings.gemini_fallback_model and settings.gemini_fallback_model != settings.gemini_model:
            # The main model is often overloaded (503); the lighter one still reads scanned PDFs.
            providers.append(GeminiProvider(key, settings.gemini_fallback_model, name="gemini-lite"))
    if settings.groq_api_key:
        providers.append(GroqProvider(settings.groq_api_key.get_secret_value(), settings.groq_model))
    return LLMRouter(providers, settings.llm_max_calls_per_run)
