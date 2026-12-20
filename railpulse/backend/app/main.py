"""RailPulse API."""
import os
from contextlib import asynccontextmanager
from pathlib import Path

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


# On AWS the built website ships inside the API Lambda (STATIC_DIR), so one API Gateway address serves
# both the app and /api. Declared last: every /api route above wins; unknown /api paths stay 404.
_static_env = os.getenv("STATIC_DIR", "")
if _static_env and Path(_static_env).is_dir():
    from fastapi import HTTPException
    from fastapi.responses import FileResponse

    _static = Path(_static_env).resolve()

    @app.get("/{full_path:path}", include_in_schema=False)
    def website(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        target = (_static / full_path).resolve()
        if full_path and target.is_file() and _static in target.parents:
            return FileResponse(target)
        return FileResponse(_static / "index.html")
