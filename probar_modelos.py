
from google import genai
from app.ia import API_KEY

cliente = genai.Client(api_key=API_KEY)

print("Modelos disponibles para generar contenido:\n")

for modelo in cliente.models.list():
    acciones = modelo.supported_actions or []

    if "generateContent" in acciones:
        print(modelo.name)
