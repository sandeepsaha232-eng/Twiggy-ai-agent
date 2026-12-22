import os
from contextlib import asynccontextmanager

from anyio import CancelScope, CapacityLimiter, to_thread
from anyio.lowlevel import RunVar
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

class Base(DeclarativeBase):
    pass

def make_engine(url: str):
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+psycopg://", 1)
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    engine = create_engine(url, pool_pre_ping=True, connect_args={"check_same_thread": False} if url.startswith("sqlite") else {})
    if engine.dialect.name == "sqlite":
        @event.listens_for(engine, "connect")
        def sqlite_config(conn, _):
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA busy_timeout=10000")
    return engine

engine = make_engine(os.getenv("DATABASE_URL", "sqlite:///./twiggy.db"))
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
_rest_transactions = RunVar("twiggy_rest_transactions", default=None)

@asynccontextmanager
async def request_session(factory):
    # Backpressure before dispatching sync dependencies keeps worker capacity
    # available for route handlers and rollback while other requests hold DB locks.
    limiter = _rest_transactions.get()
    if limiter is None:
        limiter = CapacityLimiter(8)
        _rest_transactions.set(limiter)
    async with limiter:
        db = factory()
        try:
            yield db
        finally:
            with CancelScope(shield=True):
                await to_thread.run_sync(db.close)

async def get_db():
    async with request_session(SessionLocal) as db:
        yield db
