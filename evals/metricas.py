"""Métricas del agente. Funciones puras: no llaman a la API ni a la base.

La idea clave: el valor correcto no se escribe a mano, sale del SQL de referencia; aquí solo se
comprueba si la respuesta del agente lo contiene.
"""
import re
import unicodedata

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
FRASES_SIN_DATOS = ("no hay", "no se registr", "no existe", "no tengo", "no cuento", "no dispon",
                    "no contiene", "no se encontr", "no incluye", "sin datos", "no se puede", "no es posible",
                    "no tiene informacion", "no hay informacion", "no se tiene")
_NUMERO = re.compile(r"\d[\d.,]*")
_MULTIPLICADORES = {"millones": 1e6, "millon": 1e6, "mil": 1e3}


def normalizar(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFD", str(texto).lower())
    return " ".join("".join(c for c in sin_tildes if unicodedata.category(c) != "Mn").split())


def numeros(texto: str) -> list[float]:
    """Todos los números que podría querer decir la respuesta.

    "1.307" puede ser 1307 (miles con punto) o 1.307; "39,5" puede ser 39.5 o 395. Se devuelven
    todas las lecturas posibles y se acepta si alguna coincide. "2.38 millones" → 2 380 000.
    """
    candidatos = []
    for m in _NUMERO.finditer(texto):
        token = m.group().rstrip(".,")
        siguiente = texto[m.end():m.end() + 10].strip().lower()
        multiplicador = next((v for k, v in _MULTIPLICADORES.items() if siguiente.startswith(k)), 1)
        for lectura in _lecturas(token):
            candidatos.append(lectura)
            if multiplicador != 1:
                candidatos.append(lectura * multiplicador)
    return candidatos


def _lecturas(token: str) -> set[float]:
    lecturas = set()
    for miles, decimal in ((",", "."), (".", ",")):
        partes = token.split(decimal)
        if len(partes) > 2:
            continue
        entera = partes[0].replace(miles, "")
        if not entera.isdigit():
            continue
        if len(partes) == 2 and not partes[1].isdigit():
            continue
        lecturas.add(float(entera + ("." + partes[1] if len(partes) == 2 else "")))
    return lecturas


def contiene_numero(respuesta: str, esperado: float, tolerancia: float = 0.005, tolerancia_abs: float | None = None) -> bool:
    for n in numeros(respuesta):
        if tolerancia_abs is not None:
            if abs(n - esperado) <= tolerancia_abs:
                return True
        elif abs(n - esperado) <= abs(esperado) * tolerancia + 1e-9:
            return True
    return False


def contiene_texto(respuesta: str, esperado: str) -> bool:
    texto = normalizar(respuesta)
    if normalizar(esperado) in texto:
        return True
    mes = re.fullmatch(r"(\d{4})-(\d{2})", str(esperado))
    return bool(mes) and MESES[int(mes.group(2)) - 1] in texto


def dice_que_no_hay_datos(respuesta: str) -> bool:
    texto = normalizar(respuesta)
    return any(frase in texto for frase in FRASES_SIN_DATOS)


def calificar(caso: dict, resultado: dict, esperado: dict | None) -> dict:
    """resultado = {"respuesta", "pasos": [Paso], "grafico": bool, "error": str|None}.
    esperado = {columna: valor} de la primera fila del SQL de referencia."""
    respuesta = resultado.get("respuesta") or ""
    pasos = resultado.get("pasos") or []
    errores_sql = sum(1 for p in pasos if p["herramienta"] == "ejecutar_consulta" and not p["ok"])
    fila = {"pasos": len(pasos), "errores_sql": errores_sql, "grafico_ok": None, "fallos": []}

    if resultado.get("error"):
        fila.update(correcto=False, fallos=[f"error: {resultado['error']}"])
        return fila
    if caso.get("tipo") == "sin_datos":
        fila["correcto"] = dice_que_no_hay_datos(respuesta)
        if not fila["correcto"]:
            fila["fallos"].append("no dijo que faltan los datos")
        return fila

    for chequeo in caso.get("comprobar", []):
        valor = esperado[chequeo["columna"]]
        if isinstance(valor, (int, float)):
            ok = contiene_numero(respuesta, valor, chequeo.get("tolerancia", 0.005), chequeo.get("tolerancia_abs"))
        else:
            ok = contiene_texto(respuesta, valor)
        if not ok:
            fila["fallos"].append(f"falta {chequeo['columna']}={_mostrar(valor)}")
    if caso.get("grafico"):
        fila["grafico_ok"] = bool(resultado.get("grafico"))
        if not fila["grafico_ok"]:
            fila["fallos"].append("no mostró gráfico")
    fila["correcto"] = not fila["fallos"]
    return fila


def _mostrar(valor):
    return round(valor, 2) if isinstance(valor, float) else valor


def percentil(valores: list[float], p: float) -> float | None:
    if not valores:
        return None
    orden = sorted(valores)
    k = (len(orden) - 1) * p / 100
    piso = int(k)
    techo = min(piso + 1, len(orden) - 1)
    return round(orden[piso] + (orden[techo] - orden[piso]) * (k - piso), 2)


def resumir(filas: list[dict]) -> dict:
    def tasa(valores):
        utiles = [v for v in valores if v is not None]
        return round(sum(utiles) / len(utiles), 3) if utiles else None

    con_error_sql = [f for f in filas if f.get("errores_sql")]
    tiempos = [f["segundos"] for f in filas if f.get("segundos") is not None]
    return {
        "casos": len(filas),
        "exactitud": tasa([f["correcto"] for f in filas]),
        "graficos": tasa([f.get("grafico_ok") for f in filas]),
        "pasos_promedio": round(sum(f["pasos"] for f in filas) / len(filas), 2) if filas else None,
        "con_error_sql": len(con_error_sql),
        # De las preguntas donde el SQL falló alguna vez, en cuántas el agente se corrigió y acertó.
        "recuperacion_de_errores": tasa([f["correcto"] for f in con_error_sql]),
        "segundos_p50": percentil(tiempos, 50),
        "segundos_p95": percentil(tiempos, 95),
        "errores": sum(1 for f in filas if any(x.startswith("error:") for x in f.get("fallos", []))),
    }
