import os

from dotenv import load_dotenv

load_dotenv()  # lee las variables del archivo .env


def _requerida(nombre: str) -> str:
    valor = os.getenv(nombre)
    if not valor:
        raise RuntimeError(f"Falta la variable de entorno {nombre} en el archivo .env")
    return valor


DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./diseno.db")
SECRET_KEY = _requerida("SECRET_KEY")
ALGORITHM = "HS256"
TOKEN_MINUTOS = int(os.getenv("TOKEN_MINUTOS", "60"))

ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = _requerida("ADMIN_PASSWORD")
DEMO_USERNAME = os.getenv("DEMO_USERNAME")
DEMO_PASSWORD = os.getenv("DEMO_PASSWORD")