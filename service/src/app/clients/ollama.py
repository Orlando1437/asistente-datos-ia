"""Cliente HTTP de Ollama con soporte de herramientas (tool calling).

POST /api/chat recibe los mensajes y la lista de herramientas (JSON Schema). El modelo responde
con texto o con `tool_calls`: [{"function": {"name": ..., "arguments": {...}}}]. Quien llama
ejecuta las herramientas y le devuelve los resultados como mensajes con rol "tool".
"""
import re

import httpx

from app.exceptions.llm import (
    ModeloNoDisponibleException,
    OllamaNoDisponibleException,
    RespuestaLlmInvalidaException,
)

# Algunos modelos (como Qwen3) pueden devolver su "razonamiento" entre <think>...</think>.
_RAZONAMIENTO = re.compile(r"<think>.*?</think>", re.DOTALL)


class OllamaClient:
    def __init__(
        self,
        url: str,
        modelo: str,
        timeout_segundos: float = 120,
        temperatura: float = 0.1,
        transport: httpx.BaseTransport | None = None,  # solo para pruebas (httpx.MockTransport)
    ):
        self.url = url
        self.modelo = modelo
        self.temperatura = temperatura
        self._http = httpx.Client(
            base_url=url, timeout=httpx.Timeout(timeout_segundos, connect=5), transport=transport
        )

    def chat(self, mensajes: list[dict], herramientas: list[dict] | None = None) -> dict:
        """Devuelve {"contenido": str, "llamadas": [{"nombre": str, "argumentos": dict}]}."""
        cuerpo = {
            "model": self.modelo,
            "messages": mensajes,
            "stream": False,
            "think": False,  # respuesta directa, sin el modo "razonamiento"
            "options": {"temperature": self.temperatura},
        }
        if herramientas:
            cuerpo["tools"] = herramientas
        datos = self._post("/api/chat", cuerpo)
        try:
            mensaje = datos["message"]
            contenido = _RAZONAMIENTO.sub("", mensaje.get("content") or "").strip()
            llamadas = [
                {"nombre": t["function"]["name"], "argumentos": t["function"].get("arguments") or {}}
                for t in mensaje.get("tool_calls") or []
            ]
        except (KeyError, TypeError, AttributeError) as e:
            raise RespuestaLlmInvalidaException() from e
        for llamada in llamadas:
            if not isinstance(llamada["argumentos"], dict):
                raise RespuestaLlmInvalidaException("El modelo pidió una herramienta con argumentos inválidos.")
        return {"contenido": contenido, "llamadas": llamadas}

    def estado(self) -> dict:
        """Para /health: si Ollama responde y si el modelo está descargado."""
        try:
            r = self._http.get("/api/tags", timeout=5)
            r.raise_for_status()
            instalados = {m.get("name", "") for m in r.json().get("models", [])}
        except (httpx.HTTPError, ValueError):
            return {"status": "no disponible", "modelo": self.modelo}
        nombre = self.modelo if ":" in self.modelo else f"{self.modelo}:latest"
        return {"status": "ok" if nombre in instalados else "falta el modelo", "modelo": self.modelo}

    def _post(self, ruta: str, cuerpo: dict) -> dict:
        try:
            r = self._http.post(ruta, json=cuerpo)
        except httpx.TimeoutException as e:
            raise OllamaNoDisponibleException(
                "Ollama tardó demasiado en responder. Prueba de nuevo o usa un modelo más pequeño."
            ) from e
        except httpx.HTTPError as e:
            raise OllamaNoDisponibleException() from e

        if r.status_code == 404:  # Ollama responde 404 cuando el modelo no está descargado
            raise ModeloNoDisponibleException(cuerpo["model"])
        if r.status_code >= 400:
            raise OllamaNoDisponibleException(f"Ollama respondió con error {r.status_code}: {_error(r)}")
        try:
            return r.json()
        except ValueError as e:
            raise RespuestaLlmInvalidaException() from e


def _error(r: httpx.Response) -> str:
    try:
        return str(r.json().get("error", r.text))[:300]
    except ValueError:
        return r.text[:300]
