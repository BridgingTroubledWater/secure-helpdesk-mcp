from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.orm import sessionmaker

from helpdesk_api.config import Settings
from helpdesk_api.db import make_engine
from helpdesk_api.models import Base
from helpdesk_api.routes import kb, tickets, users
from helpdesk_api.seed import seed


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()  # values come from env

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = make_engine(settings.database_url)
        Base.metadata.create_all(engine)
        factory = sessionmaker(engine, expire_on_commit=False)
        if settings.seed_on_startup:
            with factory() as session:
                seed(session)
        app.state.settings = settings
        app.state.session_factory = factory
        yield
        engine.dispose()

    app = FastAPI(title="Northern Logistics Helpdesk API", lifespan=lifespan)
    app.include_router(tickets.router)
    app.include_router(users.router)
    app.include_router(kb.router)

    @app.get("/healthz", include_in_schema=False)
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    return app
