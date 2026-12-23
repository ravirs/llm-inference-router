"""The HTTP service."""

import asyncio
import contextlib
import hashlib
import hmac
import json
import os
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse

from llm_router import __version__
from llm_router.config import catalog_path
from llm_router.engine import Engine, Trace
from llm_router.providers import LiteLLMProvider, SimulatedProvider, configured_providers
from llm_router.reload import LiveEngine
from llm_router.schemas import ChatRequest, RequestError
from llm_router.store import Store


def error_body(code: str, message: str) -> dict[str, Any]:
    return {"error": {"message": message, "type": "router_error", "code": code}}


def headers_for(trace: dict[str, Any], *, final: bool) -> dict[str, str]:
    headers = {
        "X-Router-Request-Id": trace["request_id"],
        "X-Router-Model": trace["model"] or "",
        "X-Router-Policy": trace["policy"],
        "X-Router-Reason": trace["reason"].encode("ascii", "replace").decode(),
    }
    if final:  # A stream's cost is only known at its end, so it is in the last event.
        headers["X-Router-Cost-USD"] = f"{trace['cost_usd']:.8f}"
    return headers


def create_app(
    source: Engine | LiveEngine, api_keys: tuple[str, ...], reload_seconds: float = 15
) -> FastAPI:
    """`api_keys` may be empty, which lets anyone who can reach the service use it."""

    @contextlib.asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if not isinstance(source, LiveEngine):
            yield
            return
        watcher = asyncio.create_task(source.watch(reload_seconds))
        yield
        watcher.cancel()

    def current() -> Engine:
        return source.engine if isinstance(source, LiveEngine) else source

    app = FastAPI(title="LLM Inference Router", version=__version__, lifespan=lifespan)

    async def caller(authorization: Annotated[str, Header()] = "") -> str:
        if not api_keys:
            return "anonymous"
        given = authorization.removeprefix("Bearer ").encode()
        # Compare with every key, so timing does not reveal which one was close.
        matches = [k for k in api_keys if hmac.compare_digest(given, k.encode())]
        if not matches:
            raise RequestError(401, "invalid_api_key", "missing or wrong API key")
        return hashlib.sha256(matches[0].encode()).hexdigest()[:16]

    Caller = Annotated[str, Depends(caller)]

    @app.exception_handler(RequestError)
    async def request_error(_: Request, error: RequestError) -> JSONResponse:
        return JSONResponse(error_body(error.code, error.message), error.status)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, error: RequestValidationError) -> JSONResponse:
        first = error.errors()[0]
        where = ".".join(str(p) for p in first["loc"] if p != "body")
        message = f"{where}: {first['msg']}" if where else first["msg"]
        return JSONResponse(error_body("invalid_request", message), 400)

    @app.get("/healthz")
    async def health() -> dict[str, Any]:
        refused = isinstance(source, LiveEngine) and source.error is not None
        return {
            "status": "ok",
            "catalog": current().catalog.version,
            "catalog_edit_refused": refused,  # The log says why; it may name private models.
        }

    @app.get("/v1/models")
    async def models(_: Caller) -> dict[str, Any]:
        names = ["auto", *current().models]
        return {
            "object": "list",
            "data": [{"id": n, "object": "model", "owned_by": "router"} for n in names],
        }

    @app.get("/v1/router/stats")
    def stats(_: Caller, days: Annotated[int, Query(ge=1, le=365)] = 7) -> dict[str, Any]:
        return current().store.stats(days)

    @app.post("/v1/chat/completions")
    async def chat(request: ChatRequest, who: Caller) -> Any:
        if not request.stream:
            answer = await current().complete(request, who)
            return JSONResponse(answer, headers=headers_for(answer["router"], final=True))
        trace, chunks = await current().stream(request, who)
        return StreamingResponse(
            server_sent_events(chunks),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", **stream_headers(trace)},
        )

    return app


def stream_headers(trace: Trace) -> dict[str, str]:
    return headers_for(trace.summary(), final=False)


async def server_sent_events(chunks: AsyncIterator[dict[str, Any]]) -> AsyncIterator[str]:
    try:
        async for chunk in chunks:
            yield f"data: {json.dumps(chunk)}\n\n"
        yield "data: [DONE]\n\n"
    finally:
        await chunks.aclose()  # type: ignore[attr-defined]


def app_from_environment() -> FastAPI:
    keys = tuple(k.strip() for k in os.environ.get("ROUTER_API_KEYS", "").split(",") if k.strip())
    if not keys and os.environ.get("ROUTER_ALLOW_ANONYMOUS") != "1":
        raise SystemExit(
            "Set ROUTER_API_KEYS to a comma-separated list of keys, "
            "or ROUTER_ALLOW_ANONYMOUS=1 for local use."
        )
    simulated = os.environ.get("ROUTER_SIMULATE") == "1"
    down = {p for p in os.environ.get("ROUTER_SIMULATE_DOWN", "").split(",") if p}
    delay = float(os.environ.get("ROUTER_SIMULATE_DELAY", "0"))
    live = LiveEngine(
        catalog_path(),
        SimulatedProvider(down, delay) if simulated else LiteLLMProvider(),
        Store(os.environ.get("DATABASE_URL", "sqlite:///router.db")),
        None if simulated else configured_providers(),
    )
    return create_app(live, keys, float(os.environ.get("ROUTER_RELOAD_SECONDS", "15")))
