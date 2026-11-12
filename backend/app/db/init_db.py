from datetime import datetime, timezone
import logging
import subprocess
from pathlib import Path

from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Category, Marketplace, Role, User
from app.db.session import AsyncSessionLocal

logger = logging.getLogger(__name__)
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def run_alembic_migrations() -> None:
    """
    Запускает миграции Alembic (alembic upgrade head) при старте приложения.
    """
    backend_dir = Path(__file__).resolve().parents[2]
    try:
        subprocess.run(
            ["alembic", "upgrade", "head"],
            cwd=str(backend_dir),
            check=True,
        )
        logger.info("Alembic migrations applied successfully (head).")
    except Exception as exc:
        logger.warning(f"Alembic CLI subprocess warning: {exc}")


async def init_database_and_seed() -> None:
    """
    Накатывает миграции Alembic и гарантирует наличие базовых справочников (роли, маркетплейсы)
    и системных учетных записей через модели SQLAlchemy 2.0 (без каких-либо фейковых/mock товаров).
    """
    run_alembic_migrations()

    async with AsyncSessionLocal() as db:
        await _ensure_reference_data_and_accounts(db)


async def _ensure_reference_data_and_accounts(db: AsyncSession) -> None:
    # 1. Справочник ролей через ORM
    roles_spec = [
        ("guest", "Гость", 0, False, False, False, False, 0.00),
        ("free", "Базовый (Free)", 5, False, False, False, False, 0.00),
        ("premium", "Премиум (PRO)", 100, True, True, True, True, 490.00),
        ("admin", "Администратор", 999, True, True, True, True, 0.00),
    ]
    roles_by_code: dict[str, Role] = {}
    for code, name, limit, ai, fc, alt, exp, price in roles_spec:
        res = await db.execute(select(Role).where(Role.code == code))
        role = res.scalar_one_or_none()
        if not role:
            role = Role(
                code=code,
                name=name,
                max_tracked_products=limit,
                can_use_ai=ai,
                can_use_forecast=fc,
                can_find_alternatives=alt,
                can_export=exp,
                monthly_price=price,
            )
            db.add(role)
            await db.flush()
        roles_by_code[code] = role

    # 2. Справочник маркетплейсов через ORM
    mp_spec = [
        ("wb", "Wildberries", "https://www.wildberries.ru", 30, 35),
        ("ozon", "Ozon", "https://www.ozon.ru", 45, 25),
    ]
    for code, name, url, interval, rate in mp_spec:
        res = await db.execute(select(Marketplace).where(Marketplace.code == code))
        mp = res.scalar_one_or_none()
        if not mp:
            mp = Marketplace(
                code=code,
                name=name,
                base_url=url,
                scrape_interval_minutes=interval,
                rate_limit_per_min=rate,
                is_active=True,
            )
            db.add(mp)
            await db.flush()

    # 3. Базовые учетные записи (Администратор, PRO и Free) без мок-товаров
    now = datetime.now(timezone.utc)
    default_users = [
        ("admin@pulseprice.ru", "Алексей Громов", "Admin123!", "admin"),
        ("pro@pulseprice.ru", "Дмитрий Волков", "Premium123!", "premium"),
        ("free@pulseprice.ru", "Екатерина Смирнова", "User123!", "free"),
    ]
    for email, full_name, raw_pwd, role_code in default_users:
        res = await db.execute(select(User).where(User.email == email))
        user = res.scalar_one_or_none()
        if not user:
            user = User(
                email=email,
                full_name=full_name,
                password_hash=pwd_context.hash(raw_pwd),
                role_id=roles_by_code[role_code].id,
                is_email_verified=True,
                email_verified_at=now,
            )
            db.add(user)
        else:
            user.is_email_verified = True
            if not user.email_verified_at:
                user.email_verified_at = now

    await db.commit()
