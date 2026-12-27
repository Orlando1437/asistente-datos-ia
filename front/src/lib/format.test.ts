import { describe, expect, it } from 'vitest'
import {
  aNumero,
  duracion,
  fechaRelativa,
  formatoCelda,
  recortadorEtiquetas,
} from '@/lib/format'

describe('formato', () => {
  it('reconoce números y respeta códigos con ceros a la izquierda', () => {
    expect(aNumero('1520.50')).toBe(1520.5)
    expect(aNumero('00123')).toBeNull()
    expect(aNumero('')).toBeNull()
    expect(aNumero(null)).toBeNull()
  })

  it('no separa miles en años ni identificadores', () => {
    expect(formatoCelda(2026, 'anio')).toBe('2026')
    expect(formatoCelda(12345, 'producto_id')).toBe('12345')
    expect(formatoCelda(12345, 'total')).not.toBe('12345')
  })

  it('pone 2 decimales a toda la columna si alguno no es entero', () => {
    expect(formatoCelda(241308, 'importe', true)).toBe('241,308.00')
    expect(formatoCelda(2026, 'anio', true)).toBe('2026')
    expect(formatoCelda(7, 'unidades')).toBe('7')
  })

  it('recorta las etiquetas sin volver iguales las que son distintas', () => {
    const nombres = ['Corporación Internacional Norte', 'Corporación Internacional Sur']
    const recortar = recortadorEtiquetas(nombres)
    expect(recortar(nombres[0])).not.toBe(recortar(nombres[1]))
    expect(recortar(nombres[0]).length).toBeLessThanOrEqual(16)
    expect(recortadorEtiquetas(['Accesorios', 'Computadoras de escritorio'])('Computadoras de escritorio')).toBe(
      'Computadoras de…',
    )
  })

  it('escribe duraciones y fechas relativas', () => {
    expect(duracion(34)).toBe('34 ms')
    expect(duracion(1234)).toBe('1.2 s')
    const ahora = Date.parse('2026-12-26T12:00:00Z')
    expect(fechaRelativa('2026-12-26T11:59:50Z', ahora)).toBe('hace un momento')
    expect(fechaRelativa('2026-12-26T09:00:00Z', ahora)).toBe('hace 3 horas')
  })
})
