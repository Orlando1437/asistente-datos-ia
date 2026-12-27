"""El esquema de la base, en texto compacto, para ponerlo en el prompt del agente.

Se pide al servidor MCP (listar_tablas + describir_tabla) y se guarda unos minutos: así el
modelo no gasta pasos explorando la base en cada pregunta.
"""
import time

from app.clients.mcp_sql import McpSqlClient
from app.exceptions.herramientas import McpNoDisponibleException
from app.services.herramientas import describir

DURACION_SEGUNDOS = 300
MAX_VALORES = 12  # columnas de texto con hasta 12 valores distintos: se listan en el esquema
_cache: dict = {"texto": None, "motor": None, "hasta": 0.0}


def obtener(mcp: McpSqlClient) -> tuple[str, str]:
    """Devuelve (motor, esquema en texto)."""
    if _cache["texto"] and time.monotonic() < _cache["hasta"]:
        return _cache["motor"], _cache["texto"]
    lista = mcp.llamar("listar_tablas", {})
    if not lista.ok:
        raise McpNoDisponibleException(f"El servidor de datos no pudo listar las tablas: {lista.error}")
    lineas = []
    for tabla in lista.datos.get("tablas", []):
        detalle = mcp.llamar("describir_tabla", {"tabla": tabla["nombre"]})
        if detalle.ok:
            lineas.append(describir(detalle.datos) + _valores(mcp, detalle.datos))
    motor = lista.datos.get("motor", "SQL")
    _cache.update(texto="\n".join(lineas), motor=motor, hasta=time.monotonic() + DURACION_SEGUNDOS)
    return motor, _cache["texto"]


def _valores(mcp: McpSqlClient, detalle: dict) -> str:
    """Valores posibles de las columnas de texto con pocos valores (categorías, estados, canales...).

    Sin esto el modelo adivina: escribe 'laptops' cuando el valor es 'Laptops' y la consulta
    devuelve 0 filas sin dar error (medido en evals/).
    """
    textos = []
    for columna in detalle.get("columnas", []):
        nombre = columna["nombre"]
        if "TEXT" not in columna["tipo"].upper() and "CHAR" not in columna["tipo"].upper():
            continue
        if nombre.startswith("fecha"):
            continue
        columna_sql, tabla_sql = (n.replace('"', '""') for n in (nombre, detalle["nombre"]))
        # Los nombres vienen del esquema de la base (no del usuario), van entre comillas
        # escapadas y el servidor MCP solo acepta lecturas.
        sql = f'SELECT DISTINCT "{columna_sql}" FROM "{tabla_sql}" ORDER BY 1 LIMIT {MAX_VALORES + 1}'  # nosec B608
        r = mcp.llamar("ejecutar_consulta", {"sql": sql})
        if r.ok and len(r.datos.get("filas", [])) <= MAX_VALORES:
            valores = ", ".join(f"'{f[0]}'" for f in r.datos["filas"] if f[0] is not None)
            textos.append(f"{nombre}: {valores}")
    return f"\n    valores → {'; '.join(textos)}" if textos else ""


def limpiar_cache() -> None:
    _cache.update(texto=None, motor=None, hasta=0.0)
