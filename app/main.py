"""Initialize storage and assemble the API controllers."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .controllers import admin, auth, collection, planning, records
from .config import ROOT
from .repositories.database import init_db
from .repositories.seed import seed_demo, seed_permissions


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    seed_demo()
    seed_permissions()
    (ROOT / "data" / "uploads").mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(title="Hồ sơ phát triển Đảng — Nhóm 8", lifespan=lifespan)
app.mount("/assets", StaticFiles(directory=ROOT / "web"), name="assets")
app.include_router(auth.router)
app.include_router(records.router)
app.include_router(collection.router)
app.include_router(planning.router)
app.include_router(admin.router)


@app.get("/")
def index():
    return FileResponse(ROOT / "web" / "index.html")
