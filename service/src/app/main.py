from fastapi import Depends, FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.clients.mcp_sql import McpSqlClient
from app.clients.ollama import OllamaClient
from app.clients.rag import RagClient
from app.core.config import APP_NAME, CORS_ORIGINS
from app.dependencies.database import get_db
from app.dependencies.servicios import get_mcp, get_ollama, get_rag
from app.exceptions.base import AppException
from app.exceptions.handlers import (
    app_exception_handler,
    generic_exception_handler,
    http_exception_handler,
    integrity_error_handler,
    validation_exception_handler,
)
from app.routers import conversaciones

app = FastAPI(
    title=APP_NAME,
    description=(
        "Asistente de datos con IA: un agente con LLM local (Ollama) que consulta la base de datos "
        "a través de un servidor MCP y responde con texto, tabla y gráfico, mostrando cada paso. "
        "Los errores siguen el RFC 9457."
    ),
    version="1.0.0",
    redirect_slashes=False,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,  # no hay cookies ni sesiones
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_exception_handler(AppException, app_exception_handler)
app.add_exception_handler(StarletteHTTPException, http_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(IntegrityError, integrity_error_handler)
app.add_exception_handler(Exception, generic_exception_handler)

app.include_router(conversaciones.router)


@app.get("/", tags=["Estado"], summary="Servicio activo")
def raiz():
    return {"message": f"{APP_NAME} funcionando"}


@app.get("/health", tags=["Estado"], summary="Estado del servicio y de sus dependencias")
def health(
    db: Session = Depends(get_db),
    ollama: OllamaClient = Depends(get_ollama),
    mcp: McpSqlClient = Depends(get_mcp),
    rag: RagClient | None = Depends(get_rag),
):
    db.execute(text("SELECT 1"))
    estados = {"ollama": ollama.estado(), "mcp": mcp.estado(),
               "rag": rag.estado() if rag else {"status": "desactivado"}}
    sanos = estados["ollama"]["status"] == "ok" and estados["mcp"]["status"] == "ok"
    return {"status": "ok" if sanos else "degradado", "database": "ok", **estados}
