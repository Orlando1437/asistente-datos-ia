from app.exceptions.base import AppException, NotFoundException


class ConversacionNotFoundException(NotFoundException):
    codigo = "conversacion-no-encontrada"
    titulo = "Conversación no encontrada"

    def __init__(self, id_conversacion: int):
        super().__init__(f"No existe la conversación {id_conversacion}.", {"id_conversacion": id_conversacion})


class ConversacionAnuladaException(AppException):
    http_status = 409
    codigo = "conversacion-anulada"
    titulo = "Conversación anulada"

    def __init__(self, id_conversacion: int):
        super().__init__(
            f"La conversación {id_conversacion} está anulada. Actívala para seguir preguntando.",
            {"id_conversacion": id_conversacion},
        )
