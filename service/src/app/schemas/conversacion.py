from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.utils.limpieza import limpiar


class ConversacionCreate(BaseModel):
    titulo: str | None = Field(default=None, max_length=120)

    @field_validator("titulo")
    @classmethod
    def _limpiar(cls, valor: str | None) -> str | None:
        return limpiar(valor)


class EstadoUpdate(BaseModel):
    estado: Literal["ACTIVA", "ANULADA"]


class PreguntaCreate(BaseModel):
    pregunta: str = Field(min_length=3, max_length=1000, examples=["¿Qué categoría vendió más este año?"])

    @field_validator("pregunta")
    @classmethod
    def _limpiar(cls, valor: str) -> str:
        valor = " ".join(limpiar(valor).split())
        if len(valor) < 3:
            raise ValueError("La pregunta es muy corta.")
        return valor


class ConversacionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    titulo: str
    estado: str
    creado_en: datetime
    actualizado_en: datetime
    total_mensajes: int = 0


class PasoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    orden: int
    herramienta: str
    argumentos: dict[str, Any]
    ok: bool
    resumen: str | None
    error: str | None
    milisegundos: int | None


class MensajeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    rol: str
    contenido: str
    estado: str
    modelo: str | None
    segundos: float | None
    pasos: list[PasoOut] = []
    tabla: dict[str, Any] | None
    grafico: dict[str, Any] | None
    creado_en: datetime


class ConversacionDetalle(ConversacionOut):
    mensajes: list[MensajeOut] = []
