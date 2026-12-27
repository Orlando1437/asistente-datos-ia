# Contrato de la API (backend ↔ frontend)

Base: `http://localhost:8035` (en el frontend: `VITE_API_URL`). Todo en JSON, textos en español.

- Éxito: `{ "success": true, "message": "...", "data": ... }`
- Error (RFC 9457, `application/problem+json`):
  `{ "type", "title", "status", "detail", "instance", "success": false, "message", "data" }`.
  Mostrar `title` como encabezado y `detail` como texto.

## Tipos

```ts
type Conversacion = {
  id: number
  titulo: string                 // la primera pregunta, recortada a 80 caracteres
  estado: "ACTIVA" | "ANULADA"
  creado_en: string              // ISO 8601 con zona (UTC)
  actualizado_en: string
  total_mensajes: number
}

type Paso = {                    // una llamada a una herramienta durante la respuesta
  orden: number                  // 1, 2, 3...
  herramienta: "listar_tablas" | "describir_tabla" | "ejecutar_consulta"
             | "consultar_documentos" | "mostrar_grafico"
  argumentos: Record<string, unknown>   // ej. { "sql": "SELECT ..." }
  ok: boolean
  resumen: string | null         // ej. "12 filas", "5 tablas", "Gráfico de barras"
  error: string | null           // mensaje si ok = false (el agente puede reintentar)
  milisegundos: number | null
}

type Tabla = { columnas: string[]; filas: unknown[][]; truncado: boolean }

type Grafico = {
  tipo: "barras" | "lineas"
  titulo: string
  eje_x: string                  // nombre de la columna para el eje X
  series: string[]               // columnas numéricas a dibujar (1 a 3)
  datos: Record<string, string | number | null>[]   // filas como objetos { columna: valor }
}

type Mensaje = {
  id: number
  rol: "usuario" | "asistente"
  contenido: string              // texto (Markdown simple: negritas, listas)
  estado: "COMPLETO" | "ERROR"
  modelo: string | null          // solo asistente, ej. "qwen3:8b"
  segundos: number | null        // solo asistente: tiempo total de la respuesta
  pasos: Paso[]                  // solo asistente
  tabla: Tabla | null            // resultado de la última consulta útil
  grafico: Grafico | null
  creado_en: string
}

type ConversacionDetalle = Conversacion & { mensajes: Mensaje[] }
```

## Endpoints

| Método y ruta | Cuerpo | Respuesta |
|---|---|---|
| `GET /health` | – | `{ status: "ok"\|"degradado", database, ollama: {status, modelo}, mcp: {status}, rag: {status} }` (sin envoltura) |
| `GET /api/conversaciones?limit=50&offset=0` | – | `data: { items: Conversacion[], total, limit, offset }` (solo ACTIVA, la más reciente primero) |
| `POST /api/conversaciones` | `{ "titulo"?: string }` | 201, `data: Conversacion` |
| `GET /api/conversaciones/{id}` | – | `data: ConversacionDetalle` (mensajes en orden) |
| `PATCH /api/conversaciones/{id}/estado` | `{ "estado": "ANULADA" \| "ACTIVA" }` | `data: Conversacion` (anular = quitar del historial; no se borra) |
| `GET /api/sugerencias` | – | `data: string[]` (preguntas de ejemplo para la pantalla inicial) |
| `POST /api/conversaciones/{id}/mensajes` | `{ "pregunta": string }` (3 a 1000 caracteres) | **`text/event-stream`** (ver abajo) |

Errores previos al streaming (conversación inexistente → 404, pregunta inválida → 422) llegan como JSON RFC 9457 normal.

## Streaming de una respuesta (`POST /api/conversaciones/{id}/mensajes`)

Server-Sent Events. Como es POST, el frontend lo lee con `fetch` + `response.body.getReader()`
(no con `EventSource`). Cada evento:

```
event: <nombre>
data: <JSON en una línea>

```

| Evento | `data` | Cuándo |
|---|---|---|
| `inicio` | `{ mensaje_usuario: Mensaje }` | Al empezar (la pregunta ya quedó guardada). |
| `paso` | `{ orden, herramienta, argumentos }` | El agente empieza a usar una herramienta. |
| `paso_fin` | `Paso` | Terminó esa herramienta (con `ok`, `resumen`, `error`, `milisegundos`). |
| `tabla` | `Tabla` | Hay una tabla de resultados para mostrar. |
| `grafico` | `Grafico` | El agente pidió un gráfico. |
| `respuesta` | `{ texto }` | Texto final de la respuesta. |
| `fin` | `{ mensaje: Mensaje }` | Mensaje del asistente completo y guardado. Último evento. |
| `error` | `{ codigo, titulo, detalle }` | Falló algo (Ollama apagado, tiempo agotado…). Último evento. |

Si el cliente se desconecta antes de `fin` (por ejemplo, con «Detener»), la API deja de ejecutar el agente al terminar
la operación en curso y guarda el mensaje del asistente con estado `ERROR` («La respuesta se detuvo antes de terminar.»).

Los `id` y `offset` fuera del rango de un entero de 32 bits dan 422.

Orden típico: `inicio` → (`paso` → `paso_fin`)×N → `tabla`? → `grafico`? → `respuesta` → `fin`.
