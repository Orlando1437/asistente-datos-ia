from functools import lru_cache

from app.clients.mcp_sql import McpSqlClient
from app.clients.ollama import OllamaClient
from app.clients.rag import RagClient
from app.core.config import (
    MCP_TIMEOUT_SEGUNDOS,
    MCP_URL,
    OLLAMA_MODELO,
    OLLAMA_TEMPERATURA,
    OLLAMA_TIMEOUT_SEGUNDOS,
    OLLAMA_URL,
    RAG_TIMEOUT_SEGUNDOS,
    RAG_URL,
)
from app.core.database import SessionLocal

# Un solo cliente de cada servicio para toda la app. En las pruebas se reemplazan por simulados.


@lru_cache(maxsize=1)
def get_ollama() -> OllamaClient:
    return OllamaClient(OLLAMA_URL, OLLAMA_MODELO, OLLAMA_TIMEOUT_SEGUNDOS, OLLAMA_TEMPERATURA)


@lru_cache(maxsize=1)
def get_mcp() -> McpSqlClient:
    return McpSqlClient(MCP_URL, MCP_TIMEOUT_SEGUNDOS)


@lru_cache(maxsize=1)
def get_rag() -> RagClient | None:
    return RagClient(RAG_URL, RAG_TIMEOUT_SEGUNDOS) if RAG_URL else None


def get_abrir_sesion():
    """Fábrica de sesiones para el streaming (que corre después de que el endpoint terminó)."""
    return SessionLocal
