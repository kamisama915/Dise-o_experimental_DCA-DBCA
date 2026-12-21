from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import ALGORITHM, SECRET_KEY, TOKEN_MINUTOS
from .database import get_db
from .models import Usuario

ROL_ADMIN = "administrador"
ROL_USUARIO = "usuario"

# Indica a Swagger dónde está el login; habilita el botón "Authorize"
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/login", auto_error=False)
_BEARER = {"WWW-Authenticate": "Bearer"}


def hash_password(password: str) -> str:
    # bcrypt solo admite 72 bytes
    return bcrypt.hashpw(password.encode()[:72], bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode()[:72], hashed.encode())
    except ValueError:  # hash con formato inválido
        return False


def crear_token(usuario: Usuario) -> str:
    expira = datetime.now(timezone.utc) + timedelta(minutes=TOKEN_MINUTOS)
    payload = {"sub": str(usuario.id), "rol": usuario.rol, "exp": expira}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(
    token: str | None = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> Usuario:
    """Dependencia: exige un token válido y devuelve el usuario."""
    if not token:
        raise HTTPException(401, "Token ausente: inicie sesión para continuar", headers=_BEARER)
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload["sub"])
    except jwt.ExpiredSignatureError:
        raise HTTPException(401, "El token ha expirado", headers=_BEARER)
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(401, "Token inválido", headers=_BEARER)

    usuario = db.get(Usuario, user_id)
    if not usuario or not usuario.activo:
        raise HTTPException(401, "Usuario inexistente o inactivo", headers=_BEARER)
    return usuario


def require_roles(*roles: str):
    """Dependencia: además del token, exige que el rol esté permitido."""

    def dependencia(usuario: Usuario = Depends(get_current_user)) -> Usuario:
        if usuario.rol not in roles:
            raise HTTPException(403, "No tiene permisos para realizar esta acción")
        return usuario

    return dependencia