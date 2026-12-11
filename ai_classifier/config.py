from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    enabled: bool = False
    api_key: str | None = None
    base_url: str = "https://api.proxyapi.ru/v1"
    model: str = "openai/gpt-6.1-terra"
    timeout_sec: int = 90
    max_input_tokens: int = 32_000
    max_output_tokens: int = 2_048
    max_attempts: int = 3
    concurrency: int = 2
    input_price_rub_per_million: float = 260.0
    output_price_rub_per_million: float = 1_300.0
    tariffs_explicit: bool = False
    prompt_version: str = "classification_v1_1"
    rules_version: str = "rules_v1_1"

    @classmethod
    def from_env(cls) -> "Config":
        return cls(
            enabled=os.getenv("AI_CLASSIFIER_ENABLED", "false").strip().lower() == "true",
            api_key=os.getenv("PROXY_API_KEY"),
            base_url=os.getenv("AI_CLASSIFIER_BASE_URL", "https://api.proxyapi.ru/v1").rstrip("/"),
            model=os.getenv("AI_CLASSIFIER_MODEL", "openai/gpt-6.1-terra"),
            timeout_sec=int(os.getenv("AI_CLASSIFIER_TIMEOUT_SEC", "90")),
            max_input_tokens=int(os.getenv("AI_CLASSIFIER_MAX_INPUT_TOKENS", "32000")),
            max_output_tokens=int(os.getenv("AI_CLASSIFIER_MAX_OUTPUT_TOKENS", "2048")),
            max_attempts=int(os.getenv("AI_CLASSIFIER_MAX_ATTEMPTS", "3")),
            concurrency=int(os.getenv("AI_CLASSIFIER_CONCURRENCY", "2")),
            input_price_rub_per_million=float(os.getenv("AI_CLASSIFIER_INPUT_RUB_PER_M", "260")),
            output_price_rub_per_million=float(os.getenv("AI_CLASSIFIER_OUTPUT_RUB_PER_M", "1300")),
            tariffs_explicit=bool(os.getenv("AI_CLASSIFIER_INPUT_RUB_PER_M")) and bool(os.getenv("AI_CLASSIFIER_OUTPUT_RUB_PER_M")),
        )

    def validate_paid_run(self, budget_rub: float | None) -> None:
        if not self.enabled:
            raise RuntimeError("Paid classification is disabled; set AI_CLASSIFIER_ENABLED=true after acceptance")
        if not self.api_key:
            raise RuntimeError("PROXY_API_KEY is not configured")
        if budget_rub is None or budget_rub <= 0:
            raise RuntimeError("An explicit positive --budget-rub is required for every paid run")
        if self.model != "openai/gpt-6.1-terra":
            raise RuntimeError("The configured model differs from the approved model; stop for review")
        if self.max_attempts != 3:
            raise RuntimeError("AI_CLASSIFIER_MAX_ATTEMPTS must be 3 per level")
        if not self.tariffs_explicit:
            raise RuntimeError("Verified account tariffs must be explicitly configured before a paid run")
