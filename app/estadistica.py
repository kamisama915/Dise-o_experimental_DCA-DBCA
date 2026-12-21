import numpy as np
from scipy import stats


class ErrorEstadistico(Exception):
    """Los datos tienen forma válida pero no permiten calcular el análisis."""


def _r(x, d=6):
    """Número seguro para JSON (None si no es finito)."""
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return round(x, d) if np.isfinite(x) else None


def _descriptivos(nombres, filas):
    return [{"tratamiento": n, "n": len(g), "media": _r(np.mean(g)),
             "desv_est": _r(np.std(g, ddof=1)), "minimo": _r(np.min(g)), "maximo": _r(np.max(g)),
             "q1": _r(np.percentile(g, 25)), "mediana": _r(np.median(g)), "q3": _r(np.percentile(g, 75))}
            for n, g in zip(nombres, filas)]


def _tukey(nombres, medias, ns, cme, gl_e, alpha):
    """Comparaciones por pares de Tukey (Tukey-Kramer si hay n desiguales)."""
    k = len(nombres)
    q_crit = stats.studentized_range.ppf(1 - alpha, k, gl_e)
    salida = []
    for i in range(k):
        for j in range(i + 1, k):
            dif = medias[i] - medias[j]
            ee = np.sqrt(cme / 2 * (1 / ns[i] + 1 / ns[j]))
            q = abs(dif) / ee
            p = stats.studentized_range.sf(q, k, gl_e)
            salida.append({"comparacion": f"{nombres[i]} - {nombres[j]}", "diferencia": _r(dif),
                           "error_estandar": _r(ee), "q": _r(q), "p_valor": _r(p, 8),
                           "hsd": _r(q_crit * ee), "significativo": bool(p < alpha)})
    return salida


def _supuestos(residuos, grupos, alpha):
    sw = stats.shapiro(residuos) if len(residuos) >= 3 else None
    sup = {"normalidad": {
        "prueba": "Shapiro-Wilk (residuos)",
        "estadistico": _r(sw.statistic) if sw else None,
        "p_valor": _r(sw.pvalue, 8) if sw else None,
        "cumple": bool(sw.pvalue > alpha) if sw else None}}
    if grupos is not None:  # Levene solo aplica con repeticiones por grupo (DCA)
        lv = stats.levene(*grupos, center="median")
        sup["homogeneidad"] = {
            "prueba": "Levene (varianzas iguales)", "estadistico": _r(lv.statistic),
            "p_valor": _r(lv.pvalue, 8),
            "cumple": bool(lv.pvalue > alpha) if np.isfinite(lv.pvalue) else None}
    return sup


def _conclusion(p, alpha, extra=""):
    if p < alpha:
        txt = (f"Se rechaza H0 (p = {p:.4f} < α = {alpha}): hay diferencias significativas "
               f"entre al menos dos tratamientos. Revise las comparaciones de Tukey para saber cuáles.")
    else:
        txt = (f"No se rechaza H0 (p = {p:.4f} ≥ α = {alpha}): no hay evidencia de "
               f"diferencias significativas entre los tratamientos.")
    return txt + extra


def _marcar_grupos(desc, medias, comps):
    """Letras de agrupación de Tukey: tratamientos con la misma letra no difieren significativamente."""
    k, sig, idx = len(desc), {}, 0
    for i in range(k):
        for j in range(i + 1, k):
            sig[(i, j)] = sig[(j, i)] = comps[idx]["significativo"]
            idx += 1
    orden = sorted(range(k), key=lambda i: -medias[i])
    tramos = []
    for a in range(k):
        b = a
        while b + 1 < k and all(not sig[(orden[x], orden[b + 1])] for x in range(a, b + 1)):
            b += 1
        if not tramos or b > tramos[-1][1]:
            tramos.append((a, b))
    letras = [""] * k
    for n, (a, b) in enumerate(tramos):
        for pos in range(a, b + 1):
            letras[orden[pos]] += chr(97 + n)
    for d, l in zip(desc, letras):
        d["grupo"] = l


def _interpretacion(desc, tuk, sup, p, alpha, extra=()):
    """Frases en lenguaje simple para quien no domina la estadística."""
    por_media = sorted(desc, key=lambda d: -d["media"])
    out = []
    if p < alpha:
        out.append(f"El tratamiento con mayor media fue {por_media[0]['tratamiento']} ({por_media[0]['media']:.2f}) "
                   f"y el de menor media fue {por_media[-1]['tratamiento']} ({por_media[-1]['media']:.2f}).")
        dif = [c["comparacion"].replace(" - ", " y ") for c in tuk if c["significativo"]]
        igual = [c["comparacion"].replace(" - ", " y ") for c in tuk if not c["significativo"]]
        out.append("Según Tukey, difieren de forma significativa: " + "; ".join(dif) + ".")
        if igual:
            out.append("No se detectó diferencia entre: " + "; ".join(igual) + ".")
    else:
        out.append("Con este nivel de significancia no se puede afirmar que los tratamientos den resultados distintos: "
                   "las diferencias observadas pueden deberse al azar.")
    for clave, nombre in (("normalidad", "normalidad de los residuos"), ("homogeneidad", "igualdad de varianzas")):
        s = sup.get(clave)
        if s and s["cumple"] is not None:
            out.append(f"Se cumple el supuesto de {nombre} (p = {s['p_valor']:.4f})." if s["cumple"]
                       else f"No se cumple el supuesto de {nombre} (p = {s['p_valor']:.4f}): interprete el ANOVA con cautela.")
    return out + list(extra)


def dca(grupos: dict[str, list[float]], alpha: float = 0.05) -> dict:
    """ANOVA de un Diseño Completamente al Azar."""
    nombres = list(grupos.keys())
    arreglos = [np.array(v, dtype=float) for v in grupos.values()]
    k = len(arreglos)
    n_i = np.array([len(g) for g in arreglos])
    N = int(n_i.sum())

    todos = np.concatenate(arreglos)
    gm = todos.mean()
    medias = np.array([g.mean() for g in arreglos])

    sct = ((todos - gm) ** 2).sum()
    sctr = (n_i * (medias - gm) ** 2).sum()
    sce = sct - sctr

    gl_tr, gl_e, gl_t = k - 1, N - k, N - 1
    cmtr, cme = sctr / gl_tr, sce / gl_e
    if cme < 1e-12:
        raise ErrorEstadistico(
            "La varianza del error es cero (observaciones idénticas dentro de cada "
            "tratamiento); no se puede calcular el estadístico F")

    F = cmtr / cme
    p_valor = stats.f.sf(F, gl_tr, gl_e)
    residuos = np.concatenate([g - g.mean() for g in arreglos])

    desc = _descriptivos(nombres, arreglos)
    tuk = _tukey(nombres, medias, n_i, cme, gl_e, alpha)
    sup = _supuestos(residuos, arreglos, alpha)
    _marcar_grupos(desc, medias, tuk)
    return {
        "sct": float(sct), "sctr": float(sctr), "sce": float(sce),
        "gl_tr": gl_tr, "gl_e": gl_e, "gl_t": gl_t,
        "cmtr": float(cmtr), "cme": float(cme), "F": float(F), "p_valor": float(p_valor),
        "alpha": alpha, "n_tratamientos": k, "n_observaciones": N, "media_general": _r(gm),
        "f_critico": _r(stats.f.ppf(1 - alpha, gl_tr, gl_e)),
        "r_cuadrado": _r(sctr / sct) if sct > 0 else None,
        "coeficiente_variacion": _r(np.sqrt(cme) / abs(gm) * 100) if gm != 0 else None,
        "descriptivos": desc, "supuestos": sup, "comparaciones_tukey": tuk,
        "interpretacion": _interpretacion(desc, tuk, sup, p_valor, alpha),
        "conclusion": _conclusion(p_valor, alpha),
    }


def dbca(grupos: dict[str, list[float]], bloques: list[str] | None = None, alpha: float = 0.05) -> dict:
    """ANOVA de un Diseño de Bloques Completos al Azar (filas = tratamientos, columnas = bloques)."""
    nombres = list(grupos.keys())
    Y = np.array(list(grupos.values()), dtype=float)
    t, b = Y.shape
    bloques = bloques or [f"B{i + 1}" for i in range(b)]

    gm = Y.mean()
    mt, mb = Y.mean(axis=1), Y.mean(axis=0)

    sct = ((Y - gm) ** 2).sum()
    sctr = b * ((mt - gm) ** 2).sum()
    scb = t * ((mb - gm) ** 2).sum()
    sce = sct - sctr - scb

    gl_tr, gl_b, gl_e, gl_t = t - 1, b - 1, (t - 1) * (b - 1), t * b - 1
    cmtr, cmb, cme = sctr / gl_tr, scb / gl_b, sce / gl_e
    if cme < 1e-12:
        raise ErrorEstadistico(
            "La varianza del error es cero (los datos se ajustan exactamente al modelo "
            "aditivo de tratamientos y bloques); no se puede calcular el estadístico F")

    F_tr, F_b = cmtr / cme, cmb / cme
    p_tr = stats.f.sf(F_tr, gl_tr, gl_e)
    p_b = stats.f.sf(F_b, gl_b, gl_e)
    residuos = (Y - mt[:, None] - mb[None, :] + gm).ravel()
    er = ((b - 1) * cmb + b * (t - 1) * cme) / ((t * b - 1) * cme)  # eficiencia relativa frente a un DCA

    extra = f" El efecto de los bloques {'es' if p_b < alpha else 'no es'} significativo (p = {p_b:.4f})."
    desc = _descriptivos(nombres, list(Y))
    tuk = _tukey(nombres, mt, [b] * t, cme, gl_e, alpha)
    sup = _supuestos(residuos, None, alpha)
    _marcar_grupos(desc, mt, tuk)
    extra_i = [(f"Agrupar en bloques fue útil: este diseño es {er:.1f} veces más preciso que uno completamente al azar." if er > 1
                else "Agrupar en bloques no mejoró la precisión frente a un diseño completamente al azar."),
               f"El efecto de los bloques {'es' if p_b < alpha else 'no es'} significativo (p = {p_b:.4f})."]
    return {
        "sct": float(sct), "sctr": float(sctr), "scb": float(scb), "sce": float(sce),
        "gl_tr": gl_tr, "gl_b": gl_b, "gl_e": gl_e, "gl_t": gl_t,
        "cmtr": float(cmtr), "cmb": float(cmb), "cme": float(cme),
        "F_tratamientos": float(F_tr), "p_valor_tratamientos": float(p_tr),
        "F_bloques": float(F_b), "p_valor_bloques": float(p_b),
        "alpha": alpha, "n_tratamientos": t, "n_bloques": b, "n_observaciones": t * b,
        "media_general": _r(gm),
        "f_critico": _r(stats.f.ppf(1 - alpha, gl_tr, gl_e)),
        "r_cuadrado": _r((sctr + scb) / sct) if sct > 0 else None,
        "coeficiente_variacion": _r(np.sqrt(cme) / abs(gm) * 100) if gm != 0 else None,
        "eficiencia_relativa": _r(er),
        "descriptivos": desc,
        "medias_bloques": [{"bloque": nb, "media": _r(m)} for nb, m in zip(bloques, mb)],
        "supuestos": sup, "comparaciones_tukey": tuk,
        "interpretacion": _interpretacion(desc, tuk, sup, p_tr, alpha, extra_i),
        "conclusion": _conclusion(p_tr, alpha, extra),
    }
