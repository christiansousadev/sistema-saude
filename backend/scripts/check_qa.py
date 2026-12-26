"""Verifica FKs reais e cotas de dois consumidores com o mesmo Redis de teste."""
from uuid import uuid4

from limits import parse
from limits.storage import storage_from_string
from limits.strategies import FixedWindowRateLimiter
from sqlalchemy import delete, select
from sqlalchemy.engine import make_url

from app.config import settings
from app.db.models import User, WaterEvent
from app.db.session import SessionLocal


def run():
    if make_url(settings.DATABASE_URL).database != "saude_qa" or settings.APP_ENV == "production":
        raise SystemExit("Exclusivo para o banco sintético saude_qa")
    with SessionLocal() as db:
        from datetime import date
        user = User(name="QA", hashed_password="disabled", email=f"{uuid4()}@example.org")
        db.add(user)
        db.flush()
        uid = user.id
        event = str(uuid4())
        db.add(WaterEvent(user_id=uid, request_id=event, day=date.today(), amount=250))
        db.flush()
        db.execute(delete(User).where(User.id == uid))
        assert not db.scalar(select(WaterEvent).where(WaterEvent.user_id == uid))
        db.rollback()
    print("Exclusão em cascata verificada no PostgreSQL")
    if settings.RATE_LIMIT_STORAGE_URI == "memory://":
        raise SystemExit("Exige o Redis descartável do Compose de QA")
    key = "qa-" + str(uuid4())
    quota = parse("2/minute")
    a, b = [FixedWindowRateLimiter(storage_from_string(settings.RATE_LIMIT_STORAGE_URI)) for _ in range(2)]
    assert a.hit(quota, key) and b.hit(quota, key) and not a.hit(quota, key)
    print("Cota compartilhada verificada no Redis")


if __name__ == "__main__":
    run()
