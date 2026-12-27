import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { TextoRespuesta } from '@/components/chat/TextoRespuesta'

const render = (md: string) => renderToStaticMarkup(<TextoRespuesta>{md}</TextoRespuesta>)

/** Celdas del HTML con su texto y si quedaron marcadas como numéricas. */
function celdas(html: string): [string, boolean][] {
  return [...html.matchAll(/<t[hd] ([^>]*)>(.*?)<\/t[hd]>/g)].map(([, atributos, contenido]) => [
    contenido.replace(/<[^>]+>/g, ''),
    atributos.includes('data-numero'),
  ])
}

describe('tablas en Markdown', () => {
  it('genera una tabla con su propio desplazamiento en vez de barras en crudo', () => {
    const html = render('Ventas:\n\n| Mes | Total |\n|---|---|\n| Enero | 10 |')
    expect(html).toContain('<table')
    expect(html).toContain('aria-label="Tabla en la respuesta"')
    expect(html).toContain('overflow-auto')
    expect(html).not.toContain('|')
  })

  it('alinea como números las columnas de importes y porcentajes, no las de texto', () => {
    const html = render(
      '| Producto | Importe | Var. | Código |\n|---|---|---|---|\n| Mouse | **S/ 1,234.50** | -3 % | A-10 |\n| Teclado | 900 | — | 25 |',
    )
    expect(celdas(html)).toEqual([
      ['Producto', false],
      ['Importe', true],
      ['Var.', true],
      ['Código', false],
      ['Mouse', false],
      ['S/ 1,234.50', true],
      ['-3 %', true],
      ['A-10', false],
      ['Teclado', false],
      ['900', true],
      ['—', true],
      ['25', false],
    ])
  })

  it('respeta la alineación que declare el modelo', () => {
    expect(render('| A |\n|:-:|\n| 1 |')).toContain('text-align:center')
  })

  it('no tacha el texto con un solo "~"', () => {
    expect(render('~100 unidades y ~200 soles')).not.toContain('<del>')
  })

  it('no deja pasar HTML, imágenes ni enlaces peligrosos dentro de la tabla', () => {
    const html = render(
      '| A | B | C |\n|---|---|---|\n| <img src=x onerror=alert(1)> | ![f](https://malo.example/p.png) | [x](javascript:alert(2)) |',
    )
    expect(html).not.toMatch(/<img|<script|<[^>]*\sonerror=|href="\s*javascript:/i)
  })
})
