import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { AssistantMessage } from '@/components/chat/AssistantMessage'
import { DataTable } from '@/components/results/DataTable'
import { turnoNuevo } from '@/lib/turnos'
import type { Herramienta } from '@/types'

// Datos extremos que rompieron la pantalla. Sin navegador no se puede medir el ancho:
// se comprueba que cada texto sin espacios pueda partirse.
const largo = 'sin_espacios_'.repeat(20)

/** Clases del elemento que contiene el texto. */
function clasesDe(html: string, texto: string): string {
  return new RegExp(`class="([^"]*)"[^>]*>\\s*${texto}`).exec(html)?.[1] ?? ''
}

describe('casos extremos', () => {
  it('muestra una tabla sin filas y con muchas columnas', () => {
    const columnas = Array.from({ length: 14 }, (_, i) => `columna_${i}`)
    const html = renderToStaticMarkup(<DataTable tabla={{ columnas, filas: [], truncado: false }} />)
    expect(html).toContain('La consulta no devolvió filas.')
    expect(html).toContain('colSpan="14"')
    expect(html).toContain('0 filas')
  })

  it('alinea los decimales de una columna de importes', () => {
    const filas = [['305105.4'], ['241308'], [null]]
    const html = renderToStaticMarkup(
      <DataTable tabla={{ columnas: ['importe'], filas, truncado: false }} />,
    )
    expect(html).toContain('305,105.40')
    expect(html).toContain('241,308.00')
  })

  it('deja partir errores y nombres de herramienta sin espacios', () => {
    const html = renderToStaticMarkup(
      <AssistantMessage
        turno={{
          ...turnoNuevo('1'),
          estado: 'error',
          error: { titulo: `T${largo}`, detalle: `D${largo}` },
          pasos: [
            {
              orden: 1,
              herramienta: `H${largo}` as Herramienta,
              argumentos: {},
              enCurso: false,
              ok: true,
            },
          ],
        }}
      />,
    )
    for (const texto of [`T${largo}`, `D${largo}`, `H${largo}`]) {
      expect(clasesDe(html, texto)).toContain('overflow-wrap:anywhere')
    }
  })
})
