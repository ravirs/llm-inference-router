"""The catalogue: models, prices, routing defaults and limits, read from one YAML file."""

from __future__ import annotations

import hashlib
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


class TaskRoute(Strict):
    """One row of the policy table: a model for each plan, and who steps in if it is down."""

    plans: dict[str, str]
    backup: str | None = None


class Plan(Strict):
    """What one user of this plan may spend in a day."""

    user_daily_budget_usd: float = Field(gt=0)
    on_budget: Literal["downgrade", "stop"] = "downgrade"


UNKNOWN_TASK = "unknown"


class Routing(Strict):
    default_policy: Literal["fixed", "learned"] = "fixed"
    shadow_policy: Literal["fixed", "learned"] | None = None
    fixed: dict[str, str]
    tasks: dict[str, TaskRoute] = {}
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
    version: str = Field(max_length=40)
    currency: Literal["USD"]
    baseline_model: str
    models: dict[str, Model] = Field(min_length=1)
    plans: dict[str, Plan] = {}
    default_plan: str | None = None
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
            *(m for route in self.routing.tasks.values() for m in route.plans.values()),
            *(route.backup for route in self.routing.tasks.values() if route.backup),
        }
        if unknown := used - set(self.models):
            raise ValueError(f"unknown models in the catalogue: {sorted(unknown)}")
        if missing := set(TASKS) - set(self.routing.fixed):
            raise ValueError(f"routing.fixed has no model for: {sorted(missing)}")
        if self.plans and self.default_plan not in self.plans:
            raise ValueError("default_plan must name one of the plans")
        if self.routing.tasks and not self.plans:
            raise ValueError("routing.tasks needs plans")
        if self.routing.tasks and UNKNOWN_TASK not in self.routing.tasks:
            raise ValueError(f"routing.tasks needs a row for {UNKNOWN_TASK!r}")
        for task, route in self.routing.tasks.items():
            if set(route.plans) != set(self.plans):
                raise ValueError(f"routing.tasks.{task} needs a model for each plan, and no others")
        needs_predictor = "learned" in (self.routing.default_policy, self.routing.shadow_policy)
        if needs_predictor and not self.routing.predictor:
            raise ValueError("the learned policy needs routing.predictor")
        return self


def load_catalog(path: str | Path | None = None) -> Catalog:
    return parse_catalog(catalog_path(path).read_text())


def catalog_path(path: str | Path | None = None) -> Path:
    return Path(path or os.environ.get("ROUTER_CATALOG", "config/catalog.yaml"))


def parse_catalog(text: str) -> Catalog:
    """Adds a fingerprint to the version, so every edit has its own even if nobody bumps it."""
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise ValueError(f"not valid YAML: {error}") from None
    if not isinstance(data, dict):
        raise ValueError("the catalogue is empty or not a mapping")
    fingerprint = hashlib.sha256(text.encode()).hexdigest()[:8]
    return Catalog.model_validate({**data, "version": f"{data.get('version')}+{fingerprint}"})
