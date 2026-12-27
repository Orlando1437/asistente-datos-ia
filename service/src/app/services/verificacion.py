"""Control contra cifras inventadas: los números de la respuesta tienen que haber salido de algún lado.

El prompt ya pide que toda cifra salga de una consulta, pero un modelo de 8B a veces responde
"el monitor más vendido tuvo 125 unidades" sin haber consultado nada. Aquí se comparan los números
de la respuesta con los de la pregunta, el historial y los resultados de las herramientas.
"""
import re

# 3,531,633.55 · 1.249,00 · 13.22 · 634 · 2026. Los signos y el "S/" no importan.
_NUMERO = re.compile(r"\d(?:[\d.,]*\d)?")


def _lecturas(texto: str) -> list[str]:
    """Formas posibles de un número escrito: "1.249,00" puede ser 1249.00; "1,249" puede ser 1249 o 1.249."""
    ingles = texto.replace(",", "")                          # 3,531,633.55 → 3531633.55
    latino = texto.replace(".", "").replace(",", ".")        # 1.249,00 → 1249.00
    return [n for n in dict.fromkeys((ingles, latino)) if n.count(".") <= 1]


def _numeros(texto: str) -> list[list[str]]:
    return [lect for n in _NUMERO.findall(texto or "") if (lect := _lecturas(n))]


def _respaldado(numero: str, fuentes: list[float]) -> bool:
    valor = float(numero)
    decimales = len(numero.split(".")[1]) if "." in numero else 0
    # Redondear es válido: 13.2207 en la consulta y 13.22 en la respuesta. También 403504 frente a 403504.15.
    tolerancia = 0.5 * 10 ** -decimales + 1e-9
    return any(abs(valor - f) <= tolerancia for f in fuentes)


def sin_respaldo(respuesta: str, fuentes: list[str]) -> list[str]:
    """Números de la respuesta (de 2 cifras o más) que no aparecen en ninguna fuente.

    Los de una sola cifra se ignoran: citas como [1], "los 3 primeros", meses.
    """
    conocidos = [float(n) for texto in fuentes for lecturas in _numeros(texto) for n in lecturas]
    faltan: list[str] = []
    for lecturas in _numeros(respuesta):
        n = lecturas[0]
        if len(n.replace(".", "").lstrip("0")) < 2 or n in faltan:
            continue
        if not any(_respaldado(x, conocidos) for x in lecturas):
            faltan.append(n)
    return faltan
