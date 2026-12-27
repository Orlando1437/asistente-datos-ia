from app.core.config import MCP_URL
from app.exceptions.base import ServicioNoDisponibleException


class McpNoDisponibleException(ServicioNoDisponibleException):
    codigo = "mcp-no-disponible"
    titulo = "El servidor de datos no está disponible"
    mensaje = f"No se pudo conectar con el servidor MCP de la base de datos en {MCP_URL}."
