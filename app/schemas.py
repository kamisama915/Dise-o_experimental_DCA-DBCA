import math
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Tratamiento(BaseModel):
    nombre: str = Field(..., min_length=1, max_length=50)
    valores: list[float] = Field(..., min_length=1)

    @field_validator("valores")
    @classmethod
    def valores_finitos(cls, v):
        if any(not math.isfinite(x) for x in v):
            raise ValueError("Los valores deben ser números finitos (sin NaN ni infinito)")
        return v


class DCAEntrada(BaseModel):
    tratamientos: list[Tratamiento] = Field(..., min_length=2)
    alpha: float = Field(0.05, gt=0, le=0.25)

    @model_validator(mode="after")
    def validar_diseno(self):
        nombres = [t.nombre for t in self.tratamientos]
        if len(set(nombres)) != len(nombres):
            raise ValueError("Los nombres de los tratamientos deben ser únicos")

        if any(len(t.valores) < 2 for t in self.tratamientos):
            raise ValueError(
                "Cantidad insuficiente de observaciones: "
                "cada tratamiento requiere al menos 2 repeticiones"
            )
        return self


class DBCAEntrada(BaseModel):
    tratamientos: list[Tratamiento] = Field(..., min_length=2)
    bloques: list[str] | None = None  # nombres de bloques (opcional)
    alpha: float = Field(0.05, gt=0, le=0.25)

    @model_validator(mode="after")
    def validar_diseno(self):
        nombres = [t.nombre for t in self.tratamientos]
        if len(set(nombres)) != len(nombres):
            raise ValueError("Los nombres de los tratamientos deben ser únicos")

        largos = {len(t.valores) for t in self.tratamientos}
        if len(largos) != 1:
            raise ValueError(
                "DBCA requiere diseño completo: "
                "cada tratamiento debe tener una observación por bloque"
            )

        n_bloques = largos.pop()
        if n_bloques < 2:
            raise ValueError(
                "Cantidad insuficiente de observaciones: se requieren al menos 2 bloques"
            )

        if self.bloques is not None:
            if len(self.bloques) != n_bloques:
                raise ValueError(
                    "La cantidad de nombres de bloques debe coincidir "
                    "con las observaciones por tratamiento"
                )
            if len(set(self.bloques)) != len(self.bloques):
                raise ValueError("Los nombres de los bloques deben ser únicos")
        return self


# ---------- Usuarios ----------
class RegistroEntrada(BaseModel):
    username: str = Field(..., pattern=r"^[A-Za-z0-9_.-]{3,50}$",
                          description="3 a 50 caracteres: letras, números, _ . -")
    password: str = Field(..., min_length=8, max_length=72)


class UsuarioCrear(RegistroEntrada):
    rol: Literal["administrador", "usuario"] = "usuario"


class UsuarioActualizar(BaseModel):
    password: str | None = Field(None, min_length=8, max_length=72)
    rol: Literal["administrador", "usuario"] | None = None
    activo: bool | None = None


class UsuarioOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)  # permite leer desde un objeto SQLAlchemy

    id: int
    username: str
    rol: str
    activo: bool
    creado_en: datetime

class CambioClave(BaseModel):
    actual: str = Field(..., min_length=1, max_length=72)
    nueva: str = Field(..., min_length=8, max_length=72)    