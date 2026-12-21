
from io import BytesIO
from datetime import date, datetime

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.styles import (
    Alignment,
    Border,
    Font,
    PatternFill,
    Side,
)
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.utils import get_column_letter


# ============================================================
# CONFIGURACIÓN VISUAL
# ============================================================

VERDE = "185C3A"
VERDE_OSCURO = "10432B"
VERDE_CLARO = "E5F1E9"
VERDE_SUAVE = "F2F8F3"

DORADO = "D6A84B"
AMBAR = "FFF3D6"

AZUL = "285B85"
AZUL_CLARO = "EAF2F8"

GRIS = "64748B"
GRIS_CLARO = "F1F5F9"
BLANCO = "FFFFFF"
NEGRO = "17211B"
ROJO = "B42318"

NUM = "0.0000"
PVAL = "0.000000"
PORCENTAJE = "0.00%"
FECHA = "dd/mm/yyyy hh:mm"

BORDE = Side(style="thin", color="DCE5DE")


# ============================================================
# FUNCIONES AUXILIARES
# ============================================================

def _valor(obj, clave, defecto=None):
    """Obtiene un valor de un diccionario sin provocar errores."""
    if isinstance(obj, dict):
        return obj.get(clave, defecto)
    return defecto


def _numero(valor):
    """Comprueba si un valor puede representarse como número."""
    try:
        if valor is None:
            return None
        return float(valor)
    except (TypeError, ValueError):
        return None


def _fecha(valor):
    """Convierte fechas a un formato legible."""
    if isinstance(valor, datetime):
        return valor.replace(tzinfo=None)
    if isinstance(valor, date):
        return datetime.combine(valor, datetime.min.time())
    return str(valor) if valor is not None else "No disponible"


def _estilo_base(ws):
    """Configuración general de cada hoja."""
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.page_setup.orientation = "landscape"
    ws.sheet_properties.outlinePr.summaryBelow = True


def _titulo(ws, titulo, subtitulo=""):
    """Crea el encabezado visual de una hoja."""
    ultima = max(ws.max_column, 4)

    ws.merge_cells(start_row=1, start_column=1,
                   end_row=1, end_column=ultima)

    celda = ws.cell(1, 1, titulo)
    celda.fill = PatternFill("solid", fgColor=VERDE_OSCURO)
    celda.font = Font(
        name="Aptos Display",
        size=18,
        bold=True,
        color=BLANCO
    )
    celda.alignment = Alignment(
        vertical="center",
        horizontal="left"
    )
    ws.row_dimensions[1].height = 38

    ws.merge_cells(start_row=2, start_column=1,
                   end_row=2, end_column=ultima)

    celda = ws.cell(2, 1, subtitulo)
    celda.font = Font(
        name="Aptos",
        size=10,
        italic=True,
        color=GRIS
    )
    celda.alignment = Alignment(
        vertical="center",
        wrap_text=True
    )
    ws.row_dimensions[2].height = 30


def _tabla(ws, encabezados, filas, fila_inicio=4, nombre=None):
    """Inserta una tabla de Excel con filtros y estilo."""
    for columna, encabezado in enumerate(encabezados, 1):
        celda = ws.cell(fila_inicio, columna, encabezado)
        celda.fill = PatternFill("solid", fgColor=VERDE)
        celda.font = Font(bold=True, color=BLANCO, size=10)
        celda.alignment = Alignment(
            horizontal="center",
            vertical="center",
            wrap_text=True
        )
        celda.border = Border(bottom=BORDE)

    ws.row_dimensions[fila_inicio].height = 30

    for i, fila in enumerate(filas, fila_inicio + 1):
        for j, valor in enumerate(fila, 1):
            celda = ws.cell(i, j, valor)
            celda.font = Font(name="Aptos", size=10, color=NEGRO)
            celda.alignment = Alignment(
                vertical="center",
                wrap_text=True
            )
            celda.border = Border(bottom=BORDE)

            if i % 2 == 0:
                celda.fill = PatternFill(
                    "solid",
                    fgColor=VERDE_SUAVE
                )

            if isinstance(valor, (int, float)):
                celda.number_format = NUM

        ws.row_dimensions[i].height = 23

    if filas:
        ultima = fila_inicio + len(filas)
        ultima_columna = get_column_letter(len(encabezados))

        if nombre:
            tabla = Table(
                displayName=nombre,
                ref=f"A{fila_inicio}:{ultima_columna}{ultima}"
            )
            tabla.tableStyleInfo = TableStyleInfo(
                name="TableStyleMedium4",
                showFirstColumn=False,
                showLastColumn=False,
                showRowStripes=True,
                showColumnStripes=False
            )
            ws.add_table(tabla)
        else:
            ws.auto_filter.ref = (
                f"A{fila_inicio}:{ultima_columna}{ultima}"
            )

    ws.freeze_panes = f"A{fila_inicio + 1}"


def _anchos(ws, anchos):
    """Establece anchos de columnas."""
    for columna, ancho in enumerate(anchos, 1):
        ws.column_dimensions[get_column_letter(columna)].width = ancho


def _seccion(ws, fila, texto, ultima_columna=4):
    """Encabezado para separar secciones."""
    ws.merge_cells(
        start_row=fila,
        start_column=1,
        end_row=fila,
        end_column=ultima_columna
    )
    celda = ws.cell(fila, 1, texto)
    celda.fill = PatternFill("solid", fgColor=VERDE)
    celda.font = Font(bold=True, color=BLANCO, size=11)
    celda.alignment = Alignment(vertical="center")
    ws.row_dimensions[fila].height = 25


def _hoja(wb, nombre, titulo, subtitulo=""):
    """Crea una hoja con su encabezado."""
    ws = wb.create_sheet(nombre)
    _estilo_base(ws)
    _titulo(ws, titulo, subtitulo)
    return ws


def _texto(valor):
    return str(valor) if valor is not None else "No disponible"


# ============================================================
# EXTRACCIÓN DE DATOS
# ============================================================

def _obtener_datos(parametros):
    """
    Recupera las observaciones originales guardadas en parámetros.

    Estructura esperada:
    {
        "alpha": 0.05,
        "tratamientos": [
            {"nombre": "T1", "valores": [10, 12, 14]},
            {"nombre": "T2", "valores": [15, 16, 17]}
        ],
        "bloques": ["B1", "B2", "B3"]
    }
    """
    tratamientos = _valor(parametros, "tratamientos", [])
    bloques = _valor(parametros, "bloques", [])

    if not isinstance(tratamientos, list):
        tratamientos = []

    filas = []

    for tratamiento in tratamientos:
        nombre = _valor(tratamiento, "nombre", "Sin nombre")
        valores = _valor(tratamiento, "valores", [])

        if not isinstance(valores, (list, tuple)):
            continue

        for i, valor in enumerate(valores):
            bloque = (
                bloques[i]
                if isinstance(bloques, list) and i < len(bloques)
                else f"Bloque {i + 1}"
            )

            filas.append([
                nombre,
                bloque,
                i + 1,
                _numero(valor)
            ])

    return filas


# ============================================================
# HOJA: PORTADA Y RESUMEN
# ============================================================

def _crear_portada(wb, a, r, alpha, tipo):
    ws = wb.active
    ws.title = "Portada"
    _estilo_base(ws)

    _titulo(
        ws,
        "INFORME DE DISEÑO EXPERIMENTAL",
        "Resultados estadísticos del análisis de varianza y pruebas complementarias"
    )

    ws.column_dimensions["A"].width = 31
    ws.column_dimensions["B"].width = 30
    ws.column_dimensions["C"].width = 25
    ws.column_dimensions["D"].width = 25

    ws["A4"] = "INFORMACIÓN DEL ANÁLISIS"
    _seccion(ws, 4, "INFORMACIÓN DEL ANÁLISIS", 4)

    usuario = getattr(a, "usuario", None)
    nombre_usuario = getattr(usuario, "username", "No disponible")

    informacion = [
        ("Diseño experimental", tipo),
        ("Identificador del análisis", getattr(a, "id", None)),
        ("Usuario", nombre_usuario),
        ("Fecha de ejecución", _fecha(getattr(a, "fecha_ejecucion", None))),
        ("Nivel de significancia (α)", alpha),
        ("Número de tratamientos", r.get("n_tratamientos")),
        ("Número de observaciones", r.get("n_observaciones")),
    ]

    if tipo == "DBCA":
        informacion.append(
            ("Número de bloques", r.get("n_bloques"))
        )

    for i, (etiqueta, valor) in enumerate(informacion, 5):
        ws.cell(i, 1, etiqueta)
        ws.cell(i, 2, valor)

        ws.cell(i, 1).font = Font(bold=True, color=VERDE_OSCURO)
        ws.cell(i, 1).fill = PatternFill("solid", fgColor=VERDE_CLARO)
        ws.cell(i, 2).fill = PatternFill("solid", fgColor=GRIS_CLARO)

        for col in (1, 2):
            ws.cell(i, col).border = Border(bottom=BORDE)
            ws.cell(i, col).alignment = Alignment(
                vertical="center",
                wrap_text=True
            )

        if etiqueta == "Fecha de ejecución":
            ws.cell(i, 2).number_format = FECHA

    fila = 6 + len(informacion)

    _seccion(ws, fila, "INDICADORES PRINCIPALES", 4)

    p = (
        r.get("p_valor")
        if tipo == "DCA"
        else r.get("p_valor_tratamientos")
    )

    indicadores = [
        ("Estadístico F", r.get("F") if tipo == "DCA"
         else r.get("F_tratamientos")),
        ("Valor p de tratamientos", p),
        ("F crítico", r.get("f_critico")),
        ("R²", r.get("r_cuadrado")),
        ("Coeficiente de variación (%)", r.get("coeficiente_variacion")),
        ("Media general", r.get("media_general")),
    ]

    if tipo == "DBCA":
        indicadores.extend([
            ("F de bloques", r.get("F_bloques")),
            ("Valor p de bloques", r.get("p_valor_bloques")),
            ("Eficiencia relativa", r.get("eficiencia_relativa")),
        ])

    for i, (etiqueta, valor) in enumerate(indicadores, fila + 1):
        ws.cell(i, 1, etiqueta)
        ws.cell(i, 2, valor)

        ws.cell(i, 1).font = Font(bold=True, color=VERDE_OSCURO)
        ws.cell(i, 1).fill = PatternFill("solid", fgColor=VERDE_CLARO)
        ws.cell(i, 2).fill = PatternFill("solid", fgColor=GRIS_CLARO)

        for col in (1, 2):
            ws.cell(i, col).border = Border(bottom=BORDE)

        if isinstance(valor, (int, float)):
            ws.cell(i, 2).number_format = NUM

    fila_conclusion = fila + len(indicadores) + 2

    _seccion(ws, fila_conclusion, "CONCLUSIÓN DEL ANÁLISIS", 4)

    ws.merge_cells(
        start_row=fila_conclusion + 1,
        start_column=1,
        end_row=fila_conclusion + 3,
        end_column=4
    )

    celda = ws.cell(
        fila_conclusion + 1,
        1,
        r.get("conclusion", "No hay conclusión disponible.")
    )
    celda.fill = PatternFill("solid", fgColor=AMBAR)
    celda.font = Font(bold=True, color=NEGRO, size=11)
    celda.alignment = Alignment(
        wrap_text=True,
        vertical="center"
    )

    for f in range(fila_conclusion + 1, fila_conclusion + 4):
        ws.row_dimensions[f].height = 25

    ws.freeze_panes = "A5"
    ws.sheet_properties.pageSetUpPr.fitToPage = True


# ============================================================
# HOJA: DATOS ORIGINALES
# ============================================================

def _crear_datos(wb, parametros):
    filas = _obtener_datos(parametros)

    ws = _hoja(
        wb,
        "Datos",
        "DATOS ORIGINALES",
        "Observaciones utilizadas en el análisis estadístico."
    )

    _tabla(
        ws,
        ["Tratamiento", "Bloque / Repetición", "N.º observación", "Valor"],
        filas,
        nombre="TablaDatos"
    )

    _anchos(ws, [25, 27, 20, 18])

    return ws


# ============================================================
# HOJA: DESCRIPTIVOS
# ============================================================

def _crear_descriptivos(wb, r, tipo):
    descriptivos = r.get("descriptivos", [])

    ws = _hoja(
        wb,
        "Descriptivos",
        "ESTADÍSTICA DESCRIPTIVA",
        "Resumen de las observaciones agrupadas por tratamiento."
    )

    encabezados = [
        "Tratamiento",
        "N",
        "Media",
        "Desviación estándar",
        "Mínimo",
        "Máximo",
        "Q1",
        "Mediana",
        "Q3",
        "Grupo Tukey"
    ]

    filas = []

    for d in descriptivos:
        filas.append([
            d.get("tratamiento"),
            d.get("n"),
            d.get("media"),
            d.get("desv_est"),
            d.get("minimo"),
            d.get("maximo"),
            d.get("q1"),
            d.get("mediana"),
            d.get("q3"),
            d.get("grupo")
        ])

    _tabla(ws, encabezados, filas, nombre="TablaDescriptivos")

    _anchos(ws, [23, 10, 16, 23, 15, 15, 15, 15, 15, 16])

    fila = 7 + len(filas)

    if tipo == "DBCA":
        medias_bloques = r.get("medias_bloques", [])

        _seccion(
            ws,
            fila,
            "MEDIAS POR BLOQUE",
            3
        )

        filas_bloques = [
            [b.get("bloque"), b.get("media")]
            for b in medias_bloques
        ]

        _tabla(
            ws,
            ["Bloque", "Media"],
            filas_bloques,
            fila_inicio=fila + 1,
            nombre="TablaMediasBloques"
        )

    return ws


# ============================================================
# HOJA: ANÁLISIS DE VARIANZA
# ============================================================

def _crear_anova(wb, r, tipo):
    ws = _hoja(
        wb,
        "ANOVA",
        "ANÁLISIS DE VARIANZA (ANOVA)",
        "Descomposición de la variabilidad experimental."
    )

    if tipo == "DCA":
        filas = [
            [
                "Tratamientos",
                r.get("gl_tr"),
                r.get("sctr"),
                r.get("cmtr"),
                r.get("F"),
                r.get("p_valor")
            ],
            [
                "Error",
                r.get("gl_e"),
                r.get("sce"),
                r.get("cme"),
                None,
                None
            ],
            [
                "Total",
                r.get("gl_t"),
                r.get("sct"),
                None,
                None,
                None
            ]
        ]

    else:
        filas = [
            [
                "Tratamientos",
                r.get("gl_tr"),
                r.get("sctr"),
                r.get("cmtr"),
                r.get("F_tratamientos"),
                r.get("p_valor_tratamientos")
            ],
            [
                "Bloques",
                r.get("gl_b"),
                r.get("scb"),
                r.get("cmb"),
                r.get("F_bloques"),
                r.get("p_valor_bloques")
            ],
            [
                "Error",
                r.get("gl_e"),
                r.get("sce"),
                r.get("cme"),
                None,
                None
            ],
            [
                "Total",
                r.get("gl_t"),
                r.get("sct"),
                None,
                None,
                None
            ]
        ]

    _tabla(
        ws,
        [
            "Fuente de variación",
            "GL",
            "Suma de cuadrados (SC)",
            "Cuadrado medio (CM)",
            "Estadístico F",
            "Valor p"
        ],
        filas,
        nombre="TablaANOVA"
    )

    _anchos(ws, [25, 12, 24, 24, 20, 20])

    fila = 7 + len(filas)

    _seccion(ws, fila, "CRITERIO DE DECISIÓN", 4)

    p = (
        r.get("p_valor")
        if tipo == "DCA"
        else r.get("p_valor_tratamientos")
    )

    criterio = (
        "Se rechaza H0: existen diferencias estadísticamente significativas."
        if p is not None and p < r.get("alpha", 0.05)
        else "No se rechaza H0: no existe evidencia estadística suficiente de diferencias."
    )

    ws.merge_cells(
        start_row=fila + 1,
        start_column=1,
        end_row=fila + 2,
        end_column=4
    )

    ws.cell(fila + 1, 1, criterio)
    ws.cell(fila + 1, 1).fill = PatternFill(
        "solid",
        fgColor=AMBAR
    )
    ws.cell(fila + 1, 1).font = Font(
        bold=True,
        color=NEGRO
    )
    ws.cell(fila + 1, 1).alignment = Alignment(
        wrap_text=True,
        vertical="center"
    )

    return ws


# ============================================================
# HOJA: TUKEY
# ============================================================

def _crear_tukey(wb, r):
    ws = _hoja(
        wb,
        "Tukey",
        "COMPARACIONES MÚLTIPLES DE TUKEY",
        "Comparación por pares de tratamientos. En diseños desiguales se utiliza Tukey-Kramer."
    )

    comparaciones = r.get("comparaciones_tukey", [])

    filas = []

    for c in comparaciones:
        filas.append([
            c.get("comparacion"),
            c.get("diferencia"),
            c.get("error_estandar"),
            c.get("q"),
            c.get("p_valor"),
            c.get("hsd"),
            "Sí" if c.get("significativo") else "No"
        ])

    _tabla(
        ws,
        [
            "Comparación",
            "Diferencia de medias",
            "Error estándar",
            "Estadístico q",
            "Valor p",
            "HSD",
            "Significativo"
        ],
        filas,
        nombre="TablaTukey"
    )

    _anchos(ws, [28, 23, 20, 18, 18, 18, 18])

    return ws


# ============================================================
# HOJA: SUPUESTOS
# ============================================================

def _crear_supuestos(wb, r):
    ws = _hoja(
        wb,
        "Supuestos",
        "VERIFICACIÓN DE SUPUESTOS",
        "Pruebas estadísticas de diagnóstico del modelo."
    )

    supuestos = r.get("supuestos", {})

    filas = []

    for clave, datos in supuestos.items():
        if not isinstance(datos, dict):
            continue

        cumple = datos.get("cumple")

        if cumple is True:
            estado = "Cumple"
        elif cumple is False:
            estado = "No cumple"
        else:
            estado = "No evaluado"

        filas.append([
            clave.capitalize(),
            datos.get("prueba"),
            datos.get("estadistico"),
            datos.get("p_valor"),
            estado
        ])

    _tabla(
        ws,
        [
            "Supuesto",
            "Prueba estadística",
            "Estadístico",
            "Valor p",
            "Resultado"
        ],
        filas,
        nombre="TablaSupuestos"
    )

    _anchos(ws, [22, 35, 20, 20, 20])

    fila = 7 + len(filas)

    _seccion(ws, fila, "INTERPRETACIÓN", 4)

    ws.merge_cells(
        start_row=fila + 1,
        start_column=1,
        end_row=fila + 3,
        end_column=4
    )

    texto = (
        "Un valor p superior al nivel de significancia indica que no se "
        "encontró evidencia suficiente para rechazar el supuesto evaluado. "
        "Un valor p inferior o igual a α indica una posible vulneración "
        "del supuesto. La interpretación debe considerar el diseño y "
        "las características de los datos."
    )

    ws.cell(fila + 1, 1, texto)
    ws.cell(fila + 1, 1).alignment = Alignment(
        wrap_text=True,
        vertical="center"
    )
    ws.cell(fila + 1, 1).fill = PatternFill(
        "solid",
        fgColor=AZUL_CLARO
    )

    return ws


# ============================================================
# HOJA: GRÁFICOS
# ============================================================

def _crear_graficos(wb, r, tipo):
    ws = _hoja(
        wb,
        "Gráficos",
        "VISUALIZACIÓN DE RESULTADOS",
        "Gráficos nativos de Excel. Puedes cambiar colores, títulos y elementos desde Excel."
    )

    descriptivos = r.get("descriptivos", [])

    if not descriptivos:
        ws["A4"] = "No hay datos descriptivos disponibles para graficar."
        return ws

    # Los gráficos utilizan los datos de la hoja Descriptivos.
    origen = wb["Descriptivos"]

    ultima_fila = 4 + len(descriptivos)

    grafico = BarChart()
    grafico.type = "col"
    grafico.style = 10
    grafico.title = "Media por tratamiento"
    grafico.y_axis.title = "Media"
    grafico.x_axis.title = "Tratamientos"
    grafico.height = 9
    grafico.width = 19
    grafico.legend = None

    datos = Reference(
        origen,
        min_col=3,
        min_row=4,
        max_row=ultima_fila
    )

    categorias = Reference(
        origen,
        min_col=1,
        min_row=5,
        max_row=ultima_fila
    )

    grafico.add_data(datos, titles_from_data=True)
    grafico.set_categories(categorias)
    grafico.dataLabels = DataLabelList()
    grafico.dataLabels.showVal = True

    ws.add_chart(grafico, "A4")

    # Gráfico de desviación estándar.
    grafico2 = BarChart()
    grafico2.type = "col"
    grafico2.style = 12
    grafico2.title = "Desviación estándar por tratamiento"
    grafico2.y_axis.title = "Desviación estándar"
    grafico2.x_axis.title = "Tratamientos"
    grafico2.height = 9
    grafico2.width = 19
    grafico2.legend = None

    datos2 = Reference(
        origen,
        min_col=4,
        min_row=4,
        max_row=ultima_fila
    )

    grafico2.add_data(datos2, titles_from_data=True)
    grafico2.set_categories(categorias)

    ws.add_chart(grafico2, "J4")

    if tipo == "DBCA":
        medias = r.get("medias_bloques", [])

        if medias:
            inicio = 25
            ws.cell(inicio, 1, "Bloque")
            ws.cell(inicio, 2, "Media")

            for i, dato in enumerate(medias, inicio + 1):
                ws.cell(i, 1, dato.get("bloque"))
                ws.cell(i, 2, dato.get("media"))

            grafico3 = BarChart()
            grafico3.type = "col"
            grafico3.style = 11
            grafico3.title = "Media por bloque"
            grafico3.y_axis.title = "Media"
            grafico3.x_axis.title = "Bloques"
            grafico3.height = 9
            grafico3.width = 19
            grafico3.legend = None

            datos3 = Reference(
                ws,
                min_col=2,
                min_row=inicio,
                max_row=inicio + len(medias)
            )

            categorias3 = Reference(
                ws,
                min_col=1,
                min_row=inicio + 1,
                max_row=inicio + len(medias)
            )

            grafico3.add_data(datos3, titles_from_data=True)
            grafico3.set_categories(categorias3)

            ws.add_chart(grafico3, "A20")

    ws.column_dimensions["A"].width = 20
    ws.column_dimensions["J"].width = 20

    return ws


# ============================================================
# HOJA: CONCLUSIONES E INTERPRETACIÓN
# ============================================================

def _crear_conclusiones(wb, r, tipo):
    ws = _hoja(
        wb,
        "Conclusiones",
        "INTERPRETACIÓN Y CONCLUSIONES",
        "Síntesis de los resultados obtenidos en el análisis experimental."
    )

    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 95

    _seccion(ws, 4, "CONCLUSIÓN ESTADÍSTICA", 2)

    ws.merge_cells("A5:B7")
    ws["A5"] = r.get(
        "conclusion",
        "No hay conclusión estadística disponible."
    )
    ws["A5"].fill = PatternFill("solid", fgColor=AMBAR)
    ws["A5"].font = Font(
        bold=True,
        size=11,
        color=NEGRO
    )
    ws["A5"].alignment = Alignment(
        wrap_text=True,
        vertical="center"
    )

    for f in range(5, 8):
        ws.row_dimensions[f].height = 27

    _seccion(ws, 9, "INTERPRETACIÓN DE LOS RESULTADOS", 2)

    interpretaciones = r.get("interpretacion", [])

    if not isinstance(interpretaciones, list):
        interpretaciones = [str(interpretaciones)]

    fila = 10

    for i, texto in enumerate(interpretaciones, 1):
        ws.cell(fila, 1, f"Interpretación {i}")
        ws.cell(fila, 2, texto)

        ws.cell(fila, 1).font = Font(
            bold=True,
            color=VERDE_OSCURO
        )
        ws.cell(fila, 1).fill = PatternFill(
            "solid",
            fgColor=VERDE_CLARO
        )

        ws.cell(fila, 2).alignment = Alignment(
            wrap_text=True,
            vertical="center"
        )
        ws.cell(fila, 2).fill = PatternFill(
            "solid",
            fgColor=GRIS_CLARO
        )

        ws.row_dimensions[fila].height = 42
        fila += 1

    if tipo == "DBCA":
        fila += 1
        _seccion(ws, fila, "EFECTO DE LOS BLOQUES", 2)
        fila += 1

        p_b = r.get("p_valor_bloques")
        alpha = r.get("alpha", 0.05)

        if p_b is not None and p_b < alpha:
            texto = (
                "El efecto de los bloques es estadísticamente significativo. "
                "La variación entre bloques debe considerarse al interpretar "
                "los resultados experimentales."
            )
        else:
            texto = (
                "No se encontró evidencia estadística suficiente de un "
                "efecto significativo de los bloques."
            )

        ws.merge_cells(
            start_row=fila,
            start_column=1,
            end_row=fila + 2,
            end_column=2
        )

        ws.cell(fila, 1, texto)
        ws.cell(fila, 1).fill = PatternFill(
            "solid",
            fgColor=AZUL_CLARO
        )
        ws.cell(fila, 1).alignment = Alignment(
            wrap_text=True,
            vertical="center"
        )

    return ws


# ============================================================
# HOJA: GLOSARIO
# ============================================================

def _crear_glosario(wb):
    ws = _hoja(
        wb,
        "Glosario",
        "GLOSARIO ESTADÍSTICO",
        "Definiciones de los principales términos utilizados en el informe."
    )

    conceptos = [
        [
            "DCA",
            "Diseño Completamente al Azar. Diseño en el que los tratamientos se asignan aleatoriamente a las unidades experimentales."
        ],
        [
            "DBCA",
            "Diseño de Bloques Completos al Azar. Diseño que agrupa unidades experimentales en bloques para controlar una fuente de variabilidad."
        ],
        [
            "ANOVA",
            "Análisis de varianza. Procedimiento estadístico para evaluar diferencias entre medias."
        ],
        [
            "H0",
            "Hipótesis nula. En este análisis establece que las medias de los tratamientos son iguales."
        ],
        [
            "H1",
            "Hipótesis alternativa. Indica que al menos una media de tratamiento es diferente."
        ],
        [
            "α",
            "Nivel de significancia. Probabilidad máxima de error tipo I que se acepta al tomar una decisión estadística."
        ],
        [
            "GL",
            "Grados de libertad. Cantidad de información independiente disponible para estimar una variación."
        ],
        [
            "SC",
            "Suma de cuadrados. Medida de la variabilidad atribuida a una fuente de variación."
        ],
        [
            "CM",
            "Cuadrado medio. Resultado de dividir la suma de cuadrados entre sus grados de libertad."
        ],
        [
            "F",
            "Estadístico de Fisher. Cociente entre cuadrados medios utilizado en el ANOVA."
        ],
        [
            "Valor p",
            "Probabilidad asociada al resultado observado bajo la hipótesis nula."
        ],
        [
            "F crítico",
            "Valor de referencia de la distribución F para el nivel de significancia y los grados de libertad."
        ],
        [
            "Media",
            "Promedio aritmético de las observaciones."
        ],
        [
            "Desviación estándar",
            "Medida de dispersión de los datos respecto de su media."
        ],
        [
            "Mediana",
            "Valor central de un conjunto de observaciones ordenadas."
        ],
        [
            "Q1",
            "Primer cuartil. Valor que deja aproximadamente al 25 % de observaciones por debajo."
        ],
        [
            "Q3",
            "Tercer cuartil. Valor que deja aproximadamente al 75 % de observaciones por debajo."
        ],
        [
            "R²",
            "Proporción de la variabilidad total explicada por el modelo."
        ],
        [
            "CV",
            "Coeficiente de variación. Relación porcentual entre la desviación estándar del error y el valor absoluto de la media general."
        ],
        [
            "Tukey",
            "Prueba de comparaciones múltiples para identificar qué pares de medias presentan diferencias significativas."
        ],
        [
            "Tukey-Kramer",
            "Extensión de Tukey para comparar medias cuando los tamaños de muestra son diferentes."
        ],
        [
            "HSD",
            "Diferencia honestamente significativa. Umbral utilizado en las comparaciones de Tukey."
        ],
        [
            "Shapiro-Wilk",
            "Prueba estadística utilizada para evaluar la normalidad de los residuos."
        ],
        [
            "Levene",
            "Prueba utilizada para evaluar la igualdad de varianzas entre grupos."
        ],
        [
            "Residuos",
            "Diferencias entre los valores observados y los valores ajustados por el modelo."
        ],
        [
            "Eficiencia relativa",
            "Indicador utilizado en este DBCA para comparar la precisión del diseño en bloques frente a un DCA."
        ],
    ]

    _tabla(
        ws,
        ["Término", "Definición"],
        conceptos,
        nombre="TablaGlosario"
    )

    _anchos(ws, [25, 110])

    for fila in range(5, 5 + len(conceptos)):
        ws.row_dimensions[fila].height = 40

    return ws


# ============================================================
# FUNCIÓN PRINCIPAL
# ============================================================

def generar_excel(a):
    """
    Genera un informe Excel del análisis guardado.

    No vuelve a calcular ANOVA, Tukey ni pruebas de supuestos.
    Utiliza exclusivamente los parámetros y resultados almacenados.
    """

    r = getattr(a, "resultados", None) or {}
    parametros = getattr(a, "parametros", None) or {}

    if not isinstance(r, dict):
        r = {}

    if not isinstance(parametros, dict):
        parametros = {}

    tipo = str(getattr(a, "tipo", "DCA")).upper()

    if tipo not in ("DCA", "DBCA"):
        tipo = "DCA"

    alpha = r.get(
        "alpha",
        parametros.get("alpha", 0.05)
    )

    wb = Workbook()
    wb.properties.title = f"Informe estadístico {tipo}"
    wb.properties.subject = "Análisis de diseño experimental"
    wb.properties.creator = "API de Diseño Experimental"
    wb.properties.description = (
        "Informe generado a partir de los resultados almacenados."
    )

    # 1. Portada y resumen.
    _crear_portada(wb, a, r, alpha, tipo)

    # 2. Datos originales.
    _crear_datos(wb, parametros)

    # 3. Estadística descriptiva.
    _crear_descriptivos(wb, r, tipo)

    # 4. Tabla ANOVA.
    _crear_anova(wb, r, tipo)

    # 5. Comparaciones de Tukey.
    _crear_tukey(wb, r)

    # 6. Supuestos estadísticos.
    _crear_supuestos(wb, r)

    # 7. Gráficos editables.
    _crear_graficos(wb, r, tipo)

    # 8. Interpretación y conclusiones.
    _crear_conclusiones(wb, r, tipo)

    # 9. Glosario.
    _crear_glosario(wb)

    # Orden de las pestañas.
    orden = [
        "Portada",
        "Datos",
        "Descriptivos",
        "ANOVA",
        "Tukey",
        "Supuestos",
        "Gráficos",
        "Conclusiones",
        "Glosario"
    ]

    wb._sheets = [wb[nombre] for nombre in orden]

    # Colores de pestañas.
    colores = {
        "Portada": VERDE_OSCURO,
        "Datos": AZUL,
        "Descriptivos": VERDE,
        "ANOVA": DORADO,
        "Tukey": AZUL,
        "Supuestos": DORADO,
        "Gráficos": VERDE,
        "Conclusiones": VERDE_OSCURO,
        "Glosario": GRIS,
    }

    for nombre, color in colores.items():
        wb[nombre].sheet_properties.tabColor = color

    # Al abrir, mostrar primero la portada.
    wb.active = 0

    salida = BytesIO()
    wb.save(salida)
    salida.seek(0)

    return salida
