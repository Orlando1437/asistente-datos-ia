import { renderToStaticMarkup } from 'react-dom/server'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { Trace } from '@/components/trace/Trace'
import type { PasoVista } from '@/lib/turnos'

// Sin navegador no hay `matchMedia`: se simula el tamaño de la pantalla.
const pantalla = vi.hoisted(() => ({ chica: false }))
vi.mock('@/hooks/usePantallaChica', () => ({ usePantallaChica: () => pantalla.chica }))

const paso = (orden: number, ok = true): PasoVista => ({
  orden,
  herramienta: 'ejecutar_consulta',
  argumentos: { sql: 'SELECT 1' },
  enCurso: false,
  ok,
  resumen: '5 filas',
  milisegundos: 400,
})

const render = (respondido: boolean, pasos = [paso(1), paso(2)]) =>
  renderToStaticMarkup(<Trace pasos={pasos} activo={!respondido} respondido={respondido} />)

describe('traza en pantallas chicas', () => {
  beforeEach(() => {
    pantalla.chica = true
  })

  it('con la respuesta queda plegada en un resumen que se puede abrir', () => {
    const html = render(true)
    expect(html).toContain('<button')
    expect(html).toContain('aria-expanded="false"')
    expect(html).toContain('2 pasos')
    expect(html).toContain('800 ms')
    expect(html).not.toContain('Consultar los datos')
  })

  it('avisa en el resumen si algún paso falló', () => {
    expect(render(true, [paso(1, false), paso(2)])).toContain('1 con error')
  })

  it('mientras el agente trabaja está abierta y sin botón de plegar', () => {
    const html = render(false)
    expect(html).toContain('Consultar los datos')
    expect(html).not.toContain('Traza del agente</span>')
  })

  it('oculta el nombre técnico en la fila del paso', () => {
    expect(render(false)).toMatch(/max-sm:hidden"[^>]*>ejecutar_consulta</)
  })
})

describe('traza en escritorio', () => {
  it('sigue siempre abierta y con el texto de antes', () => {
    pantalla.chica = false
    const html = render(true)
    expect(html).toContain('Consultar los datos')
    expect(html).toContain('800 ms en herramientas')
    expect(html).not.toContain('Traza del agente</span>')
  })
})
