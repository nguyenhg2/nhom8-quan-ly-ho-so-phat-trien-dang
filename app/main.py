from __future__ import annotations

from contextlib import asynccontextmanager

import pyodbc
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .controllers import admin, auth, catalog, planning
from .config import ROOT
from .repositories.database import init_db
from .repositories.seed import seed_demo


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    seed_demo()
    yield


app = FastAPI(title="Hồ sơ phát triển Đảng — Nhóm 8", lifespan=lifespan)
app.mount("/assets", StaticFiles(directory=ROOT / "web"), name="assets")
app.include_router(auth.router)
app.include_router(catalog.router)
app.include_router(planning.router)
app.include_router(admin.router)


@app.get("/")
def index():
    return FileResponse(ROOT / "web" / "index.html")


@app.exception_handler(pyodbc.IntegrityError)
async def invalid_database_input(_: Request, error: pyodbc.IntegrityError):
    duplicate = any(code in str(error) for code in ("2601", "2627"))
    return JSONResponse(
        status_code=409 if duplicate else 400,
        content={
            "detail": (
                "Dữ liệu đã tồn tại; hãy tải lại và kiểm tra bản ghi"
                if duplicate
                else "Dữ liệu vi phạm ràng buộc hoặc đang được sử dụng; hãy kiểm tra lại"
            )
        },
    )


@app.exception_handler(pyodbc.DataError)
async def invalid_database_type(_: Request, __: pyodbc.DataError):
    return JSONResponse(
        status_code=400,
        content={
            "detail": "Dữ liệu vượt giới hạn cho phép; hãy kiểm tra độ dài, ngày và số nhập vào"
        },
    )
