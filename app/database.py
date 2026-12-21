from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import DATABASE_URL

if DATABASE_URL.startswith("sqlite"):
    # SQLite necesita este argumento para usarse con varios hilos (FastAPI)
    _opciones = {"connect_args": {"check_same_thread": False}}
else:
    # Para MySQL: verifica que la conexión siga viva antes de usarla
    _opciones = {"pool_pre_ping": True, "pool_recycle": 280}

engine = create_engine(DATABASE_URL, **_opciones)
SessionLocal = sessionmaker(bind=engine, autoflush=False)


class Base(DeclarativeBase):
    pass


def get_db():
    """Entrega una sesión por petición y la cierra al terminar."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()