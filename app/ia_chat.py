"""POST /ia/conversar: preguntas al asistente sobre los resultados de un análisis guardado."""
import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import ia  # si su módulo de Gemini tiene otro nombre o ruta, cambie solo esta línea
from .database import get_db
from .models import Analisis, Usuario
from .security import ROL_ADMIN, get_current_user

router = APIRouter(prefix="/ia", tags=["Inteligencia Artificial"])

LIMITE, VENTANA = 15, 3600  # consultas por usuario y hora: protege la cuota y el costo de la clave
_usos: dict[int, deque] = defaultdict(deque)


def _limitar(usuario_id: int) -> None:
    ahora, cola = time.time(), _usos[usuario_id]
    while cola and ahora - cola[0] > VENTANA:
        cola.popleft()
    if len(cola) >= LIMITE:
        raise HTTPException(429, f"Alcanzó el límite de {LIMITE} consultas de IA por hora. Intente más tarde.")
    cola.append(ahora)


class Mensaje(BaseModel):
    rol: str = Field(..., pattern="^(usuario|asistente)$")
    contenido: str = Field(..., max_length=3000)


class ConsultaIA(BaseModel):
    analisis_id: int
    pregunta: str = Field(..., min_length=1, max_length=2000)
    historial: list[Mensaje] = Field(default_factory=list, max_length=10)


@router.post("/conversar", summary="Preguntar al asistente sobre los resultados de un análisis guardado")
def conversar(datos: ConsultaIA, usuario: Usuario = Depends(get_current_user), db: Session = Depends(get_db)):
    a = db.get(Analisis, datos.analisis_id)
    if not a or (usuario.rol != ROL_ADMIN and a.usuario_id != usuario.id):
        raise HTTPException(404, "El análisis solicitado no existe")
    _limitar(usuario.id)
    contexto = {"tipo": a.tipo, "parametros": a.parametros, "resultados": a.resultados}  # siempre desde la base de datos
    try:
        respuesta = ia.conversar_resultados(datos.pregunta, contexto, [m.model_dump() for m in datos.historial])
    except ia.ErrorIA as e:
        if "GEMINI_API_KEY" in str(e):
            raise HTTPException(503, "El asistente de IA no está configurado en el servidor")
        raise HTTPException(502, str(e))
    return {"estado": "success", "mensaje": "Respuesta generada", "resultados": {"respuesta": respuesta}}