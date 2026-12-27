"""Un MCP caído debe dar mcp-no-disponible (503), no error-interno, venga el error de httpx o de httpx2."""
import httpx
import pytest

from app.clients import mcp_sql
from app.clients.mcp_sql import McpSqlClient, _es_error_de_conexion
from app.exceptions.herramientas import McpNoDisponibleException


def _clase_de(modulo: str, nombre: str) -> type:
    """Simula la misma excepción definida en otro paquete (httpx2 / httpcore2)."""
    return type(nombre, (Exception,), {"__module__": modulo})


@pytest.mark.parametrize("error", [
    httpx.ConnectError("sin conexión"),
    _clase_de("httpx2", "ConnectError")("[Errno -2] Name or service not known"),
    _clase_de("httpcore2._exceptions", "ConnectTimeout")("tiempo"),
    ConnectionRefusedError(),
    BaseExceptionGroup("grupo", [ExceptionGroup("interno", [_clase_de("httpx2", "ConnectError")("x")])]),
])
def test_reconoce_errores_de_red(error):
    assert _es_error_de_conexion(error)


def test_reconoce_error_encadenado():
    try:
        try:
            raise _clase_de("httpx2", "ConnectError")("x")
        except Exception as interno:
            raise RuntimeError("envuelto") from interno
    except RuntimeError as e:
        assert _es_error_de_conexion(e)


@pytest.mark.parametrize("error", [ValueError("sql"), KeyError("x"), _clase_de("otro", "ConnectError")("x"),
                                   ExceptionGroup("g", [ValueError("x")])])
def test_no_confunde_otros_errores(error):
    assert not _es_error_de_conexion(error)


def test_llamar_con_mcp_caido_lanza_mcp_no_disponible(monkeypatch):
    async def caido(self, herramienta, argumentos):
        raise BaseExceptionGroup("unhandled errors in a TaskGroup", [_clase_de("httpx2", "ConnectError")("x")])

    monkeypatch.setattr(mcp_sql.McpSqlClient, "_llamar", caido)
    with pytest.raises(McpNoDisponibleException):
        McpSqlClient("http://mcp:8000/mcp").llamar("ejecutar_consulta", {"sql": "SELECT 1"})


def test_mcp_apagado_de_verdad():
    """Puerto sin nadie escuchando: error real de red de la versión instalada del SDK."""
    with pytest.raises(McpNoDisponibleException):
        McpSqlClient("http://127.0.0.1:1/mcp", timeout_segundos=10).llamar("listar_tablas", {})
