
import os
import json
import logging
import time

from dotenv import load_dotenv
from groq import Groq

load_dotenv()

API_KEY = os.getenv("GROQ_API_KEY")
MODELO = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

REINTENTOS = 2
ESPERAS = (2, 5)

logger = logging.getLogger(__name__)


class ErrorIA(Exception):
    """Error controlado durante la comunicación con Groq."""


def obtener_cliente():
    if not API_KEY:
        raise ErrorIA("No se ha configurado GROQ_API_KEY en el servidor.")

    return Groq(
        api_key=API_KEY,
        timeout=60.0,
        max_retries=0
    )


def consultar_groq(prompt: str) -> str:
    if not prompt or not prompt.strip():
        raise ErrorIA("El contenido enviado a Groq está vacío.")

    cliente = obtener_cliente()
    ultimo_error = None

    for intento in range(REINTENTOS):
        try:
            respuesta = cliente.chat.completions.create(
                model=MODELO,
                messages=[
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                temperature=0.2,
                max_completion_tokens=6000
            )

            texto = respuesta.choices[0].message.content

            if not texto:
                raise ErrorIA("Groq no devolvió una respuesta de texto.")

            return texto.strip()

        except ErrorIA:
            raise

        except Exception as error:
            ultimo_error = error
            codigo = getattr(error, "status_code", None)

            if codigo not in (408, 429, 500, 502, 503, 504):
                logger.exception("Error no recuperable con Groq")
                break

            logger.warning(
                "Groq temporalmente no disponible. Intento %d/%d",
                intento + 1, REINTENTOS
            )

            if intento < REINTENTOS - 1:
                time.sleep(ESPERAS[intento])

    logger.exception("No se pudo completar la solicitud de Groq",
                     exc_info=ultimo_error)

    raise ErrorIA(
        "El servicio de inteligencia artificial no está disponible "
        "en este momento. Intenta nuevamente más tarde."
    ) from ultimo_error


def convertir_json(texto: str) -> dict:
    if not texto:
        raise ErrorIA("La respuesta de Groq está vacía.")

    contenido = texto.strip()

    if contenido.startswith("```"):
        lineas = contenido.splitlines()
        lineas = lineas[1:]

        if lineas and lineas[-1].strip().startswith("```"):
            lineas = lineas[:-1]

        contenido = "\n".join(lineas).strip()

    try:
        resultado = json.loads(contenido)
    except json.JSONDecodeError as error:
        raise ErrorIA("Groq no devolvió un JSON válido.") from error

    if not isinstance(resultado, dict):
        raise ErrorIA("La respuesta debe ser un objeto JSON.")

    return resultado


def analizar_documento(texto: str) -> dict:
    if not texto or not texto.strip():
        raise ErrorIA("El documento no contiene texto.")

    if len(texto) > 60000:
        raise ErrorIA("El documento supera el límite de 60000 caracteres.")

    prompt = f"""
Eres especialista en diseño experimental y estadística aplicada.

Analiza el documento académico y extrae exclusivamente
la información experimental.

REGLAS:
1. No inventes datos ni observaciones.
2. No completes valores faltantes.
3. No calcules ANOVA, Tukey ni otras pruebas.
4. Identifica el diseño como DCA, DBCA o INDETERMINADO.
5. Conserva nombres y orden de tratamientos.
6. En DBCA conserva el orden de los bloques.
7. No confundas repeticiones con bloques.
8. Los datos numéricos deben ser números.
9. Devuelve exclusivamente JSON válido.

FORMATO:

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

El ejemplo solo representa la estructura.
No copies sus datos si no aparecen en el documento.
Para DCA, bloque debe ser null.
Si faltan datos, indícalo.

DOCUMENTO:

{texto}
"""

    respuesta = consultar_groq(prompt)
    resultado = convertir_json(respuesta)

    campos = [
        "titulo", "objetivo", "diseno_sugerido",
        "variable_respuesta", "unidad_medida",
        "tratamientos", "bloques", "datos_completos",
        "advertencias", "informacion_adicional"
    ]

    faltantes = [campo for campo in campos if campo not in resultado]

    if faltantes:
        raise ErrorIA(
            "Faltan campos en la respuesta: " + ", ".join(faltantes)
        )

    if resultado["diseno_sugerido"] not in (
        "DCA", "DBCA", "INDETERMINADO"
    ):
        raise ErrorIA("El diseño experimental no es reconocido.")

    if not isinstance(resultado["tratamientos"], list):
        raise ErrorIA("La lista de tratamientos es incorrecta.")

    if not isinstance(resultado["bloques"], list):
        raise ErrorIA("La lista de bloques es incorrecta.")

    if not isinstance(resultado["advertencias"], list):
        raise ErrorIA("Las advertencias tienen formato incorrecto.")

    if not isinstance(resultado["informacion_adicional"], list):
        raise ErrorIA("La información adicional tiene formato incorrecto.")

    if not isinstance(resultado["datos_completos"], bool):
        raise ErrorIA("datos_completos debe ser booleano.")

    return resultado


def conversar_resultados(
    pregunta: str,
    resultados: dict,
    historial: list | None = None
) -> str:

    if not pregunta or not pregunta.strip():
        raise ErrorIA("Debes escribir una pregunta.")

    if len(pregunta) > 5000:
        raise ErrorIA("La pregunta supera el límite permitido.")

    if not isinstance(resultados, dict):
        raise ErrorIA("Los resultados estadísticos no son válidos.")

    contexto = json.dumps(
        resultados,
        ensure_ascii=False,
        indent=2,
        default=str
    )

    if len(contexto) > 40000:
        raise ErrorIA("Los resultados son demasiado extensos.")

    conversacion = ""

    if historial:
        for mensaje in historial[-10:]:
            if not isinstance(mensaje, dict):
                continue

            rol = mensaje.get("rol")
            contenido = mensaje.get("contenido")

            if rol in ("usuario", "asistente") and isinstance(contenido, str):
                conversacion += f"{rol.upper()}: {contenido[:3000]}\n"

    prompt = f"""
Eres un asistente académico especializado en estadística
y diseño experimental.

Ayudas a interpretar:
- DCA y DBCA.
- ANOVA.
- Prueba de Tukey.
- Normalidad de residuos.
- Homogeneidad de varianzas.
- Coeficiente de variación.

REGLAS:
1. Utiliza exclusivamente los resultados proporcionados.
2. No inventes valores estadísticos.
3. No modifiques los resultados originales.
4. No vuelvas a calcular ANOVA ni Tukey.
5. Explica con lenguaje claro y académico.
6. Diferencia significancia estadística e importancia práctica.
7. Responde en español.

RESULTADOS:

{contexto}

HISTORIAL:

{conversacion if conversacion else "Sin historial previo."}

PREGUNTA:

{pregunta}
"""

    return consultar_groq(prompt)


def probar_conexion() -> str:
    return consultar_groq(
        "Responde únicamente: Groq funciona correctamente."
    )
