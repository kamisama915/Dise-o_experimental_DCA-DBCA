
from google import genai
from app.ia import API_KEY

cliente = genai.Client(api_key=API_KEY)

modelo = "gemini-2.5-flash"

print("Probando modelo:", modelo)

try:
    respuesta = cliente.models.generate_content(
        model=modelo,
        contents="Responde únicamente: FUNCIONA",
    )

    print("RESPUESTA:", respuesta.text)

except Exception as error:
    print("ERROR:", type(error).__name__)
    print(error)
