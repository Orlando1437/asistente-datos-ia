import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { AssistantMessage } from '@/components/chat/AssistantMessage'
import type { TurnoAsistente } from '@/lib/turnos'
import { turnoNuevo } from '@/lib/turnos'

const hostil = [
  '<script>alert(1)</script>',
  '<img src=x onerror=alert(2)>',
  '![foto](https://malo.example/pixel.png)',
  '[uno](javascript:alert(3))',
  '[dos](JaVaScRiPt:alert(4))',
  '[tres](data:text/html,<script>alert(5)</script>)',
  '[cuatro](vbscript:msgbox)',
  '<javascript:alert(6)>',
  '[bien](https://ejemplo.pe)',
].join('\n\n')

const html = renderToStaticMarkup(
  <AssistantMessage
    turno={{
      ...(turnoNuevo('1') as TurnoAsistente),
      estado: 'completo',
      contenido: hostil,
      tabla: { columnas: ['<img src=y onerror=alert(7)>'], filas: [['<script>alert(8)</script>']], truncado: false },
    }}
  />,
)

describe('contenido hostil del modelo y de la base', () => {
  it('no genera etiquetas ejecutables ni imágenes', () => {
    expect(html).not.toMatch(/<script|<img|<iframe/i)
    expect(html).not.toMatch(/<[^>]*\sonerror=/i)
  })

  it('no deja enlaces javascript:, data: ni vbscript:', () => {
    expect(html).not.toMatch(/href="\s*(javascript|data|vbscript):/i)
    expect(html).toContain('href="https://ejemplo.pe" target="_blank" rel="noreferrer"')
  })

  it('muestra la tabla como texto', () => {
    expect(html).toContain('&lt;script&gt;alert(8)&lt;/script&gt;')
  })
})
