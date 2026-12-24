"""LLM provider layer: Gemini (primary), Groq (fallback) and a router with a per-run call cap."""

import json
import logging
from typing import Any, Protocol

import httpx
from google.genai import errors as genai_errors
from google.genai import types

from admission_bot.analyze.prompts import EXTRACTION_PROMPT
from admission_bot.analyze.schema import ExtractionResult
from admission_bot.config import Settings

log = logging.getLogger(__name__)

GEMINI_TIMEOUT_MS = 60_000


class QuotaExhausted(Exception):
    """A provider's quota (HTTP 429) or the per-run call cap is used up."""


class Deferred(QuotaExhausted):
    """Capable providers are exhausted for this input; other providers may still handle other docs."""


class UnsupportedInput(Exception):
    """The provider cannot handle this kind of input (e.g. PDF-only on a text model)."""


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
                raise QuotaExhausted(f"gemini: {e.status or e.code}") from e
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

            client = groq.Groq(api_key=api_key)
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
            raise QuotaExhausted("groq: rate limited") from e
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
    def __init__(self, providers: list[LLMProvider], max_calls: int):
        self.providers = providers
        self.max_calls = max_calls
        self.calls_used = 0
        self._exhausted: set[str] = set()
        self.last_provider: LLMProvider | None = None  # provider of the last successful call

    @property
    def exhausted_providers(self) -> frozenset[str]:
        return frozenset(self._exhausted)

    def extract(self, text: str | None, pdf: bytes | None) -> ExtractionResult:
        if not self.providers:
            raise AllProvidersFailed("no LLM providers configured")
        errors: list[str] = []
        hard_excs: list[Exception] = []  # failures other than UnsupportedInput
        capped = False
        for provider in self.providers:
            if provider.name in self._exhausted:
                continue
            if self.calls_used >= self.max_calls:
                capped = True
                break
            self.calls_used += 1
            try:
                result = provider.extract(text, pdf)
                self.last_provider = provider
                return result
            except QuotaExhausted:
                self._exhausted.add(provider.name)
                log.warning("LLM provider %s quota exhausted for this run", provider.name)
            except UnsupportedInput as e:
                self.calls_used -= 1  # rejected locally, no real call was made
                errors.append(f"{provider.name}: UnsupportedInput: {e}")
            except Exception as e:  # noqa: BLE001 - any provider failure falls through
                hard_excs.append(e)
                errors.append(f"{provider.name}: {type(e).__name__}: {str(e)[:150]}")
                log.warning("LLM provider %s failed: %s", provider.name, type(e).__name__)
        # Quota somewhere and the rest merely cannot take this input: defer this doc for the next run.
        if capped or not errors:
            raise QuotaExhausted("LLM call cap reached" if capped else "all LLM providers exhausted")
        if self._exhausted and not hard_excs:
            raise Deferred("all capable LLM providers exhausted")
        all_transient = bool(hard_excs) and all(_is_transient_provider_error(e) for e in hard_excs)
        raise AllProvidersFailed("; ".join(errors), transient=all_transient)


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
