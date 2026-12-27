import os
from pathlib import Path

from dotenv import load_dotenv

# En local se lee src/.env; en Docker las variables vienen de docker-compose.yml.
# No pisa variables que ya existan (así las pruebas pueden usar otra base).
load_dotenv(Path(__file__).resolve().parents[2] / ".env")


def _requerida(nombre: str) -> str:
    valor = os.getenv(nombre)
    if not valor:
        raise RuntimeError(f"Falta la variable de entorno {nombre} (ver src/.env.example)")
    return valor


def _con_driver(url: str) -> str:
    """Acepta el enlace "postgresql://..." y le pone el driver psycopg."""
    for prefijo in ("postgres://", "postgresql://"):
        if url.startswith(prefijo):
            return "postgresql+psycopg://" + url.removeprefix(prefijo)
    return url


DATABASE_URL: str = _con_driver(_requerida("DATABASE_URL"))

APP_NAME: str = os.getenv("APP_NAME", "asistente-datos-ia")
CORS_ORIGINS: list[str] = [
    o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5175").split(",") if o.strip()
]

# --- Ollama (LLM local) ---------------------------------------------------------------------
OLLAMA_URL: str = os.getenv("OLLAMA_URL", "http://localhost:11435").rstrip("/")
OLLAMA_MODELO: str = os.getenv("OLLAMA_MODELO", "qwen3:8b")
OLLAMA_TIMEOUT_SEGUNDOS: float = float(os.getenv("OLLAMA_TIMEOUT_SEGUNDOS", "120"))
OLLAMA_TEMPERATURA: float = float(os.getenv("OLLAMA_TEMPERATURA", "0.1"))

# --- Servidor MCP (mcp-sql-explorer en modo HTTP) ---------------------------------------------
MCP_URL: str = os.getenv("MCP_URL", "http://localhost:8099/mcp")
MCP_TIMEOUT_SEGUNDOS: float = float(os.getenv("MCP_TIMEOUT_SEGUNDOS", "30"))

# --- RAG (rag-api-ollama), opcional -------------------------------------------------------------
# Vacío = la herramienta de documentos no se ofrece al modelo.
RAG_URL: str = os.getenv("RAG_URL", "").rstrip("/")
RAG_TIMEOUT_SEGUNDOS: float = float(os.getenv("RAG_TIMEOUT_SEGUNDOS", "60"))

# --- Límites del agente ------------------------------------------------------------------------
AGENTE_MAX_PASOS: int = int(os.getenv("AGENTE_MAX_PASOS", "6"))        # llamadas a herramientas por pregunta
AGENTE_MAX_SEGUNDOS: float = float(os.getenv("AGENTE_MAX_SEGUNDOS", "180"))
AGENTE_FILAS_AL_MODELO: int = int(os.getenv("AGENTE_FILAS_AL_MODELO", "40"))  # el resto solo va a la pantalla
AGENTE_FILAS_TABLA: int = int(os.getenv("AGENTE_FILAS_TABLA", "200"))
AGENTE_TURNOS_HISTORIAL: int = int(os.getenv("AGENTE_TURNOS_HISTORIAL", "4"))  # preguntas anteriores de contexto

DEFAULT_PAGE_LIMIT: int = int(os.getenv("DEFAULT_PAGE_LIMIT", "50"))
MAX_PAGE_LIMIT: int = int(os.getenv("MAX_PAGE_LIMIT", "200"))

# Base del campo "type" de los errores RFC 9457 (cada error tiene su sección en ese documento).
ERRORES_URL_BASE: str = os.getenv(
    "ERRORES_URL_BASE", "https://github.com/Orlando1437/asistente-datos-ia/blob/main/docs/errores.md"
)
