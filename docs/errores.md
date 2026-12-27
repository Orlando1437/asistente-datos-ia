# Errores de la API (RFC 9457)

Los errores se devuelven como **Problem Details** ([RFC 9457](https://www.rfc-editor.org/rfc/rfc9457)) con el tipo de contenido `application/problem+json`:

```json
{
  "type": "https://github.com/Orlando1437/asistente-datos-ia/blob/main/docs/errores.md#conversacion-no-encontrada",
  "title": "Conversación no encontrada",
  "status": 404,
  "detail": "La conversación 15 no existe.",
  "instance": "/api/conversaciones/15",
  "success": false,
  "message": "La conversación 15 no existe.",
  "data": null
}
```

| Campo | Qué es |
|---|---|
| `type` | Identifica el tipo de error: apunta a la sección de este documento. |
| `title` | Nombre corto del tipo de error (siempre igual para el mismo `type`). |
| `status` | Código HTTP. |
| `detail` | Explicación de este caso concreto, para mostrar al usuario. |
| `instance` | Ruta que produjo el error. |
| `success`, `message`, `data` | Extensiones: mantienen el formato `{success, message, data}` de las respuestas exitosas. |

**Errores dentro del streaming.** `POST /api/conversaciones/{id}/mensajes` responde `200` y envía eventos SSE. Si algo falla
después de empezar (Ollama se cae, se agota el tiempo), no puede cambiar el código HTTP: envía un evento
`error` con `{codigo, titulo, detalle}`, donde `codigo` es una de las secciones de abajo, y guarda el mensaje con estado `ERROR`.

Los errores propios del framework (ruta inexistente, método no permitido, error interno) usan `"type": "about:blank"`.

---

## datos-invalidos

**422.** Algún dato de la petición no cumple las reglas (pregunta de menos de 3 o más de 1000 caracteres, estado no permitido…). `detail` indica el primer campo con problema; `data.errores` trae la lista completa.

## conversacion-no-encontrada

**404.** No existe una conversación con ese `id`.

## conversacion-anulada

**409.** La conversación está anulada y no acepta mensajes nuevos. Se puede reactivar con `PATCH /api/conversaciones/{id}/estado` y `{"estado": "ACTIVA"}`.

## no-encontrado

**404.** Recurso no encontrado (genérico).

## conflicto

**409.** Los datos chocan con una restricción de la base de datos.

## ollama-no-disponible

**503.** No se pudo conectar con Ollama en `OLLAMA_URL`. Revisar que el contenedor esté arriba.

## modelo-no-disponible

**503.** Ollama responde pero el modelo `OLLAMA_MODELO` no está descargado: `docker exec <contenedor-ollama> ollama pull qwen3:8b`.

## respuesta-llm-invalida

**502.** El modelo devolvió algo que no se puede usar (por ejemplo, argumentos de herramienta que no son un objeto JSON).

## tiempo-agotado

**504.** El modelo tardó más de lo permitido (`OLLAMA_TIMEOUT_SEGUNDOS` por llamada o `AGENTE_MAX_SEGUNDOS` por pregunta). Suele pasar con un modelo grande sin GPU.

## mcp-no-disponible

**503.** No se pudo conectar con el servidor MCP de datos en `MCP_URL` (contenedor `asistente-mcp`). Los errores de SQL **no** usan este código: vuelven al modelo como resultado de la herramienta para que corrija la consulta.

## error-interno

Solo dentro del streaming (evento `error`): falló algo no previsto al generar la respuesta. El detalle queda en el registro de la API, no se envía al cliente.

## servicio-no-disponible

**503.** Un servicio externo no respondió (genérico).
