from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.conversacion import Conversacion
    from app.models.paso import Paso


class Mensaje(Base):
    __tablename__ = "mensajes"
    __table_args__ = (
        CheckConstraint("rol IN ('usuario', 'asistente')", name="rol"),
        CheckConstraint("estado IN ('COMPLETO', 'ERROR')", name="estado"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    id_conversacion: Mapped[int] = mapped_column(ForeignKey("conversaciones.id"), index=True)
    rol: Mapped[str] = mapped_column(String(10))
    contenido: Mapped[str] = mapped_column(Text)
    estado: Mapped[str] = mapped_column(String(10), default="COMPLETO", server_default="COMPLETO")
    modelo: Mapped[str | None] = mapped_column(String(100))
    segundos: Mapped[float | None] = mapped_column(Float)
    # Lo que se mostró junto a la respuesta: la tabla de resultados y el gráfico (JSON).
    tabla: Mapped[dict | None] = mapped_column(JSONB)
    grafico: Mapped[dict | None] = mapped_column(JSONB)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    conversacion: Mapped["Conversacion"] = relationship(back_populates="mensajes")
    pasos: Mapped[list["Paso"]] = relationship(
        back_populates="mensaje", order_by="Paso.orden"
    )
