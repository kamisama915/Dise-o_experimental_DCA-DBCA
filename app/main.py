
from contextlib import asynccontextmanager
from pathlib import Path
import logging
from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from pydantic import ValidationError
from .ia_chat import router as ia_chat_router

from .archivos import ErrorArchivo, leer_tabla
from .documentos import ErrorDocumento, extraer_contenido
from .ia import ErrorIA, analizar_documento
from . import config
from .database import Base, SessionLocal, engine, get_db
from .errores import registrar_manejadores
from .estadistica import dbca, dca
from .exportar import generar_excel
from .models import Analisis, Usuario
from .schemas import (
    CambioClave,
    DBCAEntrada,
    DCAEntrada,
    RegistroEntrada,
    UsuarioActualizar,
    UsuarioCrear,
    UsuarioOut,
)
from .security import (
    ROL_ADMIN,
    ROL_USUARIO,
    crear_token,
    get_current_user,
    hash_password,
    require_roles,
    verify_password,
)
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent


# ===================== Usuarios iniciales =====================

def sembrar_usuarios():
    """Crea el administrador y el usuario de prueba si no existen."""
    with SessionLocal() as db:
        iniciales = [
            (config.ADMIN_USERNAME, config.ADMIN_PASSWORD, ROL_ADMIN),
            (config.DEMO_USERNAME, config.DEMO_PASSWORD, ROL_USUARIO),
        ]

        for nombre, clave, rol in iniciales:
            if nombre and clave and not db.scalar(
                select(Usuario).where(Usuario.username == nombre)
            ):
                db.add(
                    Usuario(
                        username=nombre,
                        password_hash=hash_password(clave),
                        rol=rol,
                    )
                )

        db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    sembrar_usuarios()
    yield


app = FastAPI(
    title="API de Diseño Experimental: DCA y DBCA",
    lifespan=lifespan,
)

registrar_manejadores(app)
app.include_router(ia_chat_router)

def usuario_out(u: Usuario) -> dict:
    return UsuarioOut.model_validate(u).model_dump()


# ===================== Interfaz web =====================

@app.get("/", include_in_schema=False)
def interfaz():
    return FileResponse(BASE_DIR / "static" / "index.html")


# ===================== Sistema =====================

@app.get("/salud", tags=["Sistema"])
def salud():
    return {
        "estado": "success",
        "mensaje": "API operativa",
    }


# ===================== Autenticación =====================

@app.post(
    "/login",
    tags=["Autenticación"],
    summary="Iniciar sesión (devuelve JWT)",
)
def login(
    form: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    u = db.scalar(
        select(Usuario).where(Usuario.username == form.username)
    )

    if not u or not u.activo or not verify_password(
        form.password, u.password_hash
    ):
        raise HTTPException(
            401,
            "Credenciales incorrectas",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = crear_token(u)

    return {
        "estado": "success",
        "mensaje": "Inicio de sesión correcto",
        "resultados": {
            "access_token": token,
            "token_type": "bearer",
            "usuario": usuario_out(u),
        },
        "access_token": token,
        "token_type": "bearer",
    }


@app.post(
    "/registro",
    status_code=201,
    tags=["Autenticación"],
    summary="Registrar usuario (rol usuario)",
)
def registro(datos: RegistroEntrada, db: Session = Depends(get_db)):
    if db.scalar(
        select(Usuario).where(Usuario.username == datos.username)
    ):
        raise HTTPException(409, "El nombre de usuario ya existe")

    u = Usuario(
        username=datos.username,
        password_hash=hash_password(datos.password),
        rol=ROL_USUARIO,
    )

    db.add(u)
    db.commit()
    db.refresh(u)

    return {
        "estado": "success",
        "mensaje": "Usuario registrado correctamente",
        "resultados": usuario_out(u),
    }


@app.get("/me", tags=["Autenticación"])
def me(usuario: Usuario = Depends(get_current_user)):
    return {
        "estado": "success",
        "mensaje": "Usuario autenticado",
        "resultados": usuario_out(usuario),
    }


# ===================== Usuarios =====================

def buscar_usuario(db: Session, user_id: int) -> Usuario:
    u = db.get(Usuario, user_id)

    if not u:
        raise HTTPException(404, "El usuario solicitado no existe")

    return u


@app.get(
    "/usuarios",
    tags=["Usuarios (administrador)"],
)
def listar_usuarios(
    db: Session = Depends(get_db),
    _: Usuario = Depends(require_roles(ROL_ADMIN)),
):
    usuarios = db.scalars(
        select(Usuario).order_by(Usuario.id)
    ).all()

    return {
        "estado": "success",
        "mensaje": "Usuarios consultados",
        "resultados": [usuario_out(u) for u in usuarios],
    }


@app.post(
    "/usuarios",
    status_code=201,
    tags=["Usuarios (administrador)"],
)
def crear_usuario(
    datos: UsuarioCrear,
    db: Session = Depends(get_db),
    _: Usuario = Depends(require_roles(ROL_ADMIN)),
):
    if db.scalar(
        select(Usuario).where(Usuario.username == datos.username)
    ):
        raise HTTPException(409, "El nombre de usuario ya existe")

    u = Usuario(
        username=datos.username,
        password_hash=hash_password(datos.password),
        rol=datos.rol,
    )

    db.add(u)
    db.commit()
    db.refresh(u)

    return {
        "estado": "success",
        "mensaje": "Usuario creado correctamente",
        "resultados": usuario_out(u),
    }


@app.put(
    "/usuarios/{user_id}",
    tags=["Usuarios (administrador)"],
)
def actualizar_usuario(
    user_id: int,
    datos: UsuarioActualizar,
    db: Session = Depends(get_db),
    admin: Usuario = Depends(require_roles(ROL_ADMIN)),
):
    u = buscar_usuario(db, user_id)

    if u.id == admin.id and (
        datos.activo is False
        or (datos.rol and datos.rol != ROL_ADMIN)
    ):
        raise HTTPException(
            400,
            "No puede desactivarse ni quitarse el rol de administrador a sí mismo",
        )

    if datos.password:
        u.password_hash = hash_password(datos.password)

    if datos.rol:
        u.rol = datos.rol

    if datos.activo is not None:
        u.activo = datos.activo

    db.commit()
    db.refresh(u)

    return {
        "estado": "success",
        "mensaje": "Usuario actualizado correctamente",
        "resultados": usuario_out(u),
    }


@app.delete(
    "/usuarios/{user_id}",
    tags=["Usuarios (administrador)"],
)
def eliminar_usuario(
    user_id: int,
    db: Session = Depends(get_db),
    admin: Usuario = Depends(require_roles(ROL_ADMIN)),
):
    u = buscar_usuario(db, user_id)

    if u.id == admin.id:
        raise HTTPException(400, "No puede eliminar su propia cuenta")

    db.delete(u)
    db.commit()

    return {
        "estado": "success",
        "mensaje": "Usuario eliminado correctamente",
    }


# ===================== Análisis =====================

def guardar_analisis(
    db: Session,
    usuario: Usuario,
    tipo: str,
    parametros: dict,
    resultados: dict,
) -> Analisis:
    a = Analisis(
        usuario_id=usuario.id,
        tipo=tipo,
        parametros=parametros,
        resultados=resultados,
    )

    db.add(a)
    db.commit()
    db.refresh(a)

    return a


def buscar_analisis(
    db: Session,
    usuario: Usuario,
    analisis_id: int,
) -> Analisis:
    a = db.get(Analisis, analisis_id)

    if not a or (
        usuario.rol != ROL_ADMIN
        and a.usuario_id != usuario.id
    ):
        raise HTTPException(404, "El análisis solicitado no existe")

    return a


@app.post(
    "/analisis/dca",
    status_code=201,
    tags=["Análisis"],
)
def ejecutar_dca(
    datos: DCAEntrada,
    usuario: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    grupos = {
        t.nombre: t.valores
        for t in datos.tratamientos
    }

    resultado = dca(grupos)
    resultado["significativo"] = bool(
        resultado["p_valor"] < datos.alpha
    )

    a = guardar_analisis(
        db,
        usuario,
        "DCA",
        datos.model_dump(),
        resultado,
    )

    return {
        "estado": "success",
        "mensaje": "Análisis DCA realizado correctamente",
        "resultados": {
            "id_analisis": a.id,
            "fecha_ejecucion": a.fecha_ejecucion,
            **resultado,
        },
    }


@app.post(
    "/analisis/dbca",
    status_code=201,
    tags=["Análisis"],
)
def ejecutar_dbca(
    datos: DBCAEntrada,
    usuario: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    grupos = {
        t.nombre: t.valores
        for t in datos.tratamientos
    }

    resultado = dbca(grupos)

    resultado["significativo"] = bool(
        resultado["p_valor_tratamientos"] < datos.alpha
    )

    resultado["bloques_significativos"] = bool(
        resultado["p_valor_bloques"] < datos.alpha
    )

    a = guardar_analisis(
        db,
        usuario,
        "DBCA",
        datos.model_dump(),
        resultado,
    )

    return {
        "estado": "success",
        "mensaje": "Análisis DBCA realizado correctamente",
        "resultados": {
            "id_analisis": a.id,
            "fecha_ejecucion": a.fecha_ejecucion,
            **resultado,
        },
    }


@app.get(
    "/analisis",
    tags=["Análisis"],
    summary="Historial de análisis",
)
def listar_analisis(
    usuario: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    consulta = select(Analisis).order_by(Analisis.id.desc())

    if usuario.rol != ROL_ADMIN:
        consulta = consulta.where(
            Analisis.usuario_id == usuario.id
        )

    items = []

    for a in db.scalars(consulta).all():
        r = a.resultados

        items.append({
            "id": a.id,
            "tipo": a.tipo,
            "usuario": a.usuario.username,
            "fecha_ejecucion": a.fecha_ejecucion,
            "p_valor": r.get(
                "p_valor",
                r.get("p_valor_tratamientos"),
            ),
            "significativo": r.get("significativo"),
        })

    return {
        "estado": "success",
        "mensaje": "Historial consultado",
        "resultados": items,
    }


@app.get(
    "/analisis/{analisis_id}",
    tags=["Análisis"],
)
def detalle_analisis(
    analisis_id: int,
    usuario: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    a = buscar_analisis(db, usuario, analisis_id)

    return {
        "estado": "success",
        "mensaje": "Análisis consultado",
        "resultados": {
            "id": a.id,
            "tipo": a.tipo,
            "usuario": a.usuario.username,
            "fecha_ejecucion": a.fecha_ejecucion,
            "parametros": a.parametros,
            "resultados": a.resultados,
        },
    }


@app.get(
    "/analisis/{analisis_id}/excel",
    tags=["Análisis"],
    summary="Descargar el análisis en Excel",
)
def descargar_excel(
    analisis_id: int,
    usuario: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    a = buscar_analisis(db, usuario, analisis_id)

    return StreamingResponse(
        generar_excel(a),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition":
                f'attachment; filename="analisis_{a.tipo}_{a.id}.xlsx"'
        },
    )


@app.delete(
    "/analisis/{analisis_id}",
    tags=["Análisis"],
)
def eliminar_analisis(
    analisis_id: int,
    usuario: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db.delete(
        buscar_analisis(db, usuario, analisis_id)
    )
    db.commit()

    return {
        "estado": "success",
        "mensaje": "Análisis eliminado correctamente",
    }


# ===================== Contraseña =====================

@app.put(
    "/me/password",
    tags=["Autenticación"],
    summary="Cambiar mi contraseña",
)
def cambiar_clave(
    datos: CambioClave,
    usuario: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(
        datos.actual,
        usuario.password_hash,
    ):
        raise HTTPException(
            400,
            "La contraseña actual es incorrecta",
        )

    usuario.password_hash = hash_password(datos.nueva)
    db.commit()

    return {
        "estado": "success",
        "mensaje": "Contraseña actualizada correctamente",
    }


# ===================== Estadísticas administrativas =====================

@app.get(
    "/estadisticas",
    tags=["Usuarios (administrador)"],
    summary="Resumen general del sistema",
)
def estadisticas(
    db: Session = Depends(get_db),
    _: Usuario = Depends(require_roles(ROL_ADMIN)),
):
    por_tipo = dict(
        db.execute(
            select(
                Analisis.tipo,
                func.count(Analisis.id),
            ).group_by(Analisis.tipo)
        ).all()
    )

    top = db.execute(
        select(
            Usuario.username,
            func.count(Analisis.id),
        )
        .join(
            Analisis,
            Analisis.usuario_id == Usuario.id,
        )
        .group_by(Usuario.username)
        .order_by(func.count(Analisis.id).desc())
        .limit(5)
    ).all()

    return {
        "estado": "success",
        "mensaje": "Estadísticas consultadas",
        "resultados": {
            "usuarios": db.scalar(
                select(func.count(Usuario.id))
            ),
            "usuarios_activos": db.scalar(
                select(func.count(Usuario.id)).where(
                    Usuario.activo.is_(True)
                )
            ),
            "analisis": sum(por_tipo.values()),
            "por_tipo": por_tipo,
            "por_usuario": [
                {"usuario": u, "analisis": n}
                for u, n in top
            ],
        },
    }


# ===================== Lectura de archivos tabulares =====================

@app.post(
    "/archivos/leer",
    tags=["Análisis"],
    summary="Leer un archivo XLSX, CSV o TXT",
)
async def leer_archivo(
    archivo: UploadFile = File(...),
    usuario: Usuario = Depends(get_current_user),
):
    contenido = await archivo.read(1024 * 1024 + 1)

    if len(contenido) > 1024 * 1024:
        raise HTTPException(
            413,
            "El archivo supera el máximo de 1 MB",
        )

    try:
        datos = leer_tabla(
            archivo.filename or "",
            contenido,
        )
    except ErrorArchivo as e:
        raise HTTPException(422, str(e))

    return {
        "estado": "success",
        "mensaje": "Archivo leído correctamente",
        "resultados": datos,
    }


# ===================== Preparación de datos documentales =====================

def preparar_datos_documento(datos: dict) -> dict:
    """
    Convierte los datos extraídos por Gemini en una entrada
    compatible con los esquemas estadísticos DCA y DBCA.
    """

    diseno = str(
        datos.get("diseno_sugerido") or ""
    ).upper()

    tratamientos_ia = datos.get("tratamientos") or []

    if not tratamientos_ia:
        raise ValueError(
            "No se identificaron tratamientos en el documento."
        )

    tratamientos = []

    # Preparar los datos para DCA
    if "DBCA" not in diseno and "DCA" in diseno:

        for tratamiento in tratamientos_ia:
            if not isinstance(tratamiento, dict):
                raise ValueError(
                    "Se encontró un tratamiento con formato inválido."
                )

            observaciones = (
                tratamiento.get("observaciones") or []
            )

            valores = []

            for observacion in observaciones:
                if (
                    not isinstance(observacion, dict)
                    or "valor" not in observacion
                ):
                    raise ValueError(
                        "Falta el valor de una observación "
                        f"en el tratamiento {tratamiento.get('nombre')}."
                    )

                valores.append(observacion["valor"])

            tratamientos.append({
                "nombre": tratamiento.get("nombre"),
                "valores": valores,
            })

        entrada = DCAEntrada.model_validate({
            "tratamientos": tratamientos,
            "alpha": 0.05,
        })

        return {
            "diseno": "DCA",
            "entrada": entrada.model_dump(),
        }

    # Preparar los datos para DBCA
    elif "DBCA" in diseno:

        bloques = datos.get("bloques") or []

        primera = (
            tratamientos_ia[0].get("observaciones") or []
        )

        if not bloques and primera:
            bloques = [
                observacion.get("bloque")
                for observacion in primera
                if isinstance(observacion, dict)
            ]

        if not bloques or any(
            not isinstance(b, str) or not b.strip()
            for b in bloques
        ):
            raise ValueError(
                "No se pudieron identificar correctamente "
                "los bloques del DBCA."
            )

        if len(set(bloques)) != len(bloques):
            raise ValueError(
                "La lista de bloques contiene nombres repetidos."
            )

        for tratamiento in tratamientos_ia:
            if not isinstance(tratamiento, dict):
                raise ValueError(
                    "Se encontró un tratamiento con formato inválido."
                )

            observaciones = (
                tratamiento.get("observaciones") or []
            )

            valores_por_bloque = {}

            for observacion in observaciones:
                if not isinstance(observacion, dict):
                    raise ValueError(
                        "Una observación tiene un formato inválido."
                    )

                bloque = observacion.get("bloque")

                if not bloque:
                    raise ValueError(
                        "Falta identificar un bloque en el tratamiento "
                        f"{tratamiento.get('nombre')}."
                    )

                if bloque in valores_por_bloque:
                    raise ValueError(
                        f"El bloque {bloque} está repetido en "
                        f"el tratamiento {tratamiento.get('nombre')}."
                    )

                if "valor" not in observacion:
                    raise ValueError(
                        f"Falta el valor de una observación del bloque "
                        f"{bloque}."
                    )

                valores_por_bloque[bloque] = observacion["valor"]

            if set(valores_por_bloque) != set(bloques):
                raise ValueError(
                    "Los bloques del tratamiento "
                    f"{tratamiento.get('nombre')} no coinciden."
                )

            tratamientos.append({
                "nombre": tratamiento.get("nombre"),
                "valores": [
                    valores_por_bloque[bloque]
                    for bloque in bloques
                ],
            })

        entrada = DBCAEntrada.model_validate({
            "tratamientos": tratamientos,
            "bloques": bloques,
            "alpha": 0.05,
        })

        return {
            "diseno": "DBCA",
            "entrada": entrada.model_dump(),
        }

    raise ValueError(
        "Gemini no pudo identificar si el diseño corresponde "
        "a DCA o DBCA."
    )


# ===================== Inteligencia Artificial documental =====================


@app.post(
    "/documentos/analizar",
    tags=["Inteligencia Artificial"],
    summary="Extraer y validar datos experimentales de un documento",
)
def analizar_documento_api(
    archivo: UploadFile = File(...),
    usuario: Usuario = Depends(get_current_user),
):
    nombre = archivo.filename or ""
    extension = Path(nombre).suffix.lower()

    if extension not in (".pdf", ".docx"):
        raise HTTPException(
            status_code=415,
            detail="Formato no permitido. Sube un archivo PDF o DOCX.",
        )

    contenido = archivo.file.read(10 * 1024 * 1024 + 1)

    if len(contenido) > 10 * 1024 * 1024:
        raise HTTPException(
            status_code=413,
            detail="El documento supera el límite de 10 MB.",
        )

    if not contenido:
        raise HTTPException(
            status_code=422,
            detail="El documento está vacío.",
        )

    # Extraer texto del documento
    try:
        texto = extraer_contenido(nombre, contenido)
    except ErrorDocumento as e:
        raise HTTPException(
            status_code=422,
            detail=str(e),
        ) from e

    # Analizar el contenido mediante Groq
    try:
        extraccion = analizar_documento(texto)

    except ErrorIA as e:
        raise HTTPException(
            status_code=503,
            detail=str(e),
        ) from e

    except Exception as e:
        logger.exception("Error inesperado al analizar documento")
        raise HTTPException(
            status_code=502,
            detail="Ocurrió un error al procesar el documento con IA.",
        ) from e

    # Validar la información extraída
    try:
        preparado = preparar_datos_documento(extraccion)

        return {
            "estado": "success",
            "mensaje": "Documento procesado y datos validados correctamente.",
            "resultados": {
                "extraccion": extraccion,
                "validacion": {
                    "valido": True,
                    "diseno": preparado["diseno"],
                },
                "entrada_sugerida": preparado["entrada"],
                "requiere_confirmacion": True,
            },
        }

    except (ValueError, ValidationError) as e:
        errores = (
            e.errors()
            if isinstance(e, ValidationError)
            else [str(e)]
        )

        return {
            "estado": "success",
            "mensaje": "Documento leído, pero requiere revisión de los datos.",
            "resultados": {
                "extraccion": extraccion,
                "validacion": {
                    "valido": False,
                    "errores": errores,
                },
                "entrada_sugerida": None,
                "requiere_confirmacion": True,
            },
        }

# ===================== Archivos estáticos =====================

app.mount(
    "/static",
    StaticFiles(directory=BASE_DIR / "static"),
    name="static",
)
