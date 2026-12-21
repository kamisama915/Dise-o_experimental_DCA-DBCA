from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def ahora() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Usuario(Base):
    __tablename__ = "usuarios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    rol: Mapped[str] = mapped_column(String(20), default="usuario")
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime, default=ahora)

    analisis: Mapped[list["Analisis"]] = relationship(
        back_populates="usuario", cascade="all, delete-orphan"
    )


class Analisis(Base):
    __tablename__ = "analisis"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), index=True)
    tipo: Mapped[str] = mapped_column(String(10))  # "DCA" o "DBCA"
    parametros: Mapped[dict] = mapped_column(JSON)   # datos enviados
    resultados: Mapped[dict] = mapped_column(JSON)   # resultados calculados
    fecha_ejecucion: Mapped[datetime] = mapped_column(DateTime, default=ahora)

    usuario: Mapped[Usuario] = relationship(back_populates="analisis")