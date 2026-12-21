import sqlite3

con = sqlite3.connect("diseno.db")

print("--- usuarios ---")
for fila in con.execute(
    "SELECT id, username, rol, activo, substr(password_hash, 1, 20) FROM usuarios"
):
    print(fila)

print("--- analisis ---")
for fila in con.execute("SELECT id, usuario_id, tipo, fecha_ejecucion FROM analisis"):
    print(fila)

con.close()