
import os
import json
import logging
import time

from dotenv import load_dotenv
from google import genai


# ============================================================
# CONFIGURACION
# ============================================================

load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")
MODELO = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
MODELOS_RESPALDO = [
    m.strip()
    for m in os.getenv("GEMINI_MODELOS_RESPALDO", "").split(",")
    if m.strip()
]
REINTENTOS = 3
ESPERAS = (2, 5, 10)  # segundos entre reintentos

logger = logging.getLogger(__name__)


# ============================================================
# ERRORES PERSONALIZADOS
# ============================================================

class ErrorIA(Exception):
    """Error controlado durante la comunicacion con Gemini."""


# ============================================================
# CLIENTE GEMINI
# ============================================================

def obtener_cliente():
    """Crea el cliente de Gemini."""

    if not API_KEY:
        raise ErrorIA(
            "No se ha configurado GEMINI_API_KEY en el archivo .env."
        )

    # Límite de espera en milisegundos: evita que una consulta quede colgada
    return genai.Client(api_key=API_KEY, http_options={"timeout": 90_000})


def _es_transitorio(error: Exception) -> bool:
    """True si el fallo es temporal (sobrecarga, limite de cuota, timeout)."""
    codigo = getattr(error, "status_code", None) or getattr(error, "code", None)
    if codigo in (429, 500, 503, 504):
        return True
    texto = str(error).lower()
    return any(
        p in texto
        for p in ("503", "429", "unavailable", "high demand", "timed out", "timeout")
    )


def consultar_gemini(prompt: str) -> str:
    """
    Envia un prompt a Gemini mediante Interactions API
    con reintentos y modelos de respaldo.
    """

    if not prompt or not prompt.strip():
        raise ErrorIA("El contenido enviado a Gemini esta vacio.")

    cliente = obtener_cliente()
    modelos = [MODELO] + MODELOS_RESPALDO
    ultimo_error = None

    for modelo in modelos:
        for intento in range(REINTENTOS):
            try:
                respuesta = cliente.interactions.create(
                    model=modelo,
                    input=prompt
                )

                texto = respuesta.output_text

                if not texto:
                    raise ErrorIA(
                        "Gemini no devolvio una respuesta de texto."
                    )

                return texto.strip()

            except ErrorIA:
                raise

            except Exception as error:
                ultimo_error = error

                if not _es_transitorio(error):
                    logger.exception(
                        "Error no recuperable con Gemini (%s)", modelo
                    )
                    break  # no tiene sentido reintentar con este modelo

                logger.warning(
                    "Gemini %s ocupado (intento %d/%d)",
                    modelo, intento + 1, REINTENTOS
                )

                if intento < REINTENTOS - 1:
                    time.sleep(ESPERAS[intento])

    raise ErrorIA(
        "Gemini esta saturado en este momento. "
        "Intenta de nuevo en unos minutos."
    ) from ultimo_error


# ============================================================
# PROCESAMIENTO DE RESPUESTAS JSON
# ============================================================

def convertir_json(texto: str) -> dict:
    """
    Convierte la respuesta de Gemini en un diccionario JSON.
    Elimina posibles bloques Markdown.
    """

    if not texto:
        raise ErrorIA("La respuesta de Gemini esta vacia.")

    contenido = texto.strip()

    if contenido.startswith("```"):
        lineas = contenido.splitlines()

        if lineas:
            lineas = lineas[1:]

        if lineas and lineas[-1].strip().startswith("```"):
            lineas = lineas[:-1]

        contenido = "\n".join(lineas).strip()

    try:
        resultado = json.loads(contenido)

    except json.JSONDecodeError as error:
        logger.exception("Gemini devolvio un JSON invalido")

        raise ErrorIA(
            "Gemini no devolvio un JSON valido."
        ) from error

    if not isinstance(resultado, dict):
        raise ErrorIA(
            "La respuesta de Gemini debe ser un objeto JSON."
        )

    return resultado


# ============================================================
# ANALISIS INTELIGENTE DE DOCUMENTOS
# ============================================================

def analizar_documento(texto: str) -> dict:
    """
    Analiza el contenido de un documento academico.

    Identifica:
    - Objetivo del experimento.
    - Diseno experimental.
    - Variable de respuesta.
    - Tratamientos.
    - Observaciones.
    - Bloques.
    - Advertencias y datos faltantes.

    No realiza calculos estadisticos.
    """

    if not texto or not texto.strip():
        raise ErrorIA("El documento no contiene texto.")

    if len(texto) > 60000:
        raise ErrorIA(
            "El documento supera el limite de 60000 caracteres."
        )

    prompt = f"""
Eres un especialista en diseno experimental y estadistica aplicada.

Tu tarea es analizar el documento academico proporcionado
y extraer exclusivamente la informacion experimental.

REGLAS OBLIGATORIAS:

1. No inventes datos ni observaciones.
2. No completes valores faltantes.
3. No calcules ANOVA, Tukey ni otras pruebas estadisticas.
4. Identifica el diseno como DCA, DBCA o INDETERMINADO.
5. Si no existe evidencia suficiente, utiliza INDETERMINADO.
6. Conserva los nombres originales de los tratamientos.
7. Conserva el orden original de las observaciones.
8. En DBCA, conserva el orden de los bloques.
9. Si existen datos ambiguos, agregalos a advertencias.
10. No confundas repeticiones con bloques.
11. Devuelve exclusivamente JSON valido.
12. Los valores numericos deben ser numeros, no cadenas.
13. Si una observacion no puede identificarse, no la inventes.

FORMATO DE RESPUESTA:

{{
    "titulo": null,
    "objetivo": null,
    "diseno_sugerido": "DCA",
    "variable_respuesta": null,
    "unidad_medida": null,
    "tratamientos": [
        {{
            "nombre": "T1",
            "observaciones": [
                {{
                    "bloque": null,
                    "valor": 12
                }}
            ]
        }}
    ],
    "bloques": [],
    "datos_completos": false,
    "advertencias": [],
    "informacion_adicional": []
}}

IMPORTANTE:
- El ejemplo anterior solo representa la estructura.
- No copies sus datos si no aparecen en el documento.
- Para DCA, el campo bloque debe ser null.
- Para DBCA, cada observacion debe conservar su bloque.
- Si el documento no contiene datos suficientes, indicalo.

DOCUMENTO A ANALIZAR:

{texto}
"""

    respuesta = consultar_gemini(prompt)

    resultado = convertir_json(respuesta)

    campos_obligatorios = [
        "titulo",
        "objetivo",
        "diseno_sugerido",
        "variable_respuesta",
        "unidad_medida",
        "tratamientos",
        "bloques",
        "datos_completos",
        "advertencias",
        "informacion_adicional"
    ]

    faltantes = [
        campo for campo in campos_obligatorios
        if campo not in resultado
    ]

    if faltantes:
        raise ErrorIA(
            "La respuesta de Gemini no contiene todos los campos requeridos: "
            + ", ".join(faltantes)
        )

    if resultado["diseno_sugerido"] not in [
        "DCA", "DBCA", "INDETERMINADO"
    ]:
        raise ErrorIA(
            "Gemini devolvio un diseno experimental no reconocido."
        )

    if not isinstance(resultado["tratamientos"], list):
        raise ErrorIA(
            "La lista de tratamientos tiene un formato incorrecto."
        )

    if not isinstance(resultado["bloques"], list):
        raise ErrorIA(
            "La lista de bloques tiene un formato incorrecto."
        )

    if not isinstance(resultado["advertencias"], list):
        raise ErrorIA(
            "El formato de las advertencias es incorrecto."
        )

    if not isinstance(resultado["informacion_adicional"], list):
        raise ErrorIA(
            "El formato de informacion adicional es incorrecto."
        )

    if not isinstance(resultado["datos_completos"], bool):
        raise ErrorIA(
            "El indicador datos_completos debe ser booleano."
        )

    return resultado


# ============================================================
# ASISTENTE ESTADISTICO CONVERSACIONAL
# ============================================================

def conversar_resultados(
    pregunta: str,
    resultados: dict,
    historial: list | None = None
) -> str:
    """
    Permite conversar con Gemini sobre los resultados
    estadisticos de un analisis DCA o DBCA.

    No modifica ni recalcula los resultados.
    """

    if not pregunta or not pregunta.strip():
        raise ErrorIA("Debes escribir una pregunta.")

    if len(pregunta) > 5000:
        raise ErrorIA("La pregunta supera el limite permitido.")

    if not isinstance(resultados, dict):
        raise ErrorIA("Los resultados estadisticos no son validos.")

    contexto = json.dumps(
        resultados,
        ensure_ascii=False,
        indent=2,
        default=str
    )

    if len(contexto) > 40000:
        raise ErrorIA(
            "Los resultados son demasiado extensos para el asistente."
        )

    conversacion = ""

    if historial:
        if not isinstance(historial, list):
            raise ErrorIA("El historial de conversacion no es valido.")

        for mensaje in historial[-10:]:
            if not isinstance(mensaje, dict):
                continue

            rol = mensaje.get("rol")
            contenido = mensaje.get("contenido")

            if rol in ("usuario", "asistente") and isinstance(contenido, str):
                conversacion += (
                    f"{rol.upper()}: {contenido[:3000]}\n"
                )

    prompt = f"""
Eres un asistente academico especializado en estadistica
y diseno experimental.

Tu funcion es ayudar a interpretar resultados de:

- Diseno Completamente al Azar (DCA).
- Diseno de Bloques Completamente al Azar (DBCA).
- Analisis de varianza (ANOVA).
- Prueba de comparaciones multiples de Tukey.
- Normalidad de residuos.
- Homogeneidad de varianzas.
- Coeficiente de variacion.
- Interpretacion de resultados experimentales.

REGLAS:

1. Utiliza exclusivamente los resultados proporcionados.
2. No inventes valores estadisticos.
3. No modifiques los resultados originales.
4. No vuelvas a calcular ANOVA ni Tukey.
5. Explica los conceptos con lenguaje claro y academico.
6. Si un resultado no esta disponible, indicalo.
7. Diferencia significancia estadistica de importancia practica.
8. No afirmes causalidad mas alla de lo que permite el diseno.
9. Si el usuario pide una conclusion, fundamentala en los resultados.
10. Responde en espanol.

RESULTADOS DEL ANALISIS:

{contexto}

HISTORIAL DE CONVERSACION:

{conversacion if conversacion else "No existe historial previo."}

PREGUNTA DEL USUARIO:

{pregunta}
"""

    return consultar_gemini(prompt)


# ============================================================
# PRUEBA BASICA DEL MODULO
# ============================================================

def probar_conexion() -> str:
    """Comprueba que Gemini pueda responder."""

    return consultar_gemini(
        "Responde unicamente: Gemini funciona correctamente."
    )
