"""Chooses a model for each request, calls it, and recovers when a call fails."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import aclosing
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from llm_router import checks
from llm_router.config import UNKNOWN_TASK, Catalog, Model
from llm_router.features import classify_task
from llm_router.policies.predictor import CorrectnessPredictor, cheapest_above_bar
from llm_router.providers import Provider, ProviderError
from llm_router.schemas import ChatRequest, RequestError, message_text
from llm_router.store import Store, today

log = logging.getLogger("llm_router")

BREAKER_FAILURES = 3
BREAKER_SECONDS = 30


@dataclass
class Trace:
    """Everything recorded about one request."""

    request: ChatRequest
    task: str
    prompt_tokens: int
    policy_version: str = ""
    id: str = field(default_factory=lambda: f"req_{uuid.uuid4().hex}")
    started: float = field(default_factory=time.perf_counter)
    policy: str = "fixed"
    reason: str = ""
    planned: str | None = None
    model: str | None = None
    status: str = "failed"
    attempts: list[dict[str, Any]] = field(default_factory=list)
    cost: float = 0.0
    baseline_cost: float = 0.0
    used_prompt_tokens: int = 0
    used_output_tokens: int = 0
    check_passed: bool | None = None
    router_ms: float = 0.0
    shadow_model: str | None = None
    plan: str | None = None
    user_key: str | None = None

    def summary(self) -> dict[str, Any]:
        return {
            "request_id": self.id,
            "policy": self.policy,
            "task": self.task,
            "plan": self.plan,
            "policy_version": self.policy_version,
            "model": self.model,
            "reason": self.reason,
            "cost_usd": round(self.cost, 8),
            "check_passed": self.check_passed,
            "attempts": self.attempts,
        }


class Breaker:
    """Moves a provider to the back of the queue for a while after repeated failures."""

    def __init__(self) -> None:
        self._failures: dict[str, int] = {}
        self._until: dict[str, float] = {}

    def is_open(self, provider: str) -> bool:
        return self._until.get(provider, 0) > time.monotonic()

    def succeeded(self, provider: str) -> None:
        self._failures.pop(provider, None)
        self._until.pop(provider, None)

    def failed(self, provider: str) -> None:
        self._failures[provider] = self._failures.get(provider, 0) + 1
        if self._failures[provider] >= BREAKER_FAILURES:
            self._until[provider] = time.monotonic() + BREAKER_SECONDS


@dataclass
class Account:
    """One daily allowance: everyone's together, or one user's."""

    spent: float
    reserved: float = 0.0


@dataclass(frozen=True)
class Hold:
    """An amount set aside for a running request."""

    amount: float
    user_key: str | None = None


class Budget:
    """Daily spend plus the estimated cost of requests still running.

    Reservations live in this process, so run one worker per budget.
    """

    def __init__(self, store: Store) -> None:
        self._store = store
        self._day = ""
        self._accounts: dict[str | None, Account] = {}  # None is everyone's.
        self._lock = asyncio.Lock()

    @property
    def total(self) -> Account:
        return self._accounts[None]

    async def _account(self, user_key: str | None) -> Account:
        if user_key not in self._accounts:
            spent = await asyncio.to_thread(self._store.spent, self._day, user_key)
            self._accounts[user_key] = Account(spent)
        return self._accounts[user_key]

    async def reserve(
        self,
        catalog: Catalog,
        amount: float,
        cheapest: float,
        user_key: str | None = None,
        plan: str | None = None,
    ) -> tuple[Hold, str | None]:
        """Hold `amount`, or `cheapest` once a budget is used up.

        Returns the hold and, if the request must use the cheapest model, whose budget ran out.
        """
        async with self._lock:
            if self._day != today():
                # Requests that straddle midnight keep their reservations.
                running = {k: a.reserved for k, a in self._accounts.items() if a.reserved}
                self._accounts, self._day = {}, today()
                for key, reserved in running.items():
                    (await self._account(key)).reserved = reserved
            limits = catalog.limits
            checks: list[tuple[str, str | None, float, str]] = [
                ("the daily budget", None, limits.daily_budget_usd, limits.on_budget),
            ]
            if user_key and plan:
                p = catalog.plans[plan]
                name = "this user's daily budget"
                checks.append((name, user_key, p.user_daily_budget_usd, p.on_budget))
            over = None
            for name, key, limit, on_budget in checks:
                account = await self._account(key)
                used = account.spent + account.reserved
                if used + amount <= limit:
                    continue
                if on_budget == "stop" or used + cheapest > limit * limits.hard_stop_multiple:
                    raise RequestError(429, "budget_exceeded", f"{name} is used up")
                over = over or name
            hold = Hold(cheapest if over else amount, user_key)
            for key in {None, user_key}:
                (await self._account(key)).reserved += hold.amount
            return hold, over

    def settle(self, hold: Hold, actual: float) -> None:
        for key in {None, hold.user_key}:
            account = self._accounts.get(key)
            if account is None:
                continue  # A new day began, and this account starts it from the log.
            account.reserved = max(account.reserved - hold.amount, 0.0)
            account.spent += actual


class Engine:
    def __init__(
        self,
        catalog: Catalog,
        provider: Provider,
        store: Store,
        available_providers: set[str] | None = None,
        predictor: CorrectnessPredictor | None = None,
        previous: Engine | None = None,
    ) -> None:
        """`previous` is the engine this one replaces: spend and provider health carry over."""
        self.catalog, self.provider, self.store = catalog, provider, store
        self.models = {
            name: m
            for name, m in catalog.models.items()
            if available_providers is None or m.provider in available_providers
        }
        if not self.models:
            raise ValueError("no provider has an API key, so no model can be used")
        if predictor is None and catalog.routing.predictor:
            predictor = CorrectnessPredictor.load(Path(catalog.routing.predictor))
        self.predictor = predictor
        self.breaker: Breaker = previous.breaker if previous else Breaker()
        self.budget: Budget = previous.budget if previous else Budget(store)

    # Choosing a model

    def output_limit(self, request: ChatRequest) -> int:
        return request.output_limit or self.catalog.limits.default_max_output_tokens

    def estimate(self, model: Model, request: ChatRequest, prompt_tokens: int) -> float:
        expected = min(self.output_limit(request), self.catalog.limits.expected_output_tokens)
        return model.cost(prompt_tokens, expected)

    def eligible(self, request: ChatRequest, prompt_tokens: int) -> dict[str, Model]:
        """Models that can serve this request, with the reasons for the rest if none can."""
        rejected: dict[str, str] = {}
        allowed: dict[str, Model] = {}
        for name, m in self.models.items():
            if request.router.models and name not in request.router.models:
                rejected[name] = "not in the allowed list"
            elif prompt_tokens + self.output_limit(request) > m.context_tokens:
                rejected[name] = "context too small"
            elif request.tools and not m.tools:
                rejected[name] = "no tool support"
            elif request.forced_tool and not m.forced_tool_choice:
                rejected[name] = "cannot be forced to use a tool"
            elif request.wants_json_schema and not m.json_schema:
                rejected[name] = "no JSON schema support"
            elif not self._affordable(request, m, prompt_tokens, request.router.max_cost_usd):
                rejected[name] = "over the cost limit"
            else:
                allowed[name] = m
        if not allowed:
            detail = "; ".join(f"{n}: {r}" for n, r in rejected.items())
            raise RequestError(400, "no_eligible_model", f"no model can serve this ({detail})")
        return allowed

    def _affordable(
        self, request: ChatRequest, model: Model, prompt_tokens: int, budget: float | None
    ) -> int:
        """Output tokens the cost cap allows, or 0 when that is too few to be useful."""
        limit = self.output_limit(request)
        if budget is None:
            return limit
        left = budget - model.cost(prompt_tokens, 0)
        price = model.price_for(prompt_tokens).output / 1_000_000
        tokens = min(limit, math.floor(left / price)) if left > 0 and price else 0
        useful = min(limit, self.catalog.limits.expected_output_tokens)
        return tokens if tokens >= useful else 0

    def pick(
        self,
        policy: str,
        request: ChatRequest,
        task: str,
        prompt_tokens: int,
        models: dict[str, Model],
    ) -> tuple[str, str]:
        """Return the chosen model and a one-line reason."""
        if policy == "table":
            return self._from_table(request, models)
        cost = {n: self.estimate(m, request, prompt_tokens) for n, m in models.items()}
        if policy == "learned":
            if self.predictor is None:
                raise RequestError(400, "no_predictor", "the learned policy has not been trained")
            chance = {
                n: p
                for n, p in self.predictor.predict(request.last_user_text()).items()
                if n in models
            }
            if chance:
                bar = request.router.quality_bar or self.predictor.quality_bar
                name = cheapest_above_bar(chance, cost, bar)
                verb = "cheapest above" if chance[name] >= bar else "likeliest, none reached"
                return name, f"{verb} the {bar:.2f} bar with a {chance[name]:.2f} chance"
            task_note = "no trained model is eligible; "
        else:
            task_note = ""
        if task not in self.catalog.routing.fixed:  # The caller's own tag, meant for the table.
            task = classify_task(request.last_user_text())
        wanted = self.catalog.routing.fixed[task]
        if wanted in models:
            return wanted, f"{task_note}{task} goes to {wanted}"
        name = self.fallbacks(wanted, models)[0]
        return name, f"{task_note}{task} goes to {wanted}, which is not eligible"

    def policy_for(self, request: ChatRequest) -> str:
        """The caller's choice, else the table if they said what the request is or who asks."""
        if request.router.policy:
            return request.router.policy
        if self.catalog.routing.tasks and (request.router.task or request.router.plan):
            return "table"
        return self.catalog.routing.default_policy

    def _row(self, request: ChatRequest) -> str:
        task = request.router.task
        return task if task and task in self.catalog.routing.tasks else UNKNOWN_TASK

    def _from_table(self, request: ChatRequest, models: dict[str, Model]) -> tuple[str, str]:
        row, plan = self._row(request), self.plan_of(request)
        assert plan is not None
        route = self.catalog.routing.tasks[row]
        wanted = route.plans[plan]
        reason = f"{row} on the {plan} plan goes to {wanted}"
        if row == UNKNOWN_TASK and request.router.task not in (None, UNKNOWN_TASK):
            reason = f"no policy for task {request.router.task}, so {reason}"
        if wanted in models:
            return wanted, reason
        if route.backup in models:
            return route.backup, f"{reason}, which is not eligible, so its backup"
        return self.fallbacks(wanted, models)[0], f"{reason}, which is not eligible"

    def plan_of(self, request: ChatRequest) -> str | None:
        plan = request.router.plan or self.catalog.default_plan
        if request.router.plan and request.router.plan not in self.catalog.plans:
            known = ", ".join(self.catalog.plans) or "none are set up"
            raise RequestError(400, "unknown_plan", f"unknown plan {plan} (plans: {known})")
        return plan

    def fallbacks(self, chosen: str, models: dict[str, Model]) -> list[str]:
        """Other models, best substitute first: healthy, another provider, close in strength."""
        origin = self.catalog.models[chosen]

        def rank(name: str) -> tuple:
            m = models[name]
            return (
                self.breaker.is_open(m.provider),
                m.provider == origin.provider,
                abs(m.tier - origin.tier),
                -m.tier,
                name,
            )

        return sorted((n for n in models if n != chosen), key=rank)

    # Conversations

    @staticmethod
    def conversation_key(request: ChatRequest, caller: str) -> str:
        """The caller's own id, or else the opening messages, which stay the same each turn."""
        if request.router.conversation_id:
            identity: Any = ["id", request.router.conversation_id]
        else:
            opening = []
            for message in request.messages:
                opening.append([message["role"], message_text(message)])
                if message["role"] == "user":
                    break
            identity = ["opening", opening]
        return hashlib.sha256(json.dumps([caller, identity]).encode()).hexdigest()

    @staticmethod
    def continues(request: ChatRequest) -> bool:
        return bool(request.router.conversation_id) or any(
            m["role"] == "assistant" for m in request.messages
        )

    # Running a request

    def _start(self, request: ChatRequest, caller: str = "") -> Trace:
        size = sum(len(json.dumps(m, ensure_ascii=False)) for m in request.messages)
        size += len(json.dumps(request.tools)) if request.tools else 0
        # A rough count, on the high side for English, so limits are not overshot.
        tokens = math.ceil(size / 3.5)
        task = request.router.task or classify_task(request.last_user_text())
        trace = Trace(request, task, tokens, self.catalog.version, plan=self.plan_of(request))
        if request.user:
            who = json.dumps([caller, "user", request.user])
            trace.user_key = hashlib.sha256(who.encode()).hexdigest()
        return trace

    async def _plan(
        self, trace: Trace, caller: str
    ) -> tuple[list[str], dict[str, Model], Hold, str | None]:
        """Pick a model and its fallbacks, and hold the expected cost against the budget."""
        request = trace.request
        named = request.model != "auto"
        if named:
            if request.router.policy or request.router.check:
                raise RequestError(400, "invalid_request", "a policy or check needs model: auto")
            if request.model not in self.models:
                raise RequestError(404, "model_not_found", f"unknown model {request.model}")
            if request.router.models and request.model not in request.router.models:
                raise RequestError(400, "invalid_request", "the named model is not in models")
        if request.router.models and (
            unknown := set(request.router.models) - set(self.catalog.models)
        ):
            raise RequestError(404, "model_not_found", f"unknown models {sorted(unknown)}")

        models = self.eligible(request, trace.prompt_tokens)
        key = None
        if named:
            if request.model not in models:
                raise RequestError(400, "no_eligible_model", f"{request.model} cannot serve this")
            chosen, trace.policy, trace.reason = request.model, "named", "the caller named it"
        else:
            trace.policy = self.policy_for(request)
            key = self.conversation_key(request, caller)
            if trace.policy == "table":
                # A new task, plan or policy version is a reason to choose a model again.
                parts = [key, self._row(request), trace.plan, self.catalog.version]
                key = hashlib.sha256(json.dumps(parts).encode()).hexdigest()
            pinned = None
            if self.continues(request):
                ttl = self.catalog.limits.conversation_ttl_hours * 3600
                pinned = await asyncio.to_thread(self.store.pinned, key, ttl)
            if pinned in models:
                chosen, trace.reason = pinned, "same model as earlier in this conversation"
            else:
                chosen, trace.reason = self.pick(
                    trace.policy, request, trace.task, trace.prompt_tokens, models
                )
            self._shadow(trace, models)

        price = {n: self.estimate(m, request, trace.prompt_tokens) for n, m in models.items()}
        cheapest = chosen if named else min(price, key=lambda n: (price[n], n != chosen))
        hold, over = await self.budget.reserve(
            self.catalog, price[chosen], price[cheapest], trace.user_key, trace.plan
        )
        if over and cheapest != chosen:
            chosen, trace.reason = cheapest, f"over {over}, so the cheapest model"
            key = None  # Do not keep the conversation on it tomorrow.
        trace.planned = chosen

        fallback = request.router.allow_fallback
        if fallback if fallback is not None else not named:
            others = self.fallbacks(chosen, models)
            if trace.policy == "table":
                backup = self.catalog.routing.tasks[self._row(request)].backup
                others.sort(key=lambda n: n != backup)
            order = [chosen, *others]
            if self.breaker.is_open(models[chosen].provider):
                order.sort(key=lambda n: self.breaker.is_open(models[n].provider))
        else:
            order = [chosen]
        return order, models, hold, key

    def _shadow(self, trace: Trace, models: dict[str, Model]) -> None:
        policy = self.catalog.routing.shadow_policy
        if not policy:
            return
        try:
            trace.shadow_model, _ = self.pick(
                policy, trace.request, trace.task, trace.prompt_tokens, models
            )
        except Exception:  # A shadow must never break a real request.
            log.exception("shadow policy failed")

    def _body(self, trace: Trace, model: Model) -> dict[str, Any]:
        cap = trace.request.router.max_cost_usd
        tokens = self._affordable(
            trace.request, model, trace.prompt_tokens, None if cap is None else cap - trace.cost
        )
        if not tokens:
            raise RequestError(402, "cost_limit", "the cost limit leaves nothing for another call")
        return {
            "messages": trace.request.messages,
            "max_tokens": tokens,
            **trace.request.forwarded(),
        }

    def _charge(
        self, trace: Trace, name: str, usage: dict[str, Any] | None, answer: str = ""
    ) -> float:
        """Add one call's cost to the trace. Estimates when the provider sent no usage."""
        usage = usage or {}
        prompt = int(usage.get("prompt_tokens") or trace.prompt_tokens)
        output = usage.get("completion_tokens")
        output = int(output) if output is not None else math.ceil(len(answer) / 3.5)
        cached = int((usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0)
        written = int(usage.get("cache_creation_input_tokens") or 0)
        cost = self.catalog.models[name].cost(prompt, output, cached, written)
        trace.cost += cost
        trace.used_prompt_tokens += prompt
        trace.used_output_tokens += output
        return cost

    def _baseline(self, trace: Trace, usage: dict[str, Any] | None) -> None:
        """What the final answer's tokens would have cost on the baseline model."""
        usage = usage or {}
        trace.baseline_cost = self.catalog.models[self.catalog.baseline_model].cost(
            int(usage.get("prompt_tokens") or trace.prompt_tokens),
            int(usage.get("completion_tokens") or 0),
        )

    def _failed(self, trace: Trace, name: str, error: ProviderError, began: float) -> None:
        trace.attempts.append(
            {
                "model": name,
                "status": error.status or "unreachable",
                "error": str(error),
                "ms": round((time.perf_counter() - began) * 1000, 1),
            }
        )
        if not error.callers_fault:
            self.breaker.failed(self.catalog.models[name].provider)

    async def _call(self, trace: Trace, name: str, body: dict[str, Any]) -> dict[str, Any]:
        """One model, with retries. Raises ProviderError when it still fails."""
        model = self.catalog.models[name]
        for attempt in range(self.catalog.limits.retries + 1):
            began = time.perf_counter()
            try:
                async with asyncio.timeout(self.catalog.limits.timeout_seconds):
                    response = await self.provider.complete(name, model, body)
            except (TimeoutError, ProviderError) as raised:
                error = (
                    raised if isinstance(raised, ProviderError) else ProviderError(None, "timeout")
                )
                self._failed(trace, name, error, began)
                if not error.worth_retrying or attempt == self.catalog.limits.retries:
                    raise error from raised
                await asyncio.sleep(0.2 * 2**attempt)
                continue
            self.breaker.succeeded(model.provider)
            cost = self._charge(trace, name, response.get("usage"), _content(response))
            trace.attempts.append(
                {
                    "model": name,
                    "status": "ok",
                    "cost_usd": round(cost, 8),
                    "ms": round((time.perf_counter() - began) * 1000, 1),
                }
            )
            return response
        raise AssertionError("unreachable")

    async def complete(self, request: ChatRequest, caller: str = "") -> dict[str, Any]:
        trace = self._start(request, caller)
        if request.router.policy == "cascade" or request.router.check:
            return await self._cascade(trace)
        order, models, hold, key = await self._plan(trace, caller)
        trace.router_ms = (time.perf_counter() - trace.started) * 1000
        try:
            for name in order:
                try:
                    response = await self._call(trace, name, self._body(trace, models[name]))
                except ProviderError as error:
                    if error.callers_fault:
                        raise RequestError(400, "provider_rejected", _rejected(name)) from error
                    continue
                self._answered(trace, name, response.get("usage"))
                await self._pin(key, name)
                return self._reply(trace, response)
            raise RequestError(502, "providers_unavailable", "every eligible model failed")
        finally:
            await self._finish(trace, hold)

    def _answered(self, trace: Trace, name: str, usage: dict[str, Any] | None) -> None:
        trace.model, trace.status = name, "ok"
        self._baseline(trace, usage)
        if trace.planned and name != trace.planned:
            trace.reason += f"; {trace.planned} was unavailable, so {name} answered"

    @staticmethod
    def _reply(trace: Trace, response: dict[str, Any]) -> dict[str, Any]:
        return {**response, "model": trace.model, "router": trace.summary()}

    async def _pin(self, key: str | None, name: str) -> None:
        if not key:
            return
        try:
            await asyncio.to_thread(self.store.pin, key, name)
        except Exception:  # The answer is already paid for, so still deliver it.
            log.exception("could not pin the conversation")

    async def _finish(self, trace: Trace, hold: Hold, counted: float = 0.0) -> None:
        self.budget.settle(hold, trace.cost - counted)
        row = {
            "id": trace.id,
            "created": time.time(),
            "day": today(),
            "status": trace.status,
            "task": trace.task,
            "policy": trace.policy,
            "model": trace.model,
            "reason": trace.reason,
            "stream": trace.request.stream,
            "fell_back": trace.planned is not None and trace.model not in (None, trace.planned),
            "check_passed": trace.check_passed,
            "cost_usd": trace.cost,
            "baseline_cost_usd": trace.baseline_cost,
            "prompt_tokens": trace.used_prompt_tokens,
            "output_tokens": trace.used_output_tokens,
            "router_ms": trace.router_ms,
            "total_ms": (time.perf_counter() - trace.started) * 1000,
            "shadow_policy": self.catalog.routing.shadow_policy if trace.shadow_model else None,
            "shadow_model": trace.shadow_model,
            "attempts": trace.attempts,
            "catalog_version": self.catalog.version,
            "plan": trace.plan,
            "user_key": trace.user_key,
            "prompt": json.dumps(trace.request.messages)
            if self.catalog.logging.store_prompts
            else None,
        }
        try:
            # Shielded so a caller hanging up does not lose the record of money spent.
            await asyncio.shield(asyncio.to_thread(self.store.log, row))
        except Exception:
            log.exception("could not log request %s", trace.id)

    # Streaming

    async def stream(
        self, request: ChatRequest, caller: str = ""
    ) -> tuple[Trace, AsyncIterator[dict[str, Any]]]:
        """Returns once the first piece has arrived, so failures before it can still fail over."""
        if request.router.check:
            raise RequestError(400, "invalid_request", "a checked answer cannot stream")
        trace = self._start(request, caller)
        order, models, hold, key = await self._plan(trace, caller)
        trace.router_ms = (time.perf_counter() - trace.started) * 1000
        timeout = self.catalog.limits.timeout_seconds
        handed_over = False
        try:
            for name in order:
                began = time.perf_counter()
                source = self.provider.stream(name, models[name], self._body(trace, models[name]))
                try:
                    async with asyncio.timeout(timeout):
                        first = await anext(source)
                except (TimeoutError, StopAsyncIteration, ProviderError) as raised:
                    await source.aclose()  # type: ignore[attr-defined]
                    error = (
                        raised
                        if isinstance(raised, ProviderError)
                        else ProviderError(None, "no answer")
                    )
                    self._failed(trace, name, error, began)
                    if error.callers_fault:
                        raise RequestError(400, "provider_rejected", _rejected(name)) from error
                    continue
                self.breaker.succeeded(models[name].provider)
                trace.model = name
                await self._pin(key, name)
                # Count the estimate as spent now. If the caller vanishes before reading a
                # word, the relay below never runs and could not release a reservation.
                self.budget.settle(hold, hold.amount)
                handed_over = True
                return trace, self._relay(trace, name, first, source, hold, began)
            raise RequestError(502, "providers_unavailable", "every eligible model failed")
        finally:
            if not handed_over:
                await self._finish(trace, hold)

    async def _relay(
        self,
        trace: Trace,
        name: str,
        first: dict[str, Any],
        source: AsyncIterator[dict[str, Any]],
        hold: Hold,
        began: float,
    ) -> AsyncIterator[dict[str, Any]]:
        usage: dict[str, Any] | None = None
        text: list[str] = []
        status: Any = "stopped early"  # Stays so when the caller hangs up.
        try:
            async with aclosing(source):  # type: ignore[type-var]
                chunk: dict[str, Any] | None = first
                while chunk is not None:
                    usage = chunk.get("usage") or usage
                    for choice in chunk.get("choices") or ():
                        text.append((choice.get("delta") or {}).get("content") or "")
                    yield {**chunk, "model": name}
                    async with asyncio.timeout(self.catalog.limits.timeout_seconds):
                        chunk = await anext(source, None)
            status = "ok"
            self._answered(trace, name, usage)
        except (TimeoutError, ProviderError) as error:
            # Words have already been sent, so another model cannot take over.
            status = getattr(error, "status", None) or "unreachable"
            self.breaker.failed(self.catalog.models[name].provider)
            yield {"error": {"code": "stream_interrupted", "message": "the provider stopped"}}
        finally:
            cost = self._charge(trace, name, usage, "".join(text))
            trace.attempts.append(
                {
                    "model": name,
                    "status": status,
                    "cost_usd": round(cost, 8),
                    "ms": round((time.perf_counter() - began) * 1000, 1),
                }
            )
            await self._finish(trace, Hold(0.0, hold.user_key), counted=hold.amount)
        yield {
            "id": trace.id,
            "object": "chat.completion.chunk",
            "created": int(time.time()),
            "model": name,
            "choices": [],
            "router": trace.summary(),
        }

    # Cascade

    async def _cascade(self, trace: Trace) -> dict[str, Any]:
        """Try cheap models first and pay for a strong one only when the check fails."""
        request = trace.request
        if request.model != "auto":
            raise RequestError(400, "invalid_request", "a cascade needs model: auto")
        if request.router.policy not in (None, "cascade"):
            raise RequestError(400, "invalid_request", "a check needs the cascade policy")
        check = request.router.check
        schema = check.json_schema if check else None
        if schema is None and request.wants_json_schema:
            schema = ((request.response_format or {}).get("json_schema") or {}).get("schema")
        kind = check.type if check else "json_schema"
        validator = None
        if kind == "json_schema":
            if not isinstance(schema, dict):
                raise RequestError(
                    400, "invalid_request", "a cascade needs a check or a JSON schema"
                )
            validator = checks.schema_validator(schema)

        trace.policy = "cascade"
        models = self.eligible(request, trace.prompt_tokens)
        ladder = [n for n in self.catalog.routing.cascade.ladder if n in models]
        if not ladder:
            # The caller's own list may hold none of the usual steps, so go cheapest first.
            ladder = sorted(
                models, key=lambda n: self.estimate(models[n], request, trace.prompt_tokens)
            )
        steps = [self.estimate(models[n], request, trace.prompt_tokens) for n in ladder]
        hold, over = await self.budget.reserve(
            self.catalog, sum(steps), steps[0], trace.user_key, trace.plan
        )
        if over:
            ladder = ladder[:1]
        trace.router_ms = (time.perf_counter() - trace.started) * 1000
        try:
            if kind == "agreement":
                answer = await self._agreement(trace, ladder, models, over is not None)
            else:
                answer = None
                for step, name in enumerate(ladder):
                    try:
                        response = await self._call(trace, name, self._body(trace, models[name]))
                    except ProviderError as error:
                        if error.callers_fault:
                            raise RequestError(400, "provider_rejected", _rejected(name)) from error
                        continue
                    except RequestError:
                        break  # The cost cap allows no further step; keep the last answer.
                    answer = (name, response)
                    text = _content(response)
                    if validator is not None:
                        trace.check_passed = checks.matches_schema(text, validator)
                    elif kind == "rule":
                        assert check is not None
                        trace.check_passed = checks.follows_rule(text, check.one_of, check.contains)
                    elif step == len(ladder) - 1:
                        trace.check_passed = None  # Nothing stronger to escalate to.
                    else:
                        trace.check_passed = await self._verify(trace, text)
                    if trace.check_passed or trace.check_passed is None:
                        break
                    trace.attempts[-1]["check"] = "failed"
            if answer is None:
                raise RequestError(
                    502, "providers_unavailable", "every model in the cascade failed"
                )
            name, response = answer
            outcome = {True: "passed", False: "failed", None: "was not needed on the last step"}
            trace.reason = trace.reason or (
                f"{name} answered; the {kind} check {outcome[trace.check_passed]}"
            )
            self._answered(trace, name, response.get("usage"))
            return self._reply(trace, response)
        finally:
            await self._finish(trace, hold)

    async def _agreement(
        self, trace: Trace, ladder: list[str], models: dict[str, Model], over: bool
    ) -> tuple[str, dict[str, Any]] | None:
        """Ask the first two models at once. Keep a shared answer, else ask the last model."""
        check = trace.request.router.check
        marker = check.answer_marker if check else None
        pair = ladder[:2]
        # Both calls are planned together, so each may use only half of what the cap leaves.
        bodies = [self._body(trace, models[n]) for n in pair]
        cap = trace.request.router.max_cost_usd
        if cap is not None:
            for name, body in zip(pair, bodies, strict=True):
                tokens = self._affordable(
                    trace.request, models[name], trace.prompt_tokens, cap / len(pair)
                )
                if not tokens:
                    raise RequestError(402, "cost_limit", "the cost limit is too low for two calls")
                body["max_tokens"] = tokens
        results = await asyncio.gather(
            *(self._call(trace, n, b) for n, b in zip(pair, bodies, strict=True)),
            return_exceptions=True,
        )
        good = []
        for name, result in zip(pair, results, strict=True):
            if isinstance(result, ProviderError):
                if result.callers_fault:
                    raise RequestError(400, "provider_rejected", _rejected(name)) from result
            elif isinstance(result, BaseException):
                raise result
            else:
                good.append((name, result))
        if len(good) == 2:
            first, second = (checks.final_answer(_content(r), marker) for _, r in good)
            if first and first == second:
                trace.check_passed = True
                trace.reason = f"{pair[0]} and {pair[1]} agreed"
                return good[0]
        trace.check_passed = False
        stronger = ladder[2:]
        if stronger:  # Stand-ins, tried only if the strong model is down.
            stand_ins = self.fallbacks(stronger[-1], models)
            strength = models[stronger[-1]].tier
            stronger += [n for n in stand_ins if n not in ladder and models[n].tier >= strength]
        for name in stronger:
            try:
                response = await self._call(trace, name, self._body(trace, models[name]))
            except ProviderError:
                continue
            except RequestError:
                break
            why = "did not agree" if len(good) == 2 else "could not be compared"
            trace.reason = f"the cheap models {why}, so {name} decided"
            return name, response
        if good:
            trace.reason = (
                "over the daily budget, so one cheap model, unchecked"
                if over
                else "no agreement and no stronger model available"
            )
            return good[0]
        return None

    async def _verify(self, trace: Trace, answer: str) -> bool:
        name = self.catalog.routing.cascade.verifier
        if name not in self.models:
            raise RequestError(400, "no_verifier", f"{name} is not available")
        task = "\n\n".join(f"{m['role']}: {message_text(m)}" for m in trace.request.messages)
        body = {"messages": checks.verifier_messages(task, answer), "max_tokens": 2000}
        try:
            reply = await self._call(trace, name, body)
        except ProviderError:
            return False  # Unchecked counts as failed, so quality never depends on luck.
        trace.attempts[-1]["purpose"] = "verifier"
        return checks.verdict_is_pass(_content(reply))


def _content(response: dict[str, Any]) -> str:
    choices = response.get("choices") or [{}]
    return (choices[0].get("message") or {}).get("content") or ""


def _rejected(name: str) -> str:
    return f"{name} rejected the request as invalid"
