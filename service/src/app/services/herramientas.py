"""Las herramientas que el agente puede usar: su definición (JSON Schema para el modelo) y su ejecución.

Cada ejecución devuelve un ResultadoPaso con dos vistas del resultado:
- `para_modelo`: texto compacto que vuelve al LLM (pocas filas, para no llenar su contexto).
- `tabla` / `grafico`: datos completos para la pantalla.
"""
import json
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from app.clients.mcp_sql import McpSqlClient
from app.clients.rag import RagClient
from app.core.config import AGENTE_FILAS_AL_MODELO, AGENTE_FILAS_TABLA

MAX_PUNTOS_GRAFICO = 60
MAX_LARGO_SQL = 20_000
MAX_SERIES = 5  # el front tiene 5 colores (--chart-1..5)
_COLUMNA_FALTANTE = re.compile(r"no such column: (?:\w+\.)?(\w+)")
_TABLA_ESQUEMA = re.compile(r"^(\w+)\((.*)\)$", re.MULTILINE)
_COMPARACION_TEXTO = re.compile(r"(?:\b\w+\.)?\b(\w+)\s*=\s*'((?:[^']|'')+)'")
MAX_VALORES_REVISADOS = 2000


def _funcion(nombre: str, descripcion: str, propiedades: dict, requeridos: list[str]) -> dict:
    return {
        "type": "function",
        "function": {
            "name": nombre,
            "description": descripcion,
            "parameters": {"type": "object", "properties": propiedades, "required": requeridos},
        },
    }


DEFINICIONES = {
    "ejecutar_consulta": _funcion(
        "ejecutar_consulta",
        "Ejecuta UNA consulta SQL de solo lectura (SELECT o WITH) y devuelve columnas y filas.",
        {"sql": {"type": "string", "description": "Un solo SELECT, sin punto y coma al final."}},
        ["sql"],
    ),
    "mostrar_grafico": _funcion(
        "mostrar_grafico",
        "Muestra al usuario un gráfico con el resultado de la ÚLTIMA consulta ejecutada.",
        {
            "tipo": {"type": "string", "enum": ["barras", "lineas"],
                     "description": "barras para comparar categorías, lineas para evolución en el tiempo"},
            "titulo": {"type": "string", "description": "Título corto del gráfico"},
            "eje_x": {"type": "string", "description": "Columna de la última consulta para el eje X"},
            "series": {"type": "array", "items": {"type": "string"},
                       "description": "Una a tres columnas numéricas de la última consulta"},
        },
        ["tipo", "titulo", "eje_x", "series"],
    ),
    "listar_tablas": _funcion("listar_tablas", "Lista las tablas de la base de datos.", {}, []),
    "describir_tabla": _funcion(
        "describir_tabla",
        "Muestra las columnas y claves foráneas de una tabla.",
        {"tabla": {"type": "string", "description": "Nombre de la tabla"}},
        ["tabla"],
    ),
    "consultar_documentos": _funcion(
        "consultar_documentos",
        "Pregunta a la base de documentos de la empresa (políticas de garantía, devoluciones, reglamento "
        "interno, viáticos). Devuelve la respuesta y los documentos usados.",
        {"pregunta": {"type": "string",
                      "description": "Solo la parte sobre políticas, en español (las cifras de ventas van por SQL)"}},
        ["pregunta"],
    ),
}


@dataclass
class ResultadoPaso:
    ok: bool
    para_modelo: str
    resumen: str | None = None
    error: str | None = None
    tabla: dict | None = None
    grafico: dict | None = None
    extra: dict = field(default_factory=dict)


def _fallo(mensaje: str) -> ResultadoPaso:
    return ResultadoPaso(ok=False, para_modelo=f"ERROR: {mensaje}", error=mensaje)


def _vacio(filas: list) -> bool:
    """Sin filas, o una sola fila con todo NULL (lo que devuelve un SUM/COUNT sin coincidencias)."""
    return not filas or (len(filas) == 1 and all(v is None for v in filas[0]))


def _plano(texto: str) -> str:
    """Sin tildes, mayúsculas ni espacios repetidos: 'Mouse  Inalámbrico' → 'mouse inalambrico'."""
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(sin_tildes.lower().split())


def _redondear(valor: Any) -> Any:
    return round(valor, 2) if isinstance(valor, float) else valor


class Herramientas:
    """Una instancia por pregunta: recuerda la última tabla para poder graficarla."""

    def __init__(self, mcp: McpSqlClient, rag: RagClient | None = None, esquema: str = ""):
        self.mcp = mcp
        self.rag = rag
        self.columnas = columnas_por_tabla(esquema)
        self.ultima_tabla: dict | None = None
        self._fallidas: set[str] = set()  # llamadas que ya fallaron en esta pregunta

    def definiciones(self) -> list[dict]:
        nombres = ["ejecutar_consulta", "mostrar_grafico", "listar_tablas", "describir_tabla"]
        if self.rag:
            nombres.append("consultar_documentos")
        return [DEFINICIONES[n] for n in nombres]

    def ejecutar(self, nombre: str, argumentos: dict) -> ResultadoPaso:
        metodo = {
            "ejecutar_consulta": self._consulta,
            "mostrar_grafico": self._grafico,
            "listar_tablas": self._listar,
            "describir_tabla": self._describir,
            "consultar_documentos": self._documentos if self.rag else None,
        }.get(nombre)
        if metodo is None:
            return _fallo(f"La herramienta '{nombre}' no existe. Usa una de: "
                          + ", ".join(d["function"]["name"] for d in self.definiciones()))
        clave = f"{nombre}:{json.dumps(argumentos, sort_keys=True, ensure_ascii=False)}"
        resultado = metodo(argumentos)
        if not resultado.ok:
            if clave in self._fallidas:
                # Los modelos pequeños a veces repiten la misma llamada fallida en bucle.
                resultado.para_modelo += (" | Ya probaste exactamente esta llamada y falló igual: NO la repitas, "
                                          "cambia el SQL según el error (revisa a qué tabla pertenece cada columna).")
            self._fallidas.add(clave)
        return resultado

    # --- herramientas --------------------------------------------------------------------------

    def _consulta(self, args: dict) -> ResultadoPaso:
        sql = str(args.get("sql") or "").strip().rstrip(";").strip()
        if not sql:
            return _fallo("Falta el argumento 'sql'.")
        if len(sql) > MAX_LARGO_SQL:
            return _fallo(f"La consulta es demasiado larga (máximo {MAX_LARGO_SQL} caracteres). Simplifícala.")
        r = self.mcp.llamar("ejecutar_consulta", {"sql": sql, "limite": AGENTE_FILAS_TABLA})
        if not r.ok:
            return _fallo((r.error or "La consulta falló.") + self._pista(r.error or ""))
        columnas = r.datos.get("columnas", [])
        filas = [[_redondear(v) for v in fila] for fila in r.datos.get("filas", [])]
        truncado = bool(r.datos.get("truncado"))
        self.ultima_tabla = {"columnas": columnas, "filas": filas, "truncado": truncado}

        muestra = filas[:AGENTE_FILAS_AL_MODELO]
        aviso = ""
        if len(filas) > len(muestra) or truncado:
            aviso = f"\n(Se muestran {len(muestra)} de {len(filas)}{'+' if truncado else ''} filas: agrupa o usa LIMIT.)"
        texto = json.dumps({"columnas": columnas, "filas": muestra}, ensure_ascii=False, default=str)
        resumen = f"{len(filas)}{'+' if truncado else ''} fila{'s' if len(filas) != 1 else ''}"
        if _vacio(filas):
            aviso += self._pista_valores(sql)
        return ResultadoPaso(ok=True, para_modelo=texto + aviso, resumen=resumen, tabla=self.ultima_tabla)

    def _pista_valores(self, sql: str) -> str:
        """Si no salió nada y el SQL compara un texto con '=', busca cómo está escrito de verdad ese valor.

        El modelo copia el nombre tal como lo dijo la persona ('Mouse inalámbrico') y en la base está
        'Mouse Inalámbrico': la comparación exacta no encuentra nada y respondía "no se vendió". Pasa más
        con preguntas por voz, que no traen mayúsculas ni tildes.
        """
        pistas = []
        for columna, literal in _COMPARACION_TEXTO.findall(sql):
            literal = literal.replace("''", "'")
            buscado = _plano(literal)
            for tabla, cols in self.columnas.items():
                if columna not in cols:
                    continue
                # tabla y columna salen del esquema real (identificadores \w+), no del modelo; el MCP solo permite SELECT.
                r = self.mcp.llamar("ejecutar_consulta", {
                    "sql": f"SELECT DISTINCT {columna} FROM {tabla}",  # nosec B608
                    "limite": MAX_VALORES_REVISADOS})
                if not r.ok:
                    continue
                valores = [str(f[0]) for f in r.datos.get("filas", []) if f and f[0] is not None]
                if literal in valores:
                    continue
                iguales = [v for v in valores if _plano(v) == buscado]
                if iguales:
                    pistas.append(f"{tabla}.{columna} se escribe '{iguales[0]}', no '{literal}'")
        if not pistas:
            return ""
        return ("\n(No salió nada porque el texto no coincide exactamente: " + "; ".join(dict.fromkeys(pistas))
                + ". Repite la consulta con el valor exacto antes de responder.)")

    def _pista(self, error: str) -> str:
        """Ante 'no such column: v.sede', dice en qué tabla está 'sede' (el error más común del modelo)."""
        m = _COLUMNA_FALTANTE.search(error)
        if not m:
            return ""
        tablas = [t for t, cols in self.columnas.items() if m.group(1) in cols]
        if not tablas:
            return f" (la columna '{m.group(1)}' no existe en ninguna tabla)"
        return f" (la columna '{m.group(1)}' está en la tabla {', '.join(tablas)}: haz JOIN con ella)"

    def _grafico(self, args: dict) -> ResultadoPaso:
        tabla = self.ultima_tabla
        if not tabla or not tabla["filas"]:
            return _fallo("Primero ejecuta una consulta que devuelva filas; el gráfico usa su resultado.")
        columnas = tabla["columnas"]
        tipo = args.get("tipo")
        eje_x = args.get("eje_x")
        series = args.get("series") or []
        if isinstance(series, str):
            series = [series]
        if not isinstance(series, list):
            return _fallo("'series' debe ser una lista de nombres de columnas.")
        if tipo not in ("barras", "lineas"):
            return _fallo("'tipo' debe ser 'barras' o 'lineas'.")
        if eje_x not in columnas:
            return _fallo(f"La columna '{eje_x}' no está en la última consulta. Columnas: {', '.join(columnas)}.")
        ancha = _pivotear(tabla, eje_x)
        if ancha:
            # Formato largo (año, canal, importe): una serie por cada canal. Es como el modelo
            # escribe el SQL casi siempre, y pedirle otra forma fallaba (medido en evals/).
            tabla, columnas = ancha, ancha["columnas"]
            series = columnas[1:]
        series = [s for s in series if s != eje_x][:MAX_SERIES]
        if not series:
            return _fallo("Indica al menos una columna numérica en 'series'.")
        for s in series:
            if s not in columnas:
                return _fallo(f"La columna '{s}' no está en la última consulta. Columnas: {', '.join(columnas)}.")
            i = columnas.index(s)
            if not all(isinstance(f[i], (int, float)) or f[i] is None for f in tabla["filas"]):
                return _fallo(f"La columna '{s}' no es numérica: no se puede graficar.")
        indices = [columnas.index(c) for c in [eje_x, *series]]
        datos = [{columnas[i]: fila[i] for i in indices} for fila in tabla["filas"][:MAX_PUNTOS_GRAFICO]]
        titulo = str(args.get("titulo") or "Resultado")[:120]
        grafico = {"tipo": tipo, "titulo": titulo, "eje_x": eje_x, "series": series, "datos": datos}
        nombre = "barras" if tipo == "barras" else "líneas"
        return ResultadoPaso(ok=True, para_modelo="Gráfico mostrado al usuario.",
                             resumen=f"Gráfico de {nombre}", grafico=grafico)

    def _listar(self, args: dict) -> ResultadoPaso:
        r = self.mcp.llamar("listar_tablas", {})
        if not r.ok:
            return _fallo(r.error or "No se pudieron listar las tablas.")
        nombres = [t["nombre"] for t in r.datos.get("tablas", [])]
        return ResultadoPaso(ok=True, para_modelo=", ".join(nombres), resumen=f"{len(nombres)} tablas")

    def _describir(self, args: dict) -> ResultadoPaso:
        tabla = str(args.get("tabla") or "").strip()
        if not tabla:
            return _fallo("Falta el argumento 'tabla'.")
        r = self.mcp.llamar("describir_tabla", {"tabla": tabla})
        if not r.ok:
            return _fallo(r.error or f"No se pudo describir la tabla '{tabla}'.")
        return ResultadoPaso(ok=True, para_modelo=describir(r.datos),
                             resumen=f"{len(r.datos.get('columnas', []))} columnas")

    def _documentos(self, args: dict) -> ResultadoPaso:
        pregunta = str(args.get("pregunta") or "").strip()
        if len(pregunta) < 3:
            return _fallo("Falta el argumento 'pregunta'.")
        r = self.rag.preguntar(pregunta)
        if not r["ok"]:
            return _fallo(r["error"])
        fuentes = r["fuentes"]
        texto = r["respuesta"] + (f"\n(Fuentes: {', '.join(fuentes)})" if fuentes else "")
        # Los documentos no tienen cifras de ventas: si la pregunta también las pide, el modelo tiende a olvidarlas.
        texto += "\n(Esto es solo lo de los documentos. Si la pregunta también pide cifras de ventas, consúltalas ahora con ejecutar_consulta.)"
        resumen = f"{len(fuentes)} documento{'s' if len(fuentes) != 1 else ''}" if fuentes else "Sin documentos"
        return ResultadoPaso(ok=True, para_modelo=texto, resumen=resumen, extra={"fuentes": fuentes})


def describir(detalle: dict) -> str:
    """Una tabla en una línea: ventas(id INTEGER PK, fecha TEXT, cliente_id INTEGER → clientes.id, ...)."""
    referencias = {}
    for fk in detalle.get("claves_foraneas", []):
        for local, remota in zip(fk["columnas"], fk["columnas_referidas"]):
            referencias[local] = f"{fk['tabla_referida']}.{remota}"
    columnas = []
    for c in detalle.get("columnas", []):
        texto = f"{c['nombre']} {c['tipo']}"
        if c.get("clave_primaria"):
            texto += " PK"
        if c["nombre"] in referencias:
            texto += f" → {referencias[c['nombre']]}"
        columnas.append(texto)
    return f"{detalle.get('nombre')}({', '.join(columnas)})"


def columnas_por_tabla(esquema: str) -> dict[str, set[str]]:
    """{'ventas': {'id', 'fecha', ...}} a partir del texto compacto de describir()."""
    return {tabla: {c.strip().split(" ")[0] for c in cols.split(",") if c.strip()}
            for tabla, cols in _TABLA_ESQUEMA.findall(esquema)}


def _pivotear(tabla: dict, eje_x: str) -> dict | None:
    """[x, categoría, valor] → [x, valor_cat1, valor_cat2...] si hay pocas categorías; si no, None."""
    columnas, filas = tabla["columnas"], tabla["filas"]
    otras = [i for i, c in enumerate(columnas) if c != eje_x]
    if len(columnas) != 3 or len(otras) != 2:
        return None
    def numerica(i):
        return all(isinstance(f[i], (int, float)) or f[i] is None for f in filas)
    texto = [i for i in otras if not numerica(i)]
    numero = [i for i in otras if numerica(i)]
    if len(texto) != 1 or len(numero) != 1:
        return None
    x, cat, val = columnas.index(eje_x), texto[0], numero[0]
    categorias = list(dict.fromkeys(str(f[cat]) for f in filas))
    if len(categorias) > MAX_SERIES:
        return None
    por_x: dict = {}
    for f in filas:
        por_x.setdefault(f[x], {})[str(f[cat])] = f[val]
    return {"columnas": [eje_x, *categorias],
            "filas": [[vx, *(vals.get(c) for c in categorias)] for vx, vals in por_x.items()]}
