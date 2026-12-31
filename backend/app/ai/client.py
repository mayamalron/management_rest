"""The AI behind an interface, so tests use a fake one. Only this module knows Anthropic."""

import base64
import logging
from dataclasses import dataclass
from typing import Any, Protocol, TypeVar

import anthropic
from pydantic import BaseModel, ValidationError

from app.ai import errors, prompts
from app.ai.errors import AIError
from app.ai.schemas import ExtractedInvoice, MatchResult, PriceAdvice
from app.core.config import get_settings

log = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

MAX_TOKENS = 32_000
TIMEOUT_SECONDS = 240


@dataclass(frozen=True)
class AIReply[T]:
    output: T
    raw: dict[str, Any]  # kept with the invoice for auditing


class InvoiceAI(Protocol):
    """Both methods raise AIError."""

    def read_invoice(self, data: bytes, media_type: str) -> AIReply[ExtractedInvoice]: ...

    def match_wines(self, lines: dict[int, str], wines: dict[int, str]) -> AIReply[MatchResult]:
        """Find each numbered invoice line in the restaurant's numbered wines."""
        ...


class PricingAI(Protocol):
    def advise_price(self, facts: str) -> AIReply[PriceAdvice]:
        """Choose one of the computed prices and explain why. Raises AIError."""
        ...


class ClaudeAI:
    def __init__(self, api_key: str, model: str) -> None:
        self.model = model
        self.client = anthropic.Anthropic(api_key=api_key, timeout=TIMEOUT_SECONDS, max_retries=1)

    def read_invoice(self, data: bytes, media_type: str) -> AIReply[ExtractedInvoice]:
        source = {
            "type": "base64",
            "media_type": media_type,
            "data": base64.standard_b64encode(data).decode(),
        }
        kind = "document" if media_type == "application/pdf" else "image"
        content = [
            {"type": kind, "source": source},
            {"type": "text", "text": "Read this document."},
        ]
        return self._ask(prompts.READ_INVOICE, content, ExtractedInvoice, effort="high")

    def match_wines(self, lines: dict[int, str], wines: dict[int, str]) -> AIReply[MatchResult]:
        def numbered(items: dict[int, str]) -> str:
            return "\n".join(f"{i}. {text}" for i, text in items.items())

        text = f"<wines>\n{numbered(wines)}\n</wines>\n<lines>\n{numbered(lines)}\n</lines>"
        content = [{"type": "text", "text": text}]
        return self._ask(prompts.MATCH_WINES, content, MatchResult, effort="medium")

    def advise_price(self, facts: str) -> AIReply[PriceAdvice]:
        content = [{"type": "text", "text": facts}]
        return self._ask(prompts.ADVISE_PRICE, content, PriceAdvice, effort="medium")

    def _ask(self, system: str, content: list, output: type[T], *, effort: str) -> AIReply[T]:
        try:
            with self.client.messages.stream(
                model=self.model,
                max_tokens=MAX_TOKENS,
                system=system,
                messages=[{"role": "user", "content": content}],
                output_config={"effort": effort},
                output_format=output,
            ) as stream:
                message = stream.get_final_message()
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as e:
            log.error("Anthropic rejected the API key: %s", e)
            raise AIError(errors.AUTH_FAILED) from e
        except (anthropic.APIConnectionError, anthropic.APIStatusError) as e:
            log.exception("Anthropic request failed")
            raise AIError(errors.UNAVAILABLE) from e
        except (ValidationError, ValueError) as e:  # cut-off or invalid JSON
            log.warning("AI output could not be parsed (%s)", type(e).__name__)
            raise AIError(errors.BAD_OUTPUT) from e
        if message.stop_reason != "end_turn" or message.parsed_output is None:
            log.warning("AI gave no usable output: %s", message.stop_reason)
            raise AIError(errors.BAD_OUTPUT)
        result = message.parsed_output
        raw = {
            "model": message.model,
            "request_id": message._request_id,
            "usage": {
                "input_tokens": message.usage.input_tokens,
                "output_tokens": message.usage.output_tokens,
            },
            "output": result.model_dump(mode="json"),
        }
        return AIReply(result, raw)


def _claude() -> ClaudeAI | None:
    s = get_settings()
    return ClaudeAI(s.anthropic_api_key, s.anthropic_model) if s.anthropic_api_key else None


def get_invoice_ai() -> InvoiceAI | None:
    """FastAPI dependency. None when no API key is set."""
    return _claude()


def get_pricing_ai() -> PricingAI | None:
    """FastAPI dependency. None when no API key is set."""
    return _claude()
