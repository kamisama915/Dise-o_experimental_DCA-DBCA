"""Lectura de archivos (.xlsx, .csv, .tsv, .txt) con una fila por tratamiento."""
import csv
import math
from io import BytesIO

MAX_TRATAMIENTOS, MAX_VALORES = 20, 1000


class ErrorArchivo(Exception):
    """El archivo no tiene el formato esperado."""


def _numero(c):
    """Devuelve float, None si la celda está vacía; lanza ValueError si no es un número."""
    if c is None or isinstance(c, bool):
        if isinstance(c, bool):
            raise ValueError
        return None
    if isinstance(c, (int, float)):
        x = float(c)
    else:
        t = str(c).strip().replace(" ", "")
        if not t:
            return None
        x = float(t.replace(",", "."))  # admite coma decimal
    if not math.isfinite(x):
        raise ValueError
    return x


def _es_numero(c) -> bool:
    try:
        _numero(c)
        return True
    except (ValueError, TypeError):
        return False


def _filas_xlsx(contenido: bytes):
    from openpyxl import load_workbook
    try:
        wb = load_workbook(BytesIO(contenido), read_only=True, data_only=True)
        ws = wb.worksheets[0]
        filas = [list(f) for f in ws.iter_rows(values_only=True, max_row=200, max_col=MAX_VALORES + 1)]
        wb.close()
        return filas
    except Exception:
        raise ErrorArchivo("No se pudo leer el Excel: verifique que no esté dañado ni protegido con contraseña")


def _filas_texto(contenido: bytes):
    try:
        texto = contenido.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = contenido.decode("latin-1")
    delim = "\t" if "\t" in texto else ";" if ";" in texto else ","
    return [f for f in csv.reader(texto.splitlines(), delimiter=delim)]


def leer_tabla(nombre_archivo: str, contenido: bytes) -> dict:
    ext = nombre_archivo.lower().rsplit(".", 1)[-1] if "." in nombre_archivo else ""
    if ext in ("xlsx", "xlsm"):
        filas = _filas_xlsx(contenido)
    elif ext in ("csv", "tsv", "txt"):
        filas = _filas_texto(contenido)
    else:
        raise ErrorArchivo("Formato no admitido: use un archivo .xlsx, .csv, .tsv o .txt")

    filas = [f for f in filas if any(c is not None and str(c).strip() for c in f)]
    if not filas:
        raise ErrorArchivo("El archivo está vacío")

    bloques, desplazamiento = None, 0
    celdas = [c for c in filas[0][1:] if c is not None and str(c).strip()]
    if celdas and all(not _es_numero(c) for c in celdas):  # primera fila solo con texto = encabezado
        bloques = [str(c).strip() for c in filas[0][1:] if c is not None and str(c).strip()]
        filas, desplazamiento = filas[1:], 1
        if not filas:
            raise ErrorArchivo("El archivo solo tiene encabezado, faltan los datos")

    trats = []
    for i, f in enumerate(filas, start=1 + desplazamiento):
        nombre = str(f[0]).strip() if f and f[0] is not None else ""
        if not nombre:
            raise ErrorArchivo(f"Fila {i}: falta el nombre del tratamiento en la primera columna")
        valores = []
        for j, c in enumerate(f[1:], start=2):
            try:
                v = _numero(c)
            except (ValueError, TypeError):
                raise ErrorArchivo(f"Fila {i}, columna {j}: «{c}» no es un número")
            if v is not None:
                valores.append(v)
        if not valores:
            raise ErrorArchivo(f"Fila {i} ({nombre}): no tiene valores numéricos")
        if len(valores) > MAX_VALORES:
            raise ErrorArchivo(f"Fila {i}: supera el máximo de {MAX_VALORES} valores por tratamiento")
        trats.append({"nombre": nombre[:50], "valores": valores})

    if len(trats) > MAX_TRATAMIENTOS:
        raise ErrorArchivo(f"El archivo tiene {len(trats)} tratamientos; el máximo es {MAX_TRATAMIENTOS}")
    return {"tratamientos": trats, "bloques": bloques or None}
