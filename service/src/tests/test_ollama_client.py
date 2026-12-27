import httpx
import pytest

from app.clients.ollama import OllamaClient
from app.exceptions.llm import (
    ModeloNoDisponibleException,
    OllamaNoDisponibleException,
    RespuestaLlmInvalidaException,
)


def cliente(manejador) -> OllamaClient:
    return OllamaClient("http://ollama", "qwen3:8b", transport=httpx.MockTransport(manejador))


def test_interpreta_llamadas_a_herramientas_y_envia_tools():
    recibido = {}

    def manejador(request):
        recibido.update(__import__("json").loads(request.content))
        return httpx.Response(200, json={"message": {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "ejecutar_consulta", "arguments": {"sql": "SELECT 1"}}}]}})

    r = cliente(manejador).chat([{"role": "user", "content": "hola"}], [{"type": "function"}])
    assert r == {"contenido": "", "llamadas": [{"nombre": "ejecutar_consulta", "argumentos": {"sql": "SELECT 1"}}]}
    assert recibido["tools"] == [{"type": "function"}] and recibido["think"] is False and recibido["stream"] is False


def test_quita_el_razonamiento():
    r = cliente(lambda req: httpx.Response(200, json={"message": {"content": "<think>mmm</think> Hola"}})).chat([])
    assert r == {"contenido": "Hola", "llamadas": []}


def test_modelo_no_descargado():
    with pytest.raises(ModeloNoDisponibleException):
        cliente(lambda req: httpx.Response(404, json={"error": "model not found"})).chat([])


def test_ollama_apagado():
    def manejador(request):
        raise httpx.ConnectError("sin conexión")

    with pytest.raises(OllamaNoDisponibleException):
        cliente(manejador).chat([])


@pytest.mark.parametrize("cuerpo", [{"nada": 1}, {"message": {"tool_calls": [{"function": {"name": "x", "arguments": "texto"}}]}}])
def test_respuesta_invalida(cuerpo):
    with pytest.raises(RespuestaLlmInvalidaException):
        cliente(lambda req: httpx.Response(200, json=cuerpo)).chat([])


def test_estado():
    def manejador(request):
        return httpx.Response(200, json={"models": [{"name": "qwen3:8b"}]})

    assert cliente(manejador).estado() == {"status": "ok", "modelo": "qwen3:8b"}
