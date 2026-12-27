// Tipos del contrato de la API (docs/contrato-api.md).

export type EstadoConversacion = 'ACTIVA' | 'ANULADA'

export type Conversacion = {
  id: number
  titulo: string
  estado: EstadoConversacion
  creado_en: string
  actualizado_en: string
  total_mensajes: number
}

export type Herramienta =
  | 'listar_tablas'
  | 'describir_tabla'
  | 'ejecutar_consulta'
  | 'consultar_documentos'
  | 'mostrar_grafico'

export type PasoInicio = {
  orden: number
  herramienta: Herramienta
  argumentos: Record<string, unknown>
}

export type Paso = PasoInicio & {
  ok: boolean
  resumen: string | null
  error: string | null
  milisegundos: number | null
}

export type Tabla = { columnas: string[]; filas: unknown[][]; truncado: boolean }

export type Grafico = {
  tipo: 'barras' | 'lineas'
  titulo: string
  eje_x: string
  series: string[]
  datos: Record<string, string | number | null>[]
}

export type Mensaje = {
  id: number
  rol: 'usuario' | 'asistente'
  contenido: string
  estado: 'COMPLETO' | 'ERROR'
  modelo: string | null
  segundos: number | null
  pasos: Paso[]
  tabla: Tabla | null
  grafico: Grafico | null
  creado_en: string
}

export type ConversacionDetalle = Conversacion & { mensajes: Mensaje[] }

export type ListaConversaciones = {
  items: Conversacion[]
  total: number
  limit: number
  offset: number
}

export type Salud = {
  status: 'ok' | 'degradado'
  database: unknown
  ollama: { status: string; modelo?: string }
  mcp: { status: string }
  rag: { status: string }
}

export type EventoRespuesta =
  | { evento: 'inicio'; datos: { mensaje_usuario: Mensaje } }
  | { evento: 'paso'; datos: PasoInicio }
  | { evento: 'paso_fin'; datos: Paso }
  | { evento: 'tabla'; datos: Tabla }
  | { evento: 'grafico'; datos: Grafico }
  | { evento: 'respuesta'; datos: { texto: string } }
  | { evento: 'fin'; datos: { mensaje: Mensaje } }
  | { evento: 'error'; datos: { codigo: string; titulo: string; detalle: string } }
