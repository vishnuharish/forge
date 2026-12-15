"""The FastAPI app: the API routers, CORS for the Vite dev server, startup and shutdown."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api import chat, projects, settings
from .config import get_settings
from .db import init_db
from .logging_setup import setup_logging
from .runtime.preview import preview_manager

setup_logging(get_settings())


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Create the tables on startup; stop every preview server on shutdown."""
    init_db()
    yield
    await preview_manager.stop_all()


app = FastAPI(title="Forge", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(projects.router)
app.include_router(settings.router)
app.include_router(chat.router)


@app.get("/api/health")
def health():
    return {"ok": True}
