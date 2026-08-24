"""FastAPI アプリケーションのエントリポイント。"""

from __future__ import annotations

from contextlib import asynccontextmanager

import yaml
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.deps import AWS_REGION, get_boto_session
from app.model_catalog import load_model_catalog
from app.routers import models as models_router
from app.routers import playground as playground_router
from app.routers import quiz as quiz_router

SETTINGS_PATH = "config/settings.yaml"
MODELS_PATH = "config/models.yaml"


def load_settings(path: str = SETTINGS_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.catalog = load_model_catalog(MODELS_PATH)
    app.state.boto_session = get_boto_session()
    app.state.settings = load_settings(SETTINGS_PATH)
    app.state.region = AWS_REGION
    yield


app = FastAPI(title="Bedrock Model Quiz", lifespan=lifespan)

app.include_router(models_router.router)
app.include_router(quiz_router.router)
app.include_router(playground_router.router)

app.mount("/", StaticFiles(directory="static", html=True), name="static")
