import asyncio
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import admin, analytics, auth, payments, products
from app.core.config import settings
from app.db.init_db import init_database_and_seed
from app.services.wb_internal.pvz_service import ensure_pvz_directory_loaded

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("pulseprice_api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initializing PulsePrice PostgreSQL schema, PL/pgSQL objects, and seed data...")
    await init_database_and_seed()
    asyncio.create_task(ensure_pvz_directory_loaded())
    yield
    logger.info("Shutting down PulsePrice API...")


app = FastAPI(
    title=settings.APP_NAME,
    version="2.0.0",
    description=(
        "Аналитическая система отслеживания цен Wildberries "
        "с серверной логикой PostgreSQL (15 таблиц, 5 триггеров, 4 функции, 3 процедуры, 4 представления), "
        "антибот-скрапером, очередями Celery и ИИ-анализом отзывов без VPN."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api/v1")
app.include_router(products.router, prefix="/api/v1")
app.include_router(analytics.router, prefix="/api/v1")
app.include_router(payments.router, prefix="/api/v1")
app.include_router(admin.router, prefix="/api/v1")


@app.get("/api/v1/health", tags=["Health"])
async def health_check() -> dict:
    return {
        "status": "ok",
        "service": "PulsePrice Backend API",
        "database_objects": {
            "tables": 15,
            "triggers": 5,
            "functions": 4,
            "procedures": 3,
            "views": 4,
        },
    }
