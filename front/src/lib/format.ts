const numero = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 2 })
const sinMiles = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 2, useGrouping: false })
const compacto = new Intl.NumberFormat('es-PE', { notation: 'compact', maximumFractionDigits: 1 })
const relativo = new Intl.RelativeTimeFormat('es', { numeric: 'auto' })
const fecha = new Intl.DateTimeFormat('es-PE', { day: 'numeric', month: 'short', year: 'numeric' })

export const formatoNumero = (valor: number) => numero.format(valor)
export const formatoCompacto = (valor: number) => compacto.format(valor)

/** Años e identificadores no llevan separador de miles. */
export function esColumnaSinMiles(columna: string): boolean {
  return /^(a[ñn]o|anio|year|id|codigo|código)$|^id_|_id$|_anio$|_año$/i.test(columna)
}

const dosDecimales = new Intl.NumberFormat('es-PE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

/** `conDecimales`: la columna tiene algún valor no entero, así que todos llevan 2 decimales. */
export function formatoCelda(valor: number, columna: string, conDecimales = false): string {
  if (esColumnaSinMiles(columna)) return sinMiles.format(valor)
  return (conDecimales ? dosDecimales : numero).format(valor)
}

/**
 * Recorta las etiquetas de un eje. Si al cortar el final dos quedarían iguales,
 * corta por el medio para que se siga viendo en qué se diferencian.
 */
export function recortadorEtiquetas(etiquetas: string[], maximo = 16): (texto: string) => string {
  const alFinal = (t: string) => (t.length > maximo ? `${t.slice(0, maximo - 1)}…` : t)
  const distintas = [...new Set(etiquetas)]
  if (new Set(distintas.map(alFinal)).size === distintas.length) return alFinal
  const cola = Math.floor(maximo / 2)
  return (t) => (t.length > maximo ? `${t.slice(0, maximo - 1 - cola)}…${t.slice(-cola)}` : t)
}

/** Convierte a número los valores numéricos, incluidos los decimales enviados como texto. */
export function aNumero(valor: unknown): number | null {
  if (typeof valor === 'number') return Number.isFinite(valor) ? valor : null
  if (typeof valor === 'string' && /^-?(0|[1-9]\d{0,14})(\.\d+)?$/.test(valor)) return Number(valor)
  return null
}

export function etiquetaColumna(columna: string): string {
  const texto = columna.replace(/_/g, ' ').trim()
  return texto.charAt(0).toUpperCase() + texto.slice(1)
}

export function duracion(ms: number): string {
  return ms < 1000 ? `${numero.format(Math.round(ms))} ms` : `${numero.format(Math.round(ms / 100) / 10)} s`
}

export function fechaRelativa(iso: string, ahora = Date.now()): string {
  const momento = new Date(iso).getTime()
  if (Number.isNaN(momento)) return ''
  const segundos = Math.round((momento - ahora) / 1000)
  const pasos: [Intl.RelativeTimeFormatUnit, number, number][] = [
    ['minute', 60, 3600],
    ['hour', 3600, 86400],
    ['day', 86400, 604800],
    ['week', 604800, 2629800],
  ]
  if (Math.abs(segundos) < 60) return 'hace un momento'
  for (const [unidad, tamano, limite] of pasos) {
    if (Math.abs(segundos) < limite) return relativo.format(Math.trunc(segundos / tamano), unidad)
  }
  return fecha.format(momento)
}

export async function copiarTexto(texto: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(texto)
    return true
  } catch {
    // Sin contexto seguro (http por IP de red) no existe `navigator.clipboard`.
    const area = document.createElement('textarea')
    area.value = texto
    area.style.position = 'fixed'
    area.style.opacity = '0'
    document.body.appendChild(area)
    area.select()
    const copiado = document.execCommand('copy')
    area.remove()
    return copiado
  }
}
