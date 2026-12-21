from pydantic import ValidationError
from app.schemas import DCAEntrada

casos = {
    "válido": {"tratamientos": [
        {"nombre": "A", "valores": [23, 25, 21, 24]},
        {"nombre": "B", "valores": [30, 28, 32, 29]}]},
    "un solo tratamiento": {"tratamientos": [{"nombre": "A", "valores": [1, 2, 3]}]},
    "una sola repetición": {"tratamientos": [
        {"nombre": "A", "valores": [1]}, {"nombre": "B", "valores": [2, 3]}]},
    "texto en valores": {"tratamientos": [
        {"nombre": "A", "valores": ["abc", 2]}, {"nombre": "B", "valores": [2, 3]}]},
    "nombres repetidos": {"tratamientos": [
        {"nombre": "A", "valores": [1, 2]}, {"nombre": "A", "valores": [2, 3]}]},
    "alpha fuera de rango": {"alpha": 0.9, "tratamientos": [
        {"nombre": "A", "valores": [1, 2]}, {"nombre": "B", "valores": [2, 3]}]},
    "falta tratamientos": {"alpha": 0.05},
    "valor NaN": {"tratamientos": [
        {"nombre": "A", "valores": [1, float("nan")]}, {"nombre": "B", "valores": [2, 3]}]},
}

for nombre, datos in casos.items():
    try:
        DCAEntrada(**datos)
        print(f"[OK]     {nombre}")
    except ValidationError as e:
        for err in e.errors():
            print(f"[ERROR]  {nombre} -> campo {err['loc']}: {err['msg']}")