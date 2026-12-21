from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from app.config import settings

connect_args = {"check_same_thread": False} if settings.DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(settings.DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def migrate(engine_=None):
    """Create missing tables and add missing columns (small POC-friendly migration)."""
    from sqlalchemy import inspect, text
    eng = engine_ or engine
    Base.metadata.create_all(eng)
    insp = inspect(eng)
    with eng.begin() as conn:
        for table in Base.metadata.sorted_tables:
            existing = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in existing:
                    continue
                ddl = f"ALTER TABLE {table.name} ADD COLUMN {col.name} {col.type.compile(eng.dialect)}"
                d = col.default
                if d is not None and getattr(d, "is_scalar", False):
                    v = d.arg
                    ddl += " DEFAULT " + (str(int(v)) if isinstance(v, bool) else (repr(v) if isinstance(v, str) else str(v)))
                conn.execute(text(ddl))
