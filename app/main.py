"""Application entry point: initialize storage and assemble the four API areas."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import api_admin, api_auth, api_planning, api_records
from .config import ROOT
from .db import init_db
from .seed import seed_demo, seed_permissions


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    seed_demo()
    seed_permissions()
    (ROOT / "data" / "uploads").mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(title="Hồ sơ phát triển Đảng — Nhóm 8", lifespan=lifespan)
app.mount("/assets", StaticFiles(directory=ROOT / "web"), name="assets")
app.include_router(api_auth.router)
app.include_router(api_records.router)
app.include_router(api_planning.router)
app.include_router(api_admin.router)


@app.get("/")
def index():
    return FileResponse(ROOT / "web" / "index.html")
