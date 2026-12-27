// Plugin de rehype: marca las columnas numéricas de las tablas Markdown para alinearlas a la derecha,
// como en la tabla de resultados. El modelo casi nunca declara la alineación (`---:`).

type Nodo = {
  type: string
  tagName?: string
  value?: string
  properties?: Record<string, unknown>
  children?: Nodo[]
}

// Importes, porcentajes y cantidades: "1,234.50", "S/ 3 000", "-12 %", "US$1.2".
const NUMERO = /^[-+−]?\s*(?:(?:S\/|US\$|\$|€)\s*)?[-+−]?\d(?:[\d.,\s]*\d)?\s*%?$/
const VACIO = /^(?:|[-–—]|n\/a)$/i

function texto(nodo: Nodo): string {
  return nodo.type === 'text' ? (nodo.value ?? '') : (nodo.children ?? []).map(texto).join('')
}

function buscar(nodo: Nodo, etiquetas: string[]): Nodo[] {
  if (nodo.tagName && etiquetas.includes(nodo.tagName)) return [nodo]
  return (nodo.children ?? []).flatMap((hijo) => buscar(hijo, etiquetas))
}

function marcar(tabla: Nodo) {
  const filas = buscar(tabla, ['tr']).map((fila) => buscar(fila, ['th', 'td']))
  const cuerpo = filas.filter((celdas) => celdas.some((c) => c.tagName === 'td'))
  const columnas = Math.max(0, ...filas.map((celdas) => celdas.length))

  for (let i = 0; i < columnas; i++) {
    const valores = cuerpo
      .map((celdas) => (celdas[i] ? texto(celdas[i]).trim() : ''))
      .filter((valor) => !VACIO.test(valor))
    if (valores.length === 0 || !valores.every((valor) => NUMERO.test(valor))) continue
    for (const celdas of filas) {
      const celda = celdas[i]
      if (celda) celda.properties = { ...celda.properties, dataNumero: true }
    }
  }
}

export function alinearNumeros() {
  return (arbol: Nodo) => buscar(arbol, ['table']).forEach(marcar)
}
