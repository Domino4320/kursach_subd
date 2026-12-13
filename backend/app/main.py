import asyncio
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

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

_FIELD_LABELS_RU = {
    "email": "Электронная почта",
    "new_email": "Новая электронная почта",
    "full_name": "Имя пользователя",
    "password": "Пароль",
    "current_password": "Текущий пароль",
    "new_password": "Новый пароль",
    "code": "Код подтверждения",
    "custom_note": "Заметка к товару",
    "target_price": "Целевая цена",
    "article": "Артикул",
    "url": "Ссылка на товар",
    "duration_days": "Срок подписки",
    "reason": "Причина / комментарий",
    "pvz_address": "Адрес ПВЗ",
}


def _translate_validation_error(err: dict) -> str:
    loc = err.get("loc") or []
    field_key = str(loc[-1]) if loc else ""
    label = _FIELD_LABELS_RU.get(field_key, field_key or "Поле")
    err_type = str(err.get("type") or "")
    ctx = err.get("ctx") or {}
    msg = str(err.get("msg") or "")

    if err_type == "missing":
        return f"Поле «{label}» обязательно для заполнения"
    if err_type == "string_too_short":
        return f"Поле «{label}» должно содержать минимум {ctx.get('min_length')} символов"
    if err_type == "string_too_long":
        return f"Поле «{label}» не должно превышать {ctx.get('max_length')} символов"
    if err_type == "greater_than_equal":
        return f"Значение поля «{label}» должно быть не меньше {ctx.get('ge')}"
    if err_type == "greater_than":
        return f"Значение поля «{label}» должно быть больше {ctx.get('gt')}"
    if err_type == "less_than_equal":
        return f"Значение поля «{label}» должно быть не больше {ctx.get('le')}"
    if err_type in ("int_parsing", "float_parsing", "decimal_parsing"):
        return f"Поле «{label}» должно содержать корректное число"
    if err_type == "string_pattern_mismatch":
        return f"Некорректный формат поля «{label}»"
    if "email" in err_type or "value_error.email" in err_type or "valid email" in msg.lower():
        return "Некорректный формат электронной почты"
    if msg.startswith("Value error, "):
        return msg.replace("Value error, ", "", 1)
    return msg or f"Некорректное значение поля «{label}»"


@app.exception_handler(RequestValidationError)
async def russian_validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    messages = [_translate_validation_error(err) for err in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": "; ".join(messages)})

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
