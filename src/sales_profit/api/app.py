"""FastAPI application.

Run locally:  uvicorn sales_profit.api.app:app --reload
Docs:         http://localhost:8000/docs

There is no login yet: do not expose this API to the internet with real data.
"""

import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session, sessionmaker

from ..adapters import AdapterError
from ..catalog import CatalogError
from ..db.connection import make_engine, make_session_factory
from .routes import catalog, imports, reports


def create_app(session_factory: sessionmaker[Session] | None = None) -> FastAPI:
    app = FastAPI(
        title="Lucro por produto e portal",
        description="Quanto eu lucro de verdade com cada produto, e em qual portal?",
        version="0.3.0",
    )
    app.state.session_factory = session_factory or make_session_factory(make_engine())

    # The Vite dev server runs on another port, so the browser needs CORS.
    origins = os.environ.get("CORS_ORIGINS", "http://localhost:5173").split(",")
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])

    @app.exception_handler(AdapterError)
    @app.exception_handler(CatalogError)
    async def invalid_input(request: Request, error: ValueError) -> JSONResponse:
        # Wrong file format, unknown marketplace or SKU: the user can fix it.
        return JSONResponse(status_code=422, content={"detail": str(error)})

    @app.get("/api/health", tags=["status"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(reports.router)
    app.include_router(catalog.router)
    app.include_router(imports.router)
    return app


app = create_app()
