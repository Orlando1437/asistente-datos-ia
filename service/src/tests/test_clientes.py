"""Clientes de MCP, RAG y Ollama, sin red (transportes y cliente MCP simulados), y manejadores de error."""
import asyncio
from types import SimpleNamespace

import httpx
import pytest
from fastapi import Request
from sqlalchemy.exc import IntegrityError

from app.clients import mcp_sql
from app.clients.ollama import OllamaClient
from app.clients.rag import RagClient
from app.dependencies import database, servicios
from app.exceptions.handlers import integrity_error_handler
from app.exceptions.herramientas import McpNoDisponibleException
from app.exceptions.llm import OllamaNoDisponibleException, RespuestaLlmInvalidaException


def _mcp_falso(monkeypatch, resultado=None, error=None, lento=False):
    class Falso:
        def __init__(self, url):
            pass

        async def __aenter__(self):
            if error:
                raise error
            return self

        async def __aexit__(self, *_):
            return False

        async def call_tool(self, *_):
            if lento:
                await asyncio.sleep(5)
            return resultado

        async def list_tools(self):
            return SimpleNamespace(tools=[SimpleNamespace(name="listar_tablas")])

    monkeypatch.setattr(mcp_sql, "Client", Falso)
    return mcp_sql.McpSqlClient("http://mcp/mcp", 0.2)


def test_mcp_resultado_y_error_de_la_herramienta(monkeypatch):
    bien = SimpleNamespace(is_error=False, structured_content={"filas": []}, content=[])
    assert _mcp_falso(monkeypatch, bien).llamar("ejecutar_consulta", {}).datos == {"filas": []}
    mal = SimpleNamespace(is_error=True, structured_content=None,
                          content=[SimpleNamespace(text="Error executing tool ejecutar_consulta: no such column: x")])
    r = _mcp_falso(monkeypatch, mal).llamar("ejecutar_consulta", {})
    assert not r.ok and r.error == "no such column: x"


# Los errores HTTP del SDK (httpx2) se prueban en test_mcp_conexion.py.
@pytest.mark.parametrize("error", [ConnectionError(), ExceptionGroup("g", [ConnectionError()])])
def test_mcp_sin_conexion(monkeypatch, error):
    with pytest.raises(McpNoDisponibleException):
        _mcp_falso(monkeypatch, error=error).llamar("listar_tablas", {})


def test_mcp_tiempo_agotado_y_error_desconocido(monkeypatch):
    with pytest.raises(McpNoDisponibleException):
        _mcp_falso(monkeypatch, lento=True).llamar("ejecutar_consulta", {})
    with pytest.raises(ValueError):
        _mcp_falso(monkeypatch, error=ValueError("otro")).llamar("listar_tablas", {})


def test_mcp_estado(monkeypatch):
    assert _mcp_falso(monkeypatch).estado() == {"status": "ok", "herramientas": ["listar_tablas"]}
    assert _mcp_falso(monkeypatch, error=ConnectionError()).estado()["status"] == "no disponible"


def _rag(respuesta):
    def manejador(request):
        if isinstance(respuesta, Exception):
            raise respuesta
        return respuesta

    return RagClient("http://rag", transport=httpx.MockTransport(manejador))


def test_rag():
    bien = httpx.Response(200, json={"data": {"respuesta": "12 meses", "fuentes": [
        {"documento": "b.md"}, {"documento": "a.md"}, {"documento": "a.md"}]}})
    assert _rag(bien).preguntar("¿garantía?")["fuentes"] == ["a.md", "b.md"]
    assert "respondió 500: boom" in _rag(httpx.Response(500, text="boom")).preguntar("x")["error"]
    assert "503" in _rag(httpx.Response(503, json={"detail": "caído"})).preguntar("x")["error"]
    assert _rag(httpx.ConnectError("x")).preguntar("x")["ok"] is False
    assert _rag(bien).estado() == {"status": "ok"}
    assert _rag(httpx.Response(500)).estado() == {"status": "degradado"}
    assert _rag(httpx.ConnectError("x")).estado() == {"status": "no disponible"}


@pytest.mark.parametrize("respuesta,excepcion", [
    (httpx.ReadTimeout("x"), OllamaNoDisponibleException),
    (httpx.ConnectError("x"), OllamaNoDisponibleException),
    (httpx.Response(500, json={"error": "sin memoria"}), OllamaNoDisponibleException),
    (httpx.Response(500, text="no es json"), OllamaNoDisponibleException),
    (httpx.Response(200, text="<html>"), RespuestaLlmInvalidaException),
])
def test_ollama_errores(respuesta, excepcion):
    def manejador(request):
        if isinstance(respuesta, Exception):
            raise respuesta
        return respuesta

    with pytest.raises(excepcion):
        OllamaClient("http://o", "m", transport=httpx.MockTransport(manejador)).chat([])


def test_ollama_estado():
    def estado(respuesta):
        return OllamaClient("http://o", "qwen3", transport=httpx.MockTransport(lambda r: respuesta)).estado()["status"]

    assert estado(httpx.Response(200, json={"models": [{"name": "qwen3:latest"}]})) == "ok"
    assert estado(httpx.Response(200, json={"models": []})) == "falta el modelo"
    assert estado(httpx.Response(500)) == "no disponible"


def test_errores_del_framework_e_integridad(client):
    assert client.get("/no-existe").json()["detail"] == "La ruta solicitada no existe."
    assert client.delete("/api/conversaciones/1").status_code == 405
    original = SimpleNamespace(diag=SimpleNamespace(constraint_name="uq_pasos_orden"))
    peticion = Request({"type": "http", "path": "/x", "headers": [], "query_string": b""})
    r = integrity_error_handler(peticion, IntegrityError("sql", {}, original))
    assert r.status_code == 409 and b"Ya existe" in r.body
    r = integrity_error_handler(peticion, IntegrityError("sql", {}, Exception()))
    assert r.status_code == 409 and b"No se pudo guardar" in r.body


def test_dependencias():
    sesion = database.get_db()
    assert next(sesion) is not None
    sesion.close()
    for fabrica in (servicios.get_ollama, servicios.get_mcp):
        assert fabrica() is fabrica()
    servicios.get_rag()
    assert servicios.get_abrir_sesion() is not None
