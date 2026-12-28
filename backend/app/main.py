from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from starlette.middleware.sessions import SessionMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.agent.llm import make_llm
from app.api.routes import router
from app.config import Settings, get_settings
from app.db.models import Base, Employee
from app.db.session import PROJECT_ROOT, make_engine, make_session_factory
from app.security import RateLimiter, SecurityMiddleware

FRONTEND = PROJECT_ROOT / "frontend" / "dist"  # created by `npm run build`


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    engine = make_engine(settings.database_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Adds tables introduced by newer code. Existing tables and data are untouched.
        Base.metadata.create_all(engine)
        # Fail at startup with a clear fix instead of on the first request.
        with app.state.session_factory() as session:
            if session.scalar(select(Employee.id).limit(1)) is None:
                raise RuntimeError("Database is empty. Run: python -m app.db.seed")
        yield
        engine.dispose()

    app = FastAPI(title="ResolveAI", version="0.1.0", lifespan=lifespan)
    app.state.session_factory = make_session_factory(engine)
    app.state.llm = make_llm(settings)
    app.state.max_steps = settings.agent_max_steps
    app.state.chat_limiter = RateLimiter(settings.chat_messages_per_minute)
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_secret.get_secret_value(),
        max_age=8 * 60 * 60,
        same_site="lax",  # other sites cannot send POSTs with this cookie
        https_only=settings.session_cookie_secure,
    )
    app.add_middleware(SecurityMiddleware)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
    app.include_router(router)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "llm_mode": settings.llm_mode}

    # Last, because a mount at / answers every path not matched above.
    if FRONTEND.is_dir():
        app.mount("/", StaticFiles(directory=FRONTEND, html=True))

    return app


app = create_app()
