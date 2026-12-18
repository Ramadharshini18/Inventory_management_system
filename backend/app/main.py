from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import init_db_and_seed
from app.modules import (
    auth_module,
    available_stock_module,
    dashboard_module,
    low_stock_module,
    statistics_module,
    update_panel_module,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db_and_seed()
    yield


app = FastAPI(
    title="Stock Management System",
    description="Modular Inventory Management API with Cloud MySQL support",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_module.router)
app.include_router(available_stock_module.router)
app.include_router(low_stock_module.router)
app.include_router(statistics_module.router)
app.include_router(dashboard_module.router)
app.include_router(update_panel_module.router)


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "db_backend": settings.active_db_backend,
        "modules": [
            "login",
            "available_stock",
            "low_stock",
            "selling_statistics",
            "dashboard",
            "update_panel",
        ],
    }
