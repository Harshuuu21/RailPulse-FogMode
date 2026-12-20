"""RailPulse API."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .db import SessionLocal, create_schema, engine
from .routers import admin, auth, demo, fog, operator, passenger


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Local development with SQLite: create tables and demo data automatically.
    # For Postgres (Neon) run `python -m scripts.init_db` once instead.
    if engine.dialect.name == "sqlite":
        from .seed import seed_all

        create_schema()
        with SessionLocal() as db:
            seed_all(db)
    yield


# FastAPI's built-in OpenTelemetry switches itself on when the host configures a provider. Vercel's
# Python runtime does, with an incompatible logs API, which made every request fail (500). We don't
# use it, so it stays off.
app = FastAPI(title="RailPulse API", version="1.0.0", lifespan=lifespan,
              telemetry={"tracing": False, "metrics": False, "logs": False})
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (auth.router, passenger.router, operator.router, admin.router, demo.router, fog.router):
    app.include_router(r)


@app.get("/api/health")
def health():
    return {"status": "ok", "database": engine.dialect.name}
