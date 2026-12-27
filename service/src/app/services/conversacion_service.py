"""Conversaciones: guardarlas y responder una pregunta con el agente (en streaming SSE)."""
import json
import logging
import time
from collections.abc import Callable, Iterator

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.clients.mcp_sql import McpSqlClient
from app.clients.ollama import OllamaClient
from app.clients.rag import RagClient
from app.core.config import AGENTE_TURNOS_HISTORIAL
from app.exceptions.base import AppException
from app.exceptions.conversaciones import ConversacionAnuladaException, ConversacionNotFoundException
from app.models.conversacion import Conversacion
from app.models.mensaje import Mensaje
from app.models.paso import Paso
from app.schemas.conversacion import ConversacionOut, MensajeOut
from app.services import agente, esquema_service
from app.services.herramientas import Herramientas

logger = logging.getLogger(__name__)

TITULO_INICIAL = "Nueva conversación"


def crear(db: Session, titulo: str | None) -> dict:
    conversacion = Conversacion(titulo=(titulo or "").strip()[:120] or TITULO_INICIAL)
    db.add(conversacion)
    db.commit()
    return _con_total(conversacion, 0)


def listar(db: Session, limit: int, offset: int) -> tuple[list[dict], int]:
    total_mensajes = (
        select(func.count(Mensaje.id)).where(Mensaje.id_conversacion == Conversacion.id).scalar_subquery()
    )
    filtro = Conversacion.estado == "ACTIVA"
    total = db.scalar(select(func.count(Conversacion.id)).where(filtro))
    filas = db.execute(
        select(Conversacion, total_mensajes).where(filtro)
        .order_by(Conversacion.actualizado_en.desc(), Conversacion.id.desc())
        .limit(limit).offset(offset)
    ).all()
    return [_con_total(c, n) for c, n in filas], total


def obtener(db: Session, id_conversacion: int) -> Conversacion:
    conversacion = db.scalar(
        select(Conversacion).where(Conversacion.id == id_conversacion)
        .options(selectinload(Conversacion.mensajes).selectinload(Mensaje.pasos))
    )
    if conversacion is None:
        raise ConversacionNotFoundException(id_conversacion)
    return conversacion


def detalle(db: Session, id_conversacion: int) -> dict:
    conversacion = obtener(db, id_conversacion)
    datos = _con_total(conversacion, len(conversacion.mensajes))
    datos["mensajes"] = [MensajeOut.model_validate(m) for m in conversacion.mensajes]
    return datos


def cambiar_estado(db: Session, id_conversacion: int, estado: str) -> dict:
    conversacion = obtener(db, id_conversacion)
    conversacion.estado = estado
    db.commit()
    return _con_total(conversacion, len(conversacion.mensajes))


def validar_activa(db: Session, id_conversacion: int) -> None:
    """Antes de abrir el streaming: así estos errores llegan como JSON RFC 9457 normal."""
    conversacion = db.get(Conversacion, id_conversacion)
    if conversacion is None:
        raise ConversacionNotFoundException(id_conversacion)
    if conversacion.estado != "ACTIVA":
        raise ConversacionAnuladaException(id_conversacion)


def preguntar(
    abrir_sesion: Callable,
    ollama: OllamaClient,
    mcp: McpSqlClient,
    rag: RagClient | None,
    id_conversacion: int,
    pregunta: str,
) -> Iterator[str]:
    """Genera los eventos SSE de una respuesta. Abre su propia sesión de base de datos porque
    corre después de que el endpoint devolvió la respuesta (StreamingResponse).

    La sesión no retiene ninguna conexión mientras el modelo piensa (se hace commit antes): así
    muchas preguntas a la vez no agotan el pool. Si el cliente se va a la mitad (o pulsa "Detener"),
    el router cierra el generador y la respuesta queda guardada como ERROR."""
    with abrir_sesion() as db:
        conversacion = db.get(Conversacion, id_conversacion)
        historial = _historial(db, id_conversacion)
        usuario = Mensaje(id_conversacion=id_conversacion, rol="usuario", contenido=pregunta)
        db.add(usuario)
        if conversacion.titulo == TITULO_INICIAL:
            conversacion.titulo = pregunta[:80]
        conversacion.actualizado_en = func.now()
        db.commit()
        db.refresh(usuario)
        mensaje_usuario = _mensaje(usuario)
        db.commit()  # el refresh abrió otra transacción: se suelta la conexión

        inicio = time.monotonic()
        pasos: list[dict] = []
        tabla = grafico = None
        texto, estado = None, "COMPLETO"
        error = None

        def guardar(texto: str, estado: str) -> Mensaje:
            asistente = Mensaje(
                id_conversacion=id_conversacion, rol="asistente", contenido=texto, estado=estado,
                modelo=ollama.modelo, segundos=round(time.monotonic() - inicio, 2), tabla=tabla, grafico=grafico,
            )
            db.add(asistente)
            db.flush()
            for p in pasos:
                db.add(Paso(id_mensaje=asistente.id, orden=p["orden"], herramienta=p["herramienta"],
                            argumentos=p["argumentos"], ok=p["ok"], resumen=(p["resumen"] or "")[:200] or None,
                            error=p["error"], milisegundos=p["milisegundos"]))
            db.commit()
            return asistente

        try:
            yield _sse("inicio", {"mensaje_usuario": mensaje_usuario})
            motor, esquema = esquema_service.obtener(mcp)
            herramientas = Herramientas(mcp, rag, esquema)
            sistema = agente.armar_sistema(motor, esquema, rag is not None)
            for evento, datos in agente.responder(pregunta, historial, ollama, herramientas, sistema):
                if evento == "paso_fin":
                    pasos.append(datos)
                elif evento == "tabla":
                    tabla = datos
                elif evento == "grafico":
                    grafico = datos
                elif evento == "respuesta":
                    texto = datos["texto"]
                    continue  # se envía junto con el mensaje guardado, más abajo
                yield _sse(evento, datos)
        except GeneratorExit:
            guardar("La respuesta se detuvo antes de terminar.", "ERROR")
            raise
        except AppException as e:
            error = {"codigo": e.codigo, "titulo": e.titulo, "detalle": e.message}
        except Exception:
            logger.exception("Error no controlado respondiendo la conversación %s", id_conversacion)
            error = {"codigo": "error-interno", "titulo": "Error interno",
                     "detalle": "Ocurrió un error inesperado al generar la respuesta."}
        if error:
            texto, estado = error["detalle"], "ERROR"

        asistente = guardar(texto, estado)
        db.refresh(asistente)
        if error:
            yield _sse("error", error)
        else:
            mensaje = _mensaje(asistente)
            db.commit()
            yield _sse("respuesta", {"texto": texto})
            yield _sse("fin", {"mensaje": mensaje})


def _historial(db: Session, id_conversacion: int) -> list[tuple[str, str]]:
    """Las últimas preguntas con respuesta completa, para que el modelo entienda "¿y en 2025?"."""
    mensajes = db.scalars(
        select(Mensaje).where(Mensaje.id_conversacion == id_conversacion).order_by(Mensaje.id.desc())
        .limit(AGENTE_TURNOS_HISTORIAL * 2)
    ).all()[::-1]
    pares = []
    for anterior, siguiente in zip(mensajes, mensajes[1:]):
        if anterior.rol == "usuario" and siguiente.rol == "asistente" and siguiente.estado == "COMPLETO":
            pares.append((anterior.contenido, siguiente.contenido))
    return pares[-AGENTE_TURNOS_HISTORIAL:]


def _con_total(conversacion: Conversacion, total: int) -> dict:
    datos = ConversacionOut.model_validate(conversacion).model_dump()
    datos["total_mensajes"] = total
    return datos


def _mensaje(mensaje: Mensaje) -> dict:
    return MensajeOut.model_validate(mensaje).model_dump(mode="json")


def _sse(evento: str, datos: dict) -> str:
    return f"event: {evento}\ndata: {json.dumps(datos, ensure_ascii=False, default=str)}\n\n"
