from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api import auth, listings, suppliers, users, wines
from app.core.config import get_settings
from app.core.db import SessionLocal


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Wine Program Manager API", version="0.1.0", root_path="")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health", tags=["meta"])
    def health() -> dict[str, str]:
        with SessionLocal() as s:
            s.execute(text("SELECT 1"))
        return {"status": "ok"}

    for r in (auth.router, users.router, wines.router, suppliers.router, listings.router):
        app.include_router(r, prefix="/api")
    return app


app = create_app()
