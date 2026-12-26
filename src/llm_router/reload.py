"""Applies edits to the catalogue file while the service runs."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from pathlib import Path

from llm_router.config import parse_catalog
from llm_router.engine import Engine
from llm_router.providers import Provider
from llm_router.store import Store

log = logging.getLogger("llm_router")


class LiveEngine:
    """Holds the current engine and swaps it when the file changes.

    Requests already running finish on the engine, and so the policy, they started with.
    """

    def __init__(
        self,
        path: Path,
        provider: Provider,
        store: Store,
        available_providers: set[str] | None = None,
    ) -> None:
        self.path, self.provider, self.store = path, provider, store
        self.available = available_providers
        self.error: str | None = None  # Why the newest edit was refused, if it was.
        self._source = path.read_text()
        self.engine = self._build(self._source, None)

    def _build(self, source: str, previous: Engine | None) -> Engine:
        catalog = parse_catalog(source)
        engine = Engine(catalog, self.provider, self.store, self.available, previous=previous)
        self.store.save_catalog(catalog.version, source)
        return engine

    def refresh(self) -> bool:
        """Load the file if it changed. A bad edit is reported and the old policy stays."""
        try:
            source = self.path.read_text()
            if source == self._source:
                self.error = None
                return False
            self.engine = self._build(source, self.engine)
        except Exception as error:
            if str(error) != self.error:
                log.error("kept policy %s: %s", self.engine.catalog.version, error)
            self.error = str(error)
            return False
        self._source, self.error = source, None
        log.warning("now using policy %s", self.engine.catalog.version)
        return True

    async def watch(self, seconds: float) -> None:
        while True:
            await asyncio.sleep(seconds)
            with contextlib.suppress(Exception):  # refresh() reports its own problems.
                await asyncio.to_thread(self.refresh)
