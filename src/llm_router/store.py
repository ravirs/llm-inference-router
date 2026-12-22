"""Request log, conversation pins and spend, in Postgres or SQLite."""

from __future__ import annotations

import time
from typing import Any

import sqlalchemy as sa

metadata = sa.MetaData()

requests = sa.Table(
    "requests",
    metadata,
    sa.Column("id", sa.String(40), primary_key=True),
    sa.Column("created", sa.Float, nullable=False),
    sa.Column("day", sa.String(10), nullable=False, index=True),
    sa.Column("status", sa.String(20), nullable=False),
    sa.Column("task", sa.String(20), nullable=False),
    sa.Column("policy", sa.String(20), nullable=False),
    sa.Column("model", sa.String(100)),
    sa.Column("reason", sa.Text, nullable=False),
    sa.Column("stream", sa.Boolean, nullable=False),
    sa.Column("fell_back", sa.Boolean, nullable=False),
    sa.Column("check_passed", sa.Boolean),
    sa.Column("cost_usd", sa.Float, nullable=False),
    sa.Column("baseline_cost_usd", sa.Float, nullable=False),
    sa.Column("prompt_tokens", sa.Integer, nullable=False),
    sa.Column("output_tokens", sa.Integer, nullable=False),
    sa.Column("router_ms", sa.Float, nullable=False),
    sa.Column("total_ms", sa.Float, nullable=False),
    sa.Column("shadow_policy", sa.String(20)),
    sa.Column("shadow_model", sa.String(100)),
    sa.Column("attempts", sa.JSON, nullable=False),
    sa.Column("catalog_version", sa.String(40), nullable=False),
    sa.Column("prompt", sa.Text),  # Null unless logging.store_prompts is on.
)

pins = sa.Table(
    "conversation_pins",
    metadata,
    sa.Column("key", sa.String(64), primary_key=True),
    sa.Column("model", sa.String(100), nullable=False),
    sa.Column("updated", sa.Float, nullable=False),
)


def today() -> str:
    return time.strftime("%Y-%m-%d", time.gmtime())


class Store:
    """Synchronous on purpose; the engine calls it from worker threads."""

    def __init__(self, url: str) -> None:
        options: dict[str, Any] = {"pool_pre_ping": True}
        if url in ("sqlite://", "sqlite:///:memory:"):
            # One connection holds the whole in-memory database, so threads take turns.
            options = {
                "poolclass": sa.QueuePool,
                "pool_size": 1,
                "max_overflow": 0,
                "connect_args": {"check_same_thread": False},
            }
        self.engine = sa.create_engine(url, **options)
        try:
            metadata.create_all(self.engine)
        except sa.exc.DBAPIError:
            # Another copy starting at the same moment may have created a table first.
            metadata.create_all(self.engine)

    def log(self, row: dict[str, Any]) -> None:
        with self.engine.begin() as db:
            db.execute(requests.insert().values(**row))

    def spent(self, day: str) -> float:
        query = sa.select(sa.func.coalesce(sa.func.sum(requests.c.cost_usd), 0.0))
        with self.engine.connect() as db:
            return float(db.execute(query.where(requests.c.day == day)).scalar_one())

    def pin(self, key: str, model: str) -> None:
        now = time.time()
        with self.engine.begin() as db:
            changed = db.execute(
                pins.update().where(pins.c.key == key).values(model=model, updated=now)
            )
            if changed.rowcount:
                return
            try:
                with db.begin_nested():
                    db.execute(pins.insert().values(key=key, model=model, updated=now))
            except sa.exc.IntegrityError:
                pass  # Another request of the same conversation pinned it first.

    def pinned(self, key: str, max_age_seconds: float) -> str | None:
        query = sa.select(pins.c.model).where(
            pins.c.key == key, pins.c.updated > time.time() - max_age_seconds
        )
        with self.engine.connect() as db:
            return db.execute(query).scalar_one_or_none()

    def stats(self, days: int = 7) -> dict[str, Any]:
        since = time.time() - days * 86400
        r = requests.c
        recent = r.created > since
        totals = sa.select(
            sa.func.count(),
            sa.func.coalesce(sa.func.sum(r.cost_usd), 0.0),
            sa.func.coalesce(sa.func.sum(r.baseline_cost_usd), 0.0),
            sa.func.coalesce(sa.func.sum(sa.case((r.status == "ok", 1), else_=0)), 0),
            sa.func.coalesce(sa.func.sum(sa.case((r.fell_back, 1), else_=0)), 0),
        ).where(recent)
        by_model = (
            sa.select(r.model, sa.func.count(), sa.func.sum(r.cost_usd))
            .where(recent, r.model.is_not(None))
            .group_by(r.model)
            .order_by(sa.func.count().desc())
        )
        shadow = sa.select(
            sa.func.count(),
            sa.func.coalesce(sa.func.sum(sa.case((r.shadow_model == r.model, 1), else_=0)), 0),
        ).where(recent, r.shadow_model.is_not(None))
        with self.engine.connect() as db:
            count, cost, baseline, ok, fell_back = db.execute(totals).one()
            models = db.execute(by_model).all()
            shadowed, same = db.execute(shadow).one()
            router_ms = sorted(db.execute(sa.select(r.router_ms).where(recent)).scalars())
        return {
            "days": days,
            "requests": count,
            "answered": int(ok),
            "fell_back": int(fell_back),
            "cost_usd": float(cost),
            "baseline_cost_usd": float(baseline),
            "saving": 1 - cost / baseline if baseline else None,
            "router_ms_p95": router_ms[int(0.95 * (len(router_ms) - 1))] if router_ms else None,
            "models": [{"model": m, "requests": n, "cost_usd": float(c)} for m, n, c in models],
            "shadow": {"requests": shadowed, "same_choice": int(same)},
        }
