
from io import BytesIO
from pathlib import Path

import pymupdf
from docx import Document


MAX_TAMANO = 10 * 1024 * 1024  # 10 MB
MAX_PAGINAS = 30
MAX_CARACTERES = 60000


class ErrorDocumento(Exception):
    """Error al leer o procesar un documento."""


def extraer_contenido(nombre_archivo: str, contenido: bytes) -> str:
    """
    Extrae texto de documentos PDF y Word (.docx).
    Devuelve el contenido preparado para el análisis con IA.
    """

    if not contenido:
        raise ErrorDocumento("El documento está vacío.")

    if len(contenido) > MAX_TAMANO:
        raise ErrorDocumento("El documento supera el límite de 10 MB.")

    extension = Path(nombre_archivo).suffix.lower()

    try:
        if extension == ".pdf":
            texto = _leer_pdf(contenido)

        elif extension == ".docx":
            texto = _leer_word(contenido)

        else:
            raise ErrorDocumento(
                "Formato no permitido. Utiliza archivos PDF o DOCX."
            )

        texto = texto.strip()

        if not texto:
            raise ErrorDocumento(
                "No se encontró texto en el documento. "
                "Si es un PDF escaneado, necesita reconocimiento OCR."
            )

        if len(texto) > MAX_CARACTERES:
            raise ErrorDocumento(
                f"El documento contiene demasiado texto. "
                f"El límite es de {MAX_CARACTERES} caracteres."
            )

        return texto

    except ErrorDocumento:
        raise

    except Exception as error:
        raise ErrorDocumento(
            "No se pudo leer el documento. "
            "Comprueba que el archivo no esté dañado o protegido."
        ) from error


def _leer_pdf(contenido: bytes) -> str:
    """Extrae el texto de un archivo PDF."""

    partes = []

    with pymupdf.open(stream=contenido, filetype="pdf") as documento:

        if documento.is_encrypted:
            raise ErrorDocumento(
                "El PDF está protegido con contraseña."
            )

        if len(documento) > MAX_PAGINAS:
            raise ErrorDocumento(
                f"El PDF supera el límite de {MAX_PAGINAS} páginas."
            )

        for numero, pagina in enumerate(documento, start=1):
            texto = pagina.get_text("text", sort=True)

            if texto.strip():
                partes.append(
                    f"\n--- Página {numero} ---\n{texto}"
                )

    return "\n".join(partes)


def _leer_word(contenido: bytes) -> str:
    """Extrae párrafos y tablas de un archivo DOCX."""

    documento = Document(BytesIO(contenido))
    partes = []

    # Extraer párrafos
    for parrafo in documento.paragraphs:
        texto = parrafo.text.strip()

        if texto:
            partes.append(texto)

    # Extraer tablas
    for numero, tabla in enumerate(documento.tables, start=1):

        partes.append(f"\n--- Tabla {numero} ---")

        for fila in tabla.rows:
            celdas = [
                celda.text.strip().replace("\n", " ")
                for celda in fila.cells
            ]

            partes.append(" | ".join(celdas))

    return "\n".join(partes)
