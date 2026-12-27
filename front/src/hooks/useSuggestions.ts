import { useEffect, useState } from 'react'
import { api } from '@/lib/api'

const RESPALDO = [
  '¿Qué categoría vendió más este año?',
  '¿Cuáles son los 5 productos más vendidos?',
  '¿Cómo evolucionaron las ventas mes a mes?',
  '¿Qué clientes compraron más en el último trimestre?',
]

export function useSuggestions(): string[] | null {
  const [sugerencias, setSugerencias] = useState<string[] | null>(null)

  useEffect(() => {
    const control = new AbortController()
    api
      .sugerencias(control.signal)
      .then((lista) => setSugerencias(lista.length ? lista : RESPALDO))
      .catch(() => {
        if (!control.signal.aborted) setSugerencias(RESPALDO)
      })
    return () => control.abort()
  }, [])

  return sugerencias
}
