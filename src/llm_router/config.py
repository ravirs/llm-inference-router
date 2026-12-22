"""The catalogue: models, prices, routing defaults and limits, read from one YAML file."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from llm_router.features import TASKS

PolicyName = Literal["fixed", "learned", "cascade"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Price(Strict):
    """US dollars per million tokens."""

    input: float = Field(ge=0)
    output: float = Field(ge=0)
    cache_read: float = Field(ge=0)
    cache_write: float = Field(ge=0)


class LongPrompt(Strict):
    above_tokens: int = Field(gt=0)
    price: Price


class Model(Strict):
    provider: str
    api_model: str
    tier: int = Field(ge=1)
    context_tokens: int = Field(gt=0)
    price: Price
    long_prompt: LongPrompt | None = None
    tools: bool = True
    json_schema: bool = True
    forced_tool_choice: bool = True
    drop_params: tuple[str, ...] = ()

    def price_for(self, prompt_tokens: int) -> Price:
        if self.long_prompt and prompt_tokens > self.long_prompt.above_tokens:
            return self.long_prompt.price
        return self.price

    def cost(
        self, prompt_tokens: int, output_tokens: int, cache_read: int = 0, cache_write: int = 0
    ) -> float:
        """Dollars. `prompt_tokens` includes the cached tokens, as both providers report it."""
        price = self.price_for(prompt_tokens)
        fresh = max(prompt_tokens - cache_read - cache_write, 0)
        return (
            fresh * price.input
            + cache_read * price.cache_read
            + cache_write * price.cache_write
            + output_tokens * price.output
        ) / 1_000_000


class Cascade(Strict):
    ladder: tuple[str, ...] = Field(min_length=2)
    verifier: str


class Routing(Strict):
    default_policy: Literal["fixed", "learned"] = "fixed"
    shadow_policy: Literal["fixed", "learned"] | None = None
    fixed: dict[str, str]
    cascade: Cascade
    predictor: str | None = None


class Limits(Strict):
    default_max_output_tokens: int = Field(gt=0)
    expected_output_tokens: int = Field(gt=0)
    timeout_seconds: float = Field(gt=0)
    retries: int = Field(ge=0, le=5)
    daily_budget_usd: float = Field(gt=0)
    on_budget: Literal["downgrade", "stop"]
    hard_stop_multiple: float = Field(ge=1)
    conversation_ttl_hours: float = Field(gt=0)


class Logging(Strict):
    store_prompts: bool = False


class Catalog(Strict):
    version: str
    currency: Literal["USD"]
    baseline_model: str
    models: dict[str, Model] = Field(min_length=1)
    routing: Routing
    limits: Limits
    logging: Logging = Logging()

    @model_validator(mode="after")
    def names_exist(self) -> Catalog:
        used = {
            self.baseline_model,
            *self.routing.fixed.values(),
            *self.routing.cascade.ladder,
            self.routing.cascade.verifier,
        }
        if unknown := used - set(self.models):
            raise ValueError(f"unknown models in the catalogue: {sorted(unknown)}")
        if missing := set(TASKS) - set(self.routing.fixed):
            raise ValueError(f"routing.fixed has no model for: {sorted(missing)}")
        needs_predictor = "learned" in (self.routing.default_policy, self.routing.shadow_policy)
        if needs_predictor and not self.routing.predictor:
            raise ValueError("the learned policy needs routing.predictor")
        return self


def load_catalog(path: str | Path | None = None) -> Catalog:
    path = Path(path or os.environ.get("ROUTER_CATALOG", "config/catalog.yaml"))
    return Catalog.model_validate(yaml.safe_load(path.read_text()))
