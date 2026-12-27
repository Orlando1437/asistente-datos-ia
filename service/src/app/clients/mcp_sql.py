"""Cliente MCP del servidor de datos (mcp-sql-explorer en modo Streamable HTTP).

Aquí este proyecto es el CLIENTE de MCP: descubre las herramientas del servidor y las llama.
El servidor es de solo lectura (valida el SQL antes de ejecutarlo), así que el agente no
puede modificar datos aunque el modelo lo intente.

El SDK de MCP es asíncrono; la API usa endpoints síncronos (convención del proyecto), así que
cada llamada abre su propio ciclo con asyncio.run. El servidor no guarda estado entre
peticiones (stateless), por eso conectarse en cada llamada es válido.
"""
import asyncio

from mcp import Client

from app.exceptions.herramientas import McpNoDisponibleException


class ResultadoHerramienta:
    def __init__(self, ok: bool, datos: dict | None = None, error: str | None = None):
        self.ok = ok
        self.datos = datos or {}
        self.error = error


class McpSqlClient:
    def __init__(self, url: str, timeout_segundos: float = 30):
        self.url = url
        self.timeout = timeout_segundos

    def llamar(self, herramienta: str, argumentos: dict) -> ResultadoHerramienta:
        """Ejecuta una herramienta. Un error de la herramienta (SQL inválido) NO es una excepción:
        se devuelve con ok=False para que el agente lo vea y pueda corregir la consulta."""
        try:
            resultado = asyncio.run(asyncio.wait_for(self._llamar(herramienta, argumentos), self.timeout))
        except (OSError, TimeoutError, asyncio.TimeoutError) as e:
            raise McpNoDisponibleException() from e
        except Exception as e:  # el SDK envuelve los errores de conexión en sus propias excepciones
            if _es_error_de_conexion(e):
                raise McpNoDisponibleException() from e
            raise
        if resultado.is_error:
            texto = " ".join(getattr(c, "text", "") for c in resultado.content).strip()
            return ResultadoHerramienta(False, error=texto.removeprefix(f"Error executing tool {herramienta}: "))
        return ResultadoHerramienta(True, datos=resultado.structured_content or {})

    def estado(self) -> dict:
        try:
            nombres = asyncio.run(asyncio.wait_for(self._nombres(), 5))
        except Exception:
            return {"status": "no disponible", "url": self.url}
        return {"status": "ok", "herramientas": nombres}

    async def _llamar(self, herramienta: str, argumentos: dict):
        async with Client(self.url) as cliente:
            return await cliente.call_tool(herramienta, argumentos)

    async def _nombres(self) -> list[str]:
        async with Client(self.url) as cliente:
            return [t.name for t in (await cliente.list_tools()).tools]


_ERRORES_DE_RED = {"ConnectError", "ConnectTimeout", "ReadTimeout", "WriteTimeout", "PoolTimeout", "TimeoutException",
                   "RemoteProtocolError"}


def _es_error_de_conexion(e: BaseException) -> bool:
    """Error de red al hablar con el MCP: suelto, encadenado o dentro de un ExceptionGroup (anyio).

    Se reconoce por el nombre de la clase y no por `isinstance(e, httpx.ConnectError)`: según la versión, el SDK de MCP
    usa `httpx` o `httpx2` y cada uno tiene sus propias clases.
    """
    if isinstance(e, (OSError, TimeoutError)):  # ConnectionError, socket.gaierror ("Name or service not known")
        return True
    modulo = type(e).__module__.split(".")[0]
    if type(e).__name__ in _ERRORES_DE_RED and modulo.startswith(("httpx", "httpcore")):
        return True
    if isinstance(e, BaseExceptionGroup):
        return any(_es_error_de_conexion(x) for x in e.exceptions)
    return e.__cause__ is not None and _es_error_de_conexion(e.__cause__)
