
from google import genai
from app.ia import API_KEY

cliente = genai.Client(api_key=API_KEY)

print("Probando Gemini 3.8 Flash con Interactions API...")

try:
    respuesta = cliente.interactions.create(
        model="gemini-3.8-flash",
        input="Responde únicamente: GEMINI FUNCIONA"
    )

    print("RESPUESTA:", respuesta.output_text)

except Exception as error:
    print("ERROR:", type(error).__name__)
    print(error)
