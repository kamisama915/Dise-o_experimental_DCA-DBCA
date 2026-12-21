from app.estadistica import dbca

datos = {
    "A": [12.1, 14.3, 13.2, 15.0],
    "B": [14.8, 16.9, 15.5, 17.7],
    "C": [11.0, 13.1, 12.4, 14.2],
}
for clave, valor in dbca(datos).items():
    print(clave, valor)