import type {
  Conversacion,
  ConversacionDetalle,
  EventoRespuesta,
  ListaConversaciones,
  Salud,
} from '@/types'

export const API_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8035').replace(/\/+$/, '')

/** Error de la API con el formato RFC 9457 (title + detail). */
export class ApiError extends Error {
  readonly titulo: string
  readonly detalle: string
  readonly status: number | null

  constructor(titulo: string, detalle: string, status: number | null = null) {
    super(`${titulo}: ${detalle}`)
    this.name = 'ApiError'
    this.titulo = titulo
    this.detalle = detalle
    this.status = status
  }
}

export function comoApiError(error: unknown): ApiError {
  if (error instanceof ApiError) return error
  return new ApiError('Algo salió mal', error instanceof Error ? error.message : String(error))
}

export function esCancelacion(error: unknown): boolean {
  return error instanceof DOMException && error.name === 'AbortError'
}

async function errorDeRespuesta(respuesta: Response): Promise<ApiError> {
  const cuerpo = (await respuesta.json().catch(() => null)) as Record<string, unknown> | null
  const texto = (valor: unknown) => (typeof valor === 'string' && valor ? valor : null)
  return new ApiError(
    texto(cuerpo?.title) ?? `Error ${respuesta.status}`,
    texto(cuerpo?.detail) ?? texto(cuerpo?.message) ?? 'El servidor no pudo completar la solicitud.',
    respuesta.status,
  )
}

async function pedir(ruta: string, init?: RequestInit): Promise<Response> {
  try {
    return await fetch(`${API_URL}${ruta}`, init)
  } catch (error) {
    if (esCancelacion(error)) throw error
    throw new ApiError(
      'Sin conexión con el servidor',
      `No se pudo conectar con ${API_URL}. Comprueba que el backend esté encendido.`,
    )
  }
}

async function pedirDatos<T>(ruta: string, init?: RequestInit): Promise<T> {
  const respuesta = await pedir(ruta, {
    ...init,
    headers: init?.body ? { 'Content-Type': 'application/json' } : undefined,
  })
  if (!respuesta.ok) throw await errorDeRespuesta(respuesta)
  const cuerpo = (await respuesta.json().catch(() => null)) as { data?: T } | null
  if (cuerpo?.data === undefined) {
    throw new ApiError('Respuesta no válida', 'El servidor respondió con un formato inesperado.')
  }
  return cuerpo.data
}

export const api = {
  /** `/health` no lleva sobre. Se lee el cuerpo aunque el estado HTTP sea de error. */
  async salud(signal?: AbortSignal): Promise<Salud> {
    const respuesta = await pedir('/health', { signal })
    const cuerpo = (await respuesta.json().catch(() => null)) as Salud | null
    if (!cuerpo?.ollama || !cuerpo.mcp) throw await errorDeRespuesta(respuesta)
    return cuerpo
  },

  conversaciones: (signal?: AbortSignal) =>
    pedirDatos<ListaConversaciones>('/api/conversaciones?limit=50&offset=0', { signal }),

  conversacion: (id: number, signal?: AbortSignal) =>
    pedirDatos<ConversacionDetalle>(`/api/conversaciones/${id}`, { signal }),

  crearConversacion: (titulo: string, signal?: AbortSignal) =>
    pedirDatos<Conversacion>('/api/conversaciones', {
      method: 'POST',
      body: JSON.stringify({ titulo }),
      signal,
    }),

  anularConversacion: (id: number) =>
    pedirDatos<Conversacion>(`/api/conversaciones/${id}/estado`, {
      method: 'PATCH',
      body: JSON.stringify({ estado: 'ANULADA' }),
    }),

  sugerencias: (signal?: AbortSignal) => pedirDatos<string[]>('/api/sugerencias', { signal }),
}

const EVENTOS = new Set<string>([
  'inicio',
  'paso',
  'paso_fin',
  'tabla',
  'grafico',
  'respuesta',
  'fin',
  'error',
])

/**
 * Parser incremental de Server-Sent Events. Acepta trozos cortados en cualquier punto
 * y emite cada evento cuando llega la línea en blanco que lo cierra.
 */
export function crearParserSse(alEvento: (evento: EventoRespuesta) => void) {
  let buffer = ''
  let nombre = ''
  let datos: string[] = []

  function procesarLinea(linea: string) {
    if (linea === '') {
      if (datos.length && EVENTOS.has(nombre)) {
        let json: unknown
        try {
          json = JSON.parse(datos.join('\n'))
        } catch {
          throw new ApiError('Respuesta no válida', `El evento «${nombre}» llegó mal formado.`)
        }
        alEvento({ evento: nombre, datos: json } as EventoRespuesta)
      }
      nombre = ''
      datos = []
      return
    }
    if (linea.startsWith(':')) return
    const separador = linea.indexOf(':')
    const campo = separador === -1 ? linea : linea.slice(0, separador)
    const valor = separador === -1 ? '' : linea.slice(separador + 1).replace(/^ /, '')
    if (campo === 'event') nombre = valor
    else if (campo === 'data') datos.push(valor)
  }

  return (trozo: string) => {
    buffer += trozo
    // Un «\r» final puede ser la mitad de un «\r\n»: se espera al siguiente trozo.
    const retenido = buffer.endsWith('\r') ? '\r' : ''
    const lineas = buffer.slice(0, buffer.length - retenido.length).split(/\r\n|\r|\n/)
    buffer = lineas.pop()! + retenido
    lineas.forEach(procesarLinea)
  }
}

/** Lee el cuerpo SSE hasta `fin` o `error`. Devuelve `false` si se cortó antes. */
export async function leerEventos(
  cuerpo: ReadableStream<Uint8Array>,
  alEvento: (evento: EventoRespuesta) => void,
): Promise<boolean> {
  let terminado = false
  const alimentar = crearParserSse((evento) => {
    if (terminado) return
    terminado = evento.evento === 'fin' || evento.evento === 'error'
    alEvento(evento)
  })
  const lector = cuerpo.getReader()
  const decodificador = new TextDecoder()
  try {
    while (!terminado) {
      const { done, value } = await lector.read()
      if (done) break
      alimentar(decodificador.decode(value, { stream: true }))
    }
  } finally {
    lector.cancel().catch(() => {})
  }
  return terminado
}

export async function enviarPregunta(
  conversacionId: number,
  pregunta: string,
  signal: AbortSignal,
  alEvento: (evento: EventoRespuesta) => void,
): Promise<void> {
  const respuesta = await pedir(`/api/conversaciones/${conversacionId}/mensajes`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
    body: JSON.stringify({ pregunta }),
    signal,
  })
  if (!respuesta.ok) throw await errorDeRespuesta(respuesta)
  if (!respuesta.body) throw new ApiError('Respuesta vacía', 'El servidor no envió contenido.')

  const cortada = new ApiError(
    'La respuesta se interrumpió',
    'Se perdió la conexión antes de terminar. Vuelve a intentarlo.',
  )
  try {
    if (!(await leerEventos(respuesta.body, alEvento))) throw cortada
  } catch (error) {
    if (esCancelacion(error) || error instanceof ApiError) throw error
    throw cortada
  }
}
