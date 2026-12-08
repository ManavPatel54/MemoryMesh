from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from .config import Settings
from .database import open_database
from .migrations import migrate
from .routers.resolutions import router as resolution_router
from .routers.questions import router as question_router
from .routers.chat import router as chat_router
from .routers.explorer import router as explorer_router
from .routers.api import router
from .routers.ingestion import router as ingestion_router
from .services.providers import make_providers, ProviderError


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.load()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = open_database(settings.database_url)
        try:
            migrate(engine)
            app.state.engine = engine
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="MemoryMesh", version="0.2.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.providers = make_providers(settings)
    app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins),
                       allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Content-Type"])

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        # Pydantic includes raw inputs by default, including source references.
        issues = [{"loc": err["loc"], "msg": err["msg"]} for err in exc.errors()]
        return JSONResponse(status_code=422, content={"detail": issues})

    @app.exception_handler(OperationalError)
    async def database_unavailable(request: Request, exc: OperationalError):
        return JSONResponse(status_code=503, content={"detail": "Database unavailable. Try again."})

    @app.exception_handler(ProviderError)
    async def provider_failure(request: Request, exc: ProviderError):
        return JSONResponse(status_code=exc.status, content={"detail": str(exc)})

    app.include_router(ingestion_router)
    app.include_router(resolution_router)
    app.include_router(question_router)
    app.include_router(chat_router)
    app.include_router(explorer_router)
    app.include_router(router)
    return app


app = create_app()
