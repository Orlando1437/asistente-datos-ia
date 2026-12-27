from collections.abc import AsyncIterator, Iterator
from typing import Annotated

import anyio
from fastapi import APIRouter, Depends, Path
from fastapi.responses import StreamingResponse
from starlette.concurrency import iterate_in_threadpool, run_in_threadpool
from sqlalchemy.orm import Session

from app.clients.mcp_sql import McpSqlClient
from app.clients.ollama import OllamaClient
from app.clients.rag import RagClient
from app.core.responses import ApiResponse, ok
from app.dependencies.database import get_db
from app.dependencies.servicios import get_abrir_sesion, get_mcp, get_ollama, get_rag
from app.schemas.conversacion import ConversacionCreate, EstadoUpdate, PreguntaCreate
from app.services import conversacion_service
from app.services.prompts import SUGERENCIAS
from app.utils.pagination import PaginationParams, paginated_result

router = APIRouter(prefix="/api", tags=["Conversaciones"])

# Rango de un entero de PostgreSQL: fuera de él la consulta fallaba con un 500.
IdConversacion = Annotated[int, Path(ge=-(2**31), le=2**31 - 1)]


@router.get("/sugerencias", response_model=ApiResponse, summary="Preguntas de ejemplo")
def sugerencias():
    return ok(SUGERENCIAS)


@router.get("/conversaciones", response_model=ApiResponse, summary="Listar conversaciones",
            description="Conversaciones activas, de la más reciente a la más antigua.")
def listar(pag: PaginationParams = Depends(), db: Session = Depends(get_db)):
    items, total = conversacion_service.listar(db, pag.limit, pag.offset)
    return ok(paginated_result(items, total, pag.limit, pag.offset))


@router.post("/conversaciones", response_model=ApiResponse, status_code=201, summary="Crear conversación")
def crear(datos: ConversacionCreate, db: Session = Depends(get_db)):
    return ok(conversacion_service.crear(db, datos.titulo), "Conversación creada correctamente")


@router.get("/conversaciones/{id_conversacion}", response_model=ApiResponse, summary="Ver conversación",
            description="La conversación con todos sus mensajes, la traza de cada respuesta, tablas y gráficos.")
def obtener(id_conversacion: IdConversacion, db: Session = Depends(get_db)):
    return ok(conversacion_service.detalle(db, id_conversacion))


@router.patch("/conversaciones/{id_conversacion}/estado", response_model=ApiResponse,
              summary="Activar o anular conversación",
              description="Una conversación ANULADA sale del historial. No se borra nada.")
def cambiar_estado(id_conversacion: IdConversacion, datos: EstadoUpdate, db: Session = Depends(get_db)):
    conversacion = conversacion_service.cambiar_estado(db, id_conversacion, datos.estado)
    mensaje = "Conversación activada correctamente" if datos.estado == "ACTIVA" else "Conversación anulada correctamente"
    return ok(conversacion, mensaje)


@router.post(
    "/conversaciones/{id_conversacion}/mensajes",
    summary="Hacer una pregunta (streaming)",
    description=(
        "Responde con Server-Sent Events: inicio, paso, paso_fin, tabla, grafico, respuesta, fin "
        "(o error). Ver docs/contrato-api.md."
    ),
    responses={200: {"content": {"text/event-stream": {}}}},
)
def preguntar(
    id_conversacion: IdConversacion,
    datos: PreguntaCreate,
    # scope="function": la sesión se cierra al salir del endpoint, no al terminar el stream.
    db: Session = Depends(get_db, scope="function"),
    abrir_sesion=Depends(get_abrir_sesion),
    ollama: OllamaClient = Depends(get_ollama),
    mcp: McpSqlClient = Depends(get_mcp),
    rag: RagClient | None = Depends(get_rag),
):
    conversacion_service.validar_activa(db, id_conversacion)
    eventos = conversacion_service.preguntar(abrir_sesion, ollama, mcp, rag, id_conversacion, datos.pregunta)
    return StreamingResponse(
        _transmitir(eventos),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},  # sin buffer en proxies
    )


async def _transmitir(eventos: Iterator[str]) -> AsyncIterator[str]:
    """Si el cliente se desconecta, cierra el generador en el momento (para que guarde lo ocurrido)."""
    try:
        async for evento in iterate_in_threadpool(eventos):
            yield evento
    finally:
        with anyio.CancelScope(shield=True):
            await run_in_threadpool(eventos.close)
