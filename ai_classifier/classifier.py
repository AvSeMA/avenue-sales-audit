from __future__ import annotations

import json
import random
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

from .config import Config
from .schemas import CLASSIFICATION_SCHEMA


@dataclass(frozen=True)
class ProviderResponse:
    result: dict[str, Any]
    input_tokens: int
    output_tokens: int
    request_id: str | None
    latency_ms: int
    attempts: int


class ProviderError(RuntimeError):
    def __init__(self, message: str, *, retryable: bool = False, status: int | None = None):
        super().__init__(message)
        self.retryable = retryable
        self.status = status


def estimate_tokens(text: str) -> int:
    # Conservative local guard only; provider usage is authoritative after the call.
    return max(1, len(text.encode("utf-8")))


def estimated_cost_rub(input_tokens: int, output_tokens: int, cfg: Config) -> float:
    return (input_tokens * cfg.input_price_rub_per_million + output_tokens * cfg.output_price_rub_per_million) / 1_000_000


class ProxyClassifier:
    def __init__(self, config: Config):
        self.config = config

    def complete(self, system_prompt: str, payload: dict[str, Any], *, correction: str | None = None, previous_result: dict[str, Any] | None = None, attempt_limit: int | None = None) -> ProviderResponse:
        cfg = self.config
        messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
        if correction:
            messages.extend([
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
                {"role": "assistant", "content": json.dumps(previous_result or {}, ensure_ascii=False)},
                {"role": "user", "content": f"Исправь только формат/контракт предыдущего ответа. Ошибки: {correction}. Верни тот же JSON по схеме."},
            ])
        else:
            messages.append({"role": "user", "content": json.dumps(payload, ensure_ascii=False)})
        request_data = json.dumps({
            "model": cfg.model,
            "messages": messages,
            "reasoning_effort": "low",
            "max_completion_tokens": cfg.max_output_tokens,
            "response_format": {"type": "json_schema", "json_schema": CLASSIFICATION_SCHEMA},
        }, ensure_ascii=False).encode("utf-8")
        estimated_input = estimate_tokens(request_data.decode("utf-8"))
        if estimated_input > cfg.max_input_tokens:
            raise ProviderError("input exceeds configured token ceiling; transcript was not truncated")
        headers = {"Authorization": f"Bearer {cfg.api_key}", "Content-Type": "application/json"}
        request = urllib.request.Request(f"{cfg.base_url}/chat/completions", data=request_data, headers=headers, method="POST")
        started = time.monotonic()
        max_attempts = min(cfg.max_attempts, attempt_limit or cfg.max_attempts)
        for attempt in range(1, max_attempts + 1):
            try:
                with urllib.request.urlopen(request, timeout=cfg.timeout_sec) as response:
                    body = json.loads(response.read().decode("utf-8"))
                    latency = int((time.monotonic() - started) * 1000)
                    choice = body["choices"][0]["message"]["content"]
                    if isinstance(choice, list):
                        choice = "".join(part.get("text", "") for part in choice if isinstance(part, dict))
                    result = json.loads(choice)
                    usage = body.get("usage", {})
                    return ProviderResponse(
                        result=result,
                        input_tokens=int(usage.get("prompt_tokens", usage.get("input_tokens", 0))),
                        output_tokens=int(usage.get("completion_tokens", usage.get("output_tokens", 0))),
                        request_id=body.get("id") or response.headers.get("x-request-id"),
                        latency_ms=latency,
                        attempts=attempt,
                    )
            except urllib.error.HTTPError as error:
                if error.code in (401, 403, 400):
                    raise ProviderError(f"provider rejected request (HTTP {error.code}); paid run must stop", status=error.code) from None
                if error.code not in (429, 500, 502, 503, 504) or attempt == max_attempts:
                    raise ProviderError(f"provider request failed (HTTP {error.code})", status=error.code) from None
                retry_after = error.headers.get("Retry-After")
                delay = min(60.0, float(retry_after)) if retry_after and retry_after.isdigit() else min(30.0, 2 ** (attempt - 1) + random.random())
                time.sleep(delay)
            except (TimeoutError, urllib.error.URLError) as error:
                if attempt == max_attempts:
                    raise ProviderError(f"provider transport failed: {type(error).__name__}", retryable=True) from None
                time.sleep(min(30.0, 2 ** (attempt - 1) + random.random()))
            except (KeyError, IndexError, TypeError, json.JSONDecodeError):
                raise ProviderError("provider response did not match expected JSON envelope") from None
        raise ProviderError("provider retry limit reached")
