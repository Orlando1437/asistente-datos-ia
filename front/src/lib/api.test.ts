import { describe, expect, it } from 'vitest'
import { ApiError, crearParserSse, leerEventos } from '@/lib/api'
import { aplicarEvento, turnoNuevo } from '@/lib/turnos'
import type { EventoRespuesta } from '@/types'

const flujo = [
  'event: paso\ndata: {"orden":1,"herramienta":"ejecutar_consulta","argumentos":{"sql":"SELECT categoría"}}\n\n',
  'event: paso_fin\ndata: {"orden":1,"herramienta":"ejecutar_consulta","argumentos":{},"ok":true,"resumen":"12 filas","error":null,"milisegundos":34}\n\n',
  'event: respuesta\ndata: {"texto":"**Laptops** vendió más: año 2026"}\n\n',
].join('')

function parsear(trozos: string[]) {
  const eventos: EventoRespuesta[] = []
  const alimentar = crearParserSse((e) => eventos.push(e))
  trozos.forEach(alimentar)
  return eventos
}

const enFlujo = (trozos: Uint8Array[]) =>
  new ReadableStream<Uint8Array>({
    start(control) {
      trozos.forEach((t) => control.enqueue(t))
      control.close()
    },
  })

describe('parser SSE', () => {
  const esperado = parsear([flujo])

  it('lee los eventos completos', () => {
    expect(esperado.map((e) => e.evento)).toEqual(['paso', 'paso_fin', 'respuesta'])
    expect(esperado[2].datos).toEqual({ texto: '**Laptops** vendió más: año 2026' })
  })

  it('da lo mismo con el texto cortado en dos por cualquier punto', () => {
    for (let i = 0; i <= flujo.length; i++) {
      expect(parsear([flujo.slice(0, i), flujo.slice(i)])).toEqual(esperado)
    }
  })

  it('da lo mismo carácter a carácter y con CRLF', () => {
    expect(parsear([...flujo])).toEqual(esperado)
    expect(parsear([...flujo.replaceAll('\n', '\r\n')])).toEqual(esperado)
  })

  it('no emite un evento sin cerrar e ignora comentarios y eventos desconocidos', () => {
    expect(parsear(['event: respuesta\ndata: {"texto":"a"}\n'])).toEqual([])
    expect(parsear([': ping\n\nevent: otro\ndata: {}\n\n'])).toEqual([])
  })

  it('falla con un ApiError si el JSON está mal formado', () => {
    expect(() => parsear(['event: tabla\ndata: {\n\n'])).toThrow(ApiError)
  })

  it('reconstruye tildes partidas a mitad de byte', async () => {
    const bytes = new TextEncoder().encode(flujo)
    const eventos: EventoRespuesta[] = []
    const terminado = await leerEventos(
      enFlujo([...bytes].map((b) => new Uint8Array([b]))),
      (e) => eventos.push(e),
    )
    expect(eventos).toEqual(esperado)
    expect(terminado).toBe(false)
  })

  it('termina con el evento error', async () => {
    const texto = 'event: error\ndata: {"codigo":"x","titulo":"Ollama apagado","detalle":"d"}\n\n'
    const eventos: EventoRespuesta[] = []
    const terminado = await leerEventos(enFlujo([new TextEncoder().encode(texto)]), (e) =>
      eventos.push(e),
    )
    expect(terminado).toBe(true)
    expect(eventos).toHaveLength(1)
  })
})

describe('turno del asistente', () => {
  it('pasa el paso de en curso a terminado sin duplicarlo', () => {
    const [inicio, fin, respuesta] = parsear([flujo])
    const enCurso = aplicarEvento(turnoNuevo('a'), inicio)
    expect(enCurso.pasos).toMatchObject([{ orden: 1, enCurso: true }])

    const listo = aplicarEvento(aplicarEvento(enCurso, fin), respuesta)
    expect(listo.pasos).toMatchObject([{ orden: 1, enCurso: false, resumen: '12 filas' }])
    expect(listo.pasos).toHaveLength(1)
    expect(listo.contenido).toContain('Laptops')
  })
})
