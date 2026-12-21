import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from .estadistica import ErrorEstadistico

log = logging.getLogger("api")


def respuesta_error(status: int, mensaje: str, errores: list | None = None, headers: dict | None = None):
    """Construye la respuesta de error con la estructura uniforme del proyecto."""
    return JSONResponse(
        status_code=status,
        headers=headers,
        content={"estado": "error", "mensaje": mensaje, "errores": errores or []},
    )


def _detalle(e: dict) -> str:
    """Traduce al español los errores más comunes de Pydantic."""
    tipo = e["type"]
    ctx = e.get("ctx", {})
    if tipo == "missing":
        return "Campo obligatorio"
    if tipo in ("float_parsing", "int_parsing", "float_type", "int_type"):
        return "Debe ser un número válido"
    if tipo == "greater_than":
        return f"Debe ser mayor que {ctx.get('gt')}"
    if tipo == "less_than_equal":
        return f"Debe ser menor o igual que {ctx.get('le')}"
    if tipo == "too_short":
        return f"Debe contener al menos {ctx.get('min_length')} elemento(s) o carácter(es)"
    if tipo == "too_long":
        return f"Debe contener como máximo {ctx.get('max_length')} elemento(s) o carácter(es)"
    if tipo == "string_pattern_mismatch":
        return "Formato no permitido"
    if tipo == "value_error":
        return e["msg"].removeprefix("Value error, ")  # mensajes de tus validadores
    return e["msg"]


def registrar_manejadores(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def validacion(request: Request, exc: RequestValidationError):
        errores = []
        for e in exc.errors():
            if e["type"] == "json_invalid":
                errores.append({"campo": "cuerpo", "detalle": "El cuerpo de la solicitud no es un JSON válido"})
                continue
            campo = ".".join(str(x) for x in e["loc"] if x != "body") or "datos"
            errores.append({"campo": campo, "detalle": _detalle(e)})
        return respuesta_error(422, "Los datos enviados son incorrectos", errores)

    @app.exception_handler(StarletteHTTPException)
    async def http(request: Request, exc: StarletteHTTPException):
        campo = {401: "autenticacion", 403: "autorizacion"}.get(exc.status_code, "solicitud")
        return respuesta_error(
            exc.status_code, str(exc.detail), [{"campo": campo, "detalle": str(exc.detail)}], exc.headers
        )

    @app.exception_handler(ErrorEstadistico)
    async def estadistico(request: Request, exc: ErrorEstadistico):
        return respuesta_error(
            422, "Error durante el procesamiento estadístico", [{"campo": "datos", "detalle": str(exc)}]
        )

    @app.exception_handler(SQLAlchemyError)
    async def base_datos(request: Request, exc: SQLAlchemyError):
        log.exception("Error de base de datos")  # el detalle técnico queda solo en el servidor
        return respuesta_error(
            503, "Error de conexión con la base de datos",
            [{"campo": "base_de_datos", "detalle": "Servicio no disponible, intente más tarde"}],
        )

    @app.exception_handler(Exception)
    async def general(request: Request, exc: Exception):
        log.exception("Error no controlado")
        return respuesta_error(
            500, "Error interno del servidor",
            [{"campo": "servidor", "detalle": "Ocurrió un error inesperado"}],
        )