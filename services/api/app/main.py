from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .routers import usage
from .settings import get_cors_origins


def create_app() -> FastAPI:
    application = FastAPI(title="Aether API", version="0.1.0")
    application.add_middleware(
        CORSMiddleware,
        allow_origins=get_cors_origins(),
        allow_credentials=False,
        allow_methods=["GET", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
    application.include_router(usage.router)

    @application.get("/")
    def root() -> dict[str, bool]:
        return {"ok": True}

    return application


app = create_app()
