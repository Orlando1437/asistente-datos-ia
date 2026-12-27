from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.mensaje import Mensaje


class Paso(Base):
    """Una llamada a una herramienta durante una respuesta: la traza del agente."""

    __tablename__ = "pasos"
    __table_args__ = (UniqueConstraint("id_mensaje", "orden"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    id_mensaje: Mapped[int] = mapped_column(ForeignKey("mensajes.id"))
    orden: Mapped[int] = mapped_column(Integer)
    herramienta: Mapped[str] = mapped_column(String(50))
    argumentos: Mapped[dict] = mapped_column(JSONB)
    ok: Mapped[bool] = mapped_column(Boolean)
    resumen: Mapped[str | None] = mapped_column(String(200))
    error: Mapped[str | None] = mapped_column(Text)
    milisegundos: Mapped[int | None] = mapped_column(Integer)

    mensaje: Mapped["Mensaje"] = relationship(back_populates="pasos")
